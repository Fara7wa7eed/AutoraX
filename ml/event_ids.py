import hashlib


def make_event_id(dataset: str, version: str, row_no: int) -> str:
    """Stable across replays: same dataset/version/row always gives the same ID (brief section 3.5)."""
    return "ev_" + hashlib.sha1(f"{dataset}|{version}|{int(row_no)}".encode()).hexdigest()[:16]
