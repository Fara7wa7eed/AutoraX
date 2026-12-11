"""Preprocessing pipelines; fitted on train only and persisted inside the model pipeline."""
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler

from ml.schema import CATEGORICAL, NUMERIC


def logistic_pipeline() -> Pipeline:
    prep = ColumnTransformer([
        ("num", Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler())]), NUMERIC),
        ("cat", Pipeline([
            ("imp", SimpleImputer(strategy="constant", fill_value="__missing__")),
            ("oh", OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=20)),
        ]), CATEGORICAL),
    ])
    return Pipeline([("prep", prep), ("clf", LogisticRegression(max_iter=2000, C=1.0))])


def hgb_pipeline(seed: int = 42) -> Pipeline:
    prep = ColumnTransformer([
        ("num", "passthrough", NUMERIC),
        ("cat", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1,
                               encoded_missing_value=-1), CATEGORICAL),
    ])
    # HGB native categoricals need cardinality <= 255; order_state (~1,089 values) stays ordinal-coded.
    cat_mask = [False] * len(NUMERIC) + [c != "order_state" for c in CATEGORICAL]
    clf = HistGradientBoostingClassifier(
        max_iter=300, learning_rate=0.05, max_leaf_nodes=31, categorical_features=cat_mask,
        early_stopping=True, validation_fraction=0.1, random_state=seed,
    )
    return Pipeline([("prep", prep), ("clf", clf)])
