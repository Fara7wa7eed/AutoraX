"""Vercel entry point for the same-origin AutoraX website and API."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
for key in ("DATABASE_URL", "WORKSPACE_PASSWORD", "ADMIN_TOKEN"):
    if not os.environ.get(key):
        raise RuntimeError(f"Set {key} in the deployment environment.")
if not os.environ["DATABASE_URL"].startswith(("postgresql://", "postgresql+psycopg://", "postgres://")):
    raise RuntimeError("AutoraX requires PostgreSQL for hosted deployments.")

for key, relative_path in {
    "STATIC_DIR": "frontend/dist",
    "MODEL_DIR": "artifacts/late_delivery_v1",
    "THRESHOLDS_FILE": "config/thresholds.yaml",
    "POLICY_PARAMS_FILE": "config/policy_params.yaml",
    "KNOWLEDGE_DIR": "knowledge",
    "MIGRATIONS_DIR": "database/migrations",
    "TWIN_DATA_DIR": "data/pack/autorax_data_layer_v1_1/data",
    "REPLAY_CSV": "data/samples/dataco_fixture.csv",
}.items():
    os.environ.setdefault(key, str(ROOT / relative_path))

os.environ.setdefault("REPLAY_DATA_CLASS", "synthetic_test")
os.environ.setdefault("REPLAY_SOURCE_DATASET", "dataco_fixture_synthetic.csv")
os.environ.setdefault("REPLAY_REMOVED_ROWS", "")
os.environ.setdefault("MANAGED_KNOWLEDGE_DIR", "/tmp/autorax-knowledge")
os.environ.setdefault("RESULTS_ARCHIVE_DIR", "/tmp/autorax-results")
os.environ.setdefault("N8N_KNOWLEDGE_WEBHOOK_URL", "")
if hostname := os.environ.get("VERCEL_PROJECT_PRODUCTION_URL"):
    os.environ.setdefault("PUBLIC_WEB_URL", f"https://{hostname}")
    os.environ.setdefault("CORS_ORIGINS", f"https://{hostname}")

sys.path.insert(0, str(ROOT / "backend"))
from app.main import app
