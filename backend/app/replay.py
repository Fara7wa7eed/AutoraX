"""Event Replay Simulator: serves bounded batches of historical DataCo rows as contract-v1 events.

Not a live feed. The cursor advances only when the caller commits a batch, so a crashed workflow
gets the same batch (same event_ids) again.

Event IDs follow P1's contract: `dataco:row:<1-based row in the ORIGINAL prepared file, 6 digits>`.
Rows P1 removed during de-duplication are listed in REPLAY_REMOVED_ROWS so the numbering of the
cleaned file still points at the original rows.
"""
import csv
from array import array
import hashlib
import os
import uuid
from dataclasses import dataclass
from functools import lru_cache

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .config import settings
from .errors import ApiError
from .events_service import ingest_event, payload_hash
from .models import Event, ReplayCursor
from .schemas import EventIn, FeaturesV1, feature_errors

FEATURES = tuple(FeaturesV1.model_fields)
TARGET_COLUMN = "target_late_delivery"


@dataclass(frozen=True)
class Dataset:
    """File bytes + line offsets; rows are parsed on demand (the real file is 180k rows)."""
    path: str
    fingerprint: str
    header: tuple[str, ...]
    raw: bytes
    offsets: array

    def __len__(self) -> int:
        return len(self.offsets) - 1

    def row(self, index: int) -> dict:
        line = self.raw[self.offsets[index]:self.offsets[index + 1]].decode("utf-8").rstrip("\r\n")
        return dict(zip(self.header, next(csv.reader([line]))))


CASTS = {name: (float if f.annotation is float else int if f.annotation is not str else str)
         for name, f in FeaturesV1.model_fields.items()}


def _coerce(value: str | None, cast=int):
    """Cast by contract type; values that don't parse stay strings so validation quarantines them."""
    if value is None or value.strip() == "":
        return None
    try:
        return cast(value.strip())
    except ValueError:
        return value.strip()


@lru_cache(maxsize=4)
def _load(path: str, mtime_ns: int, size: int) -> Dataset:
    with open(path, "rb") as f:
        raw = f.read()
    fingerprint = hashlib.sha256(raw).hexdigest()
    body_start = raw.index(b"\n") + 1
    header = tuple(next(csv.reader([raw[:body_start].decode("utf-8-sig").strip()])))
    missing = [c for c in FEATURES if c not in header]
    if missing:
        raise ApiError(500, "replay_config_error", "replay CSV lacks contract feature columns",
                       {"path": path, "missing": missing})

    offsets = array("q", [body_start])
    pos = body_start
    while (nl := raw.find(b"\n", pos)) != -1:
        if nl > pos and raw[pos:nl].strip():
            offsets.append(nl + 1)
        else:
            offsets[-1] = nl + 1  # skip blank line
        pos = nl + 1
    if pos < len(raw) and raw[pos:].strip():
        offsets.append(len(raw))
    if raw.count(b'"') % 2:
        raise ApiError(500, "replay_config_error", "unbalanced quotes; multi-line CSV cells are not supported")
    return Dataset(path, fingerprint, header, raw, offsets)


def load_dataset(path: str | None = None) -> Dataset:
    path = os.path.abspath(path or settings.replay_csv)
    try:
        stat = os.stat(path)
    except FileNotFoundError as exc:
        raise ApiError(503, "replay_source_missing", "replay CSV not found", {"path": path}) from exc
    return _load(path, stat.st_mtime_ns, stat.st_size)


@lru_cache(maxsize=1)
def _removed_rows(spec: str) -> tuple[int, ...]:
    return tuple(sorted(int(x) for x in spec.replace(" ", "").split(",") if x))


def original_row_number(index: int) -> int:
    """0-based index in the cleaned file -> 1-based row number in the original file."""
    n = index + 1
    for removed in _removed_rows(settings.replay_removed_rows):
        if removed <= n:
            n += 1
    return n


def row_to_event(ds: Dataset, index: int) -> tuple[EventIn, str | None]:
    """Returns the event and a quarantine reason (None if the row matches the contract)."""
    row = ds.row(index)
    n = original_row_number(index)
    prefix = "dataco" if settings.replay_data_class == "real_historical_benchmark" else "synthetic"
    features = {c: _coerce(row.get(c), CASTS[c]) for c in FEATURES}
    target = _coerce(row.get(TARGET_COLUMN))

    source_record_id = f"row:{n:06d}"

    errs = feature_errors(features)
    reason = "; ".join(errs) if errs else None
    if target not in (0, 1, None):
        reason, target = f"invalid target_late_delivery {target!r}", None

    ev = EventIn(
        event_id=f"{prefix}:row:{n:06d}",
        source_dataset=settings.replay_source_dataset,
        source_record_id=source_record_id,
        data_class=settings.replay_data_class,
        features=features,
        target_late_delivery=target,
    )
    return ev, reason


def _locked_cursor(db: Session, name: str, ds: Dataset) -> ReplayCursor:
    """Row-locked cursor, created if missing. Concurrent creators race on the PK inside a savepoint;
    the losers fall through to the lock, so callers for one cursor are serialized."""
    q = select(ReplayCursor).where(ReplayCursor.name == name).with_for_update()
    cur = db.scalar(q)
    if cur is None:
        try:
            with db.begin_nested():
                db.add(ReplayCursor(name=name, dataset_fingerprint=ds.fingerprint, dataset_size=len(ds.raw), position=0))
        except IntegrityError:
            pass
        cur = db.scalar(q.execution_options(populate_existing=True))
    return cur


def _cursor(db: Session, name: str, ds: Dataset) -> ReplayCursor:
    cur = _locked_cursor(db, name, ds)
    if cur.dataset_fingerprint != ds.fingerprint:
        old_size = cur.dataset_size
        prefix_matches = old_size is not None and len(ds.raw) > old_size and \
            hashlib.sha256(ds.raw[:old_size]).hexdigest() == cur.dataset_fingerprint
        if not prefix_matches:
            raise ApiError(409, "dataset_changed", "source may only grow by appending records; reset this cursor after editing it",
                           {"cursor_fingerprint": cur.dataset_fingerprint, "file_fingerprint": ds.fingerprint})
        cur.dataset_fingerprint = ds.fingerprint
        cur.dataset_size = len(ds.raw)
        db.commit()
    return cur


def replay_event(db: Session, ds: Dataset, index: int) -> tuple[EventIn, str | None]:
    event, reason = row_to_event(ds, index)
    previous = db.get(Event, event.event_id)
    if (previous is not None
            and previous.source_dataset == event.source_dataset
            and previous.source_record_id == event.source_record_id
            and previous.payload_hash != payload_hash(event)):
        # An edited source row keeps its original event and receives a stable revision ID.
        revision = payload_hash(event)[:32]
        event = event.model_copy(update={
            "event_id": f"{event.event_id}:rev:{revision}",
            "source_record_id": f"{event.source_record_id}:rev:{revision}",
        })
    return event, reason


def next_batch(db: Session, name: str, size: int):
    ds = load_dataset()
    cur = _cursor(db, name, ds)

    if cur.pending_batch_token is None:
        if cur.position >= len(ds):
            db.commit()
            return ds, cur, None, []
        cur.pending_end = min(cur.position + size, len(ds))
        cur.pending_batch_token = str(uuid.uuid4())
    # else: an uncommitted batch exists -> re-deliver exactly that range (same event_ids).

    events = []
    for i in range(cur.position, cur.pending_end):
        ev, reason = replay_event(db, ds, i)
        row, _ = ingest_event(db, ev, status="quarantined" if reason else "pending", reason=reason)
        events.append(row)
    db.commit()
    return ds, cur, cur.pending_batch_token, events


def commit_batch(db: Session, name: str, token: str) -> ReplayCursor:
    ds = load_dataset()
    cur = _cursor(db, name, ds)
    if token == cur.last_committed_token:
        db.commit()
        return cur  # repeated commit is a no-op
    if token != cur.pending_batch_token:
        raise ApiError(409, "stale_batch_token", "batch token is not the pending batch for this cursor")
    cur.position = cur.pending_end
    cur.pending_batch_token = cur.pending_end = None
    cur.last_committed_token = token
    db.commit()
    return cur


def reset_cursor(db: Session, name: str) -> ReplayCursor:
    ds = load_dataset()
    cur = _locked_cursor(db, name, ds)
    cur.dataset_fingerprint = ds.fingerprint
    cur.dataset_size = len(ds.raw)
    cur.position = 0
    cur.pending_batch_token = cur.pending_end = cur.last_committed_token = None
    db.commit()
    return cur
