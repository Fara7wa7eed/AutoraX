"""Load the cleaned DataCo file, drop the exact duplicate, attach stable row numbers and event IDs."""
import hashlib
from pathlib import Path

import pandas as pd

from ml.event_ids import make_event_id
from ml.schema import DATACO_CLEAN, DATASET_NAME, DATASET_VERSION


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_clean(path: Path = DATACO_CLEAN) -> pd.DataFrame:
    """Rows keep their original 1-based data-row number (`row_no`), so IDs survive de-duplication."""
    df = pd.read_csv(path)
    df.insert(0, "row_no", range(1, len(df) + 1))
    df = df[~df.drop(columns="row_no").duplicated(keep="first")].reset_index(drop=True)
    df.insert(0, "event_id", [make_event_id(DATASET_NAME, DATASET_VERSION, r) for r in df["row_no"]])
    return df
