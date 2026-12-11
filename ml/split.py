"""Chronological split. The cleaned file has year/month but no day, so month boundaries are exact."""
import pandas as pd

TRAIN, VAL, TEST = "train", "validation", "test"


def assign_split(df: pd.DataFrame) -> pd.Series:
    ym = df["order_year"] * 100 + df["order_month"]
    return pd.Series(
        [TRAIN if v < 201701 else VAL if v <= 201706 else TEST for v in ym], index=df.index, name="split"
    )
