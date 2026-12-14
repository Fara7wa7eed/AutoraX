"""Vercel entry point for the isolated AutoraX backend project."""
import os
from pathlib import Path
import sys

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root / "backend"))
os.environ.update(
    AUTORAX_MODE="standard",
    REQUIRE_PRODUCTION_CONFIG="true",
    AUTORAX_ISOLATED_SCHEMA="true",
    STATIC_DIR="",
    MODEL_DIR=str(root / "artifacts/late_delivery_v1"),
    THRESHOLDS_FILE=str(root / "config/thresholds.yaml"),
    POLICY_PARAMS_FILE=str(root / "config/policy_params.yaml"),
    MIGRATIONS_DIR=str(root / "database/migrations"),
    KNOWLEDGE_DIR=str(root / "knowledge"),
    TWIN_DATA_DIR=str(root / "data/twin_pack"),
    REPLAY_CSV=str(root / "data/samples/dataco_fixture.csv"),
)
os.environ.setdefault("N8N_KNOWLEDGE_WEBHOOK_URL", "")
os.environ.setdefault("CORS_ORIGINS", "https://project-574fr-git-codex-autorax-submission-autorax.vercel.app")
os.environ.setdefault("PUBLIC_WEB_URL", "https://project-574fr-git-codex-autorax-submission-autorax.vercel.app")

from app.main import app
