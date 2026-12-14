import hashlib
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


_ROOT = Path(__file__).resolve().parents[2]
_BENCHMARK_AVAILABLE = (_ROOT / "data/person1_handoff/02_DataCo_clean_deduplicated.csv").is_file()
_FULL_TWIN_AVAILABLE = (_ROOT / "data/pack/autorax_data_layer_v1_1/data/core/routes.csv").is_file()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", protected_namespaces=())

    autorax_mode: Literal["standard", "local", "pilot", "competition_demo"] = "standard"
    demo_schema: str = ""
    demo_checkpoint_token_digest: str = ""
    demo_session_key: bytes = b""
    database_url: str = "sqlite:///./autorax_dev.db"
    require_production_config: bool = False
    autorax_isolated_schema: bool = False
    checkpoint_source_token: str = ""
    n8n_webhook_token: str = ""
    n8n_telegram_dispatch_webhook_url: str = ""
    n8n_customer_email_webhook_url: str = ""
    # Versioned schema migrations, applied at startup (app/migrate.py). Resolved from this file, not the cwd,
    # because startup fails without them: <repo>/database/migrations, or /database/migrations in the container.
    migrations_dir: str = str(Path(__file__).resolve().parents[2] / "database" / "migrations")
    replay_csv: str = ("../data/person1_handoff/02_DataCo_clean_deduplicated.csv" if _BENCHMARK_AVAILABLE
                       else "../data/samples/dataco_fixture.csv")
    replay_source_dataset: str = "DataCo_clean_ml_dataset.csv" if _BENCHMARK_AVAILABLE else "dataco_fixture_synthetic.csv"
    replay_data_class: Literal["real_historical_benchmark", "synthetic_test"] = (
        "real_historical_benchmark" if _BENCHMARK_AVAILABLE else "synthetic_test")
    # 1-based rows of the original file dropped by P1 de-duplication (03_Exact_Duplicate_Review.csv).
    replay_removed_rows: str = "53599" if _BENCHMARK_AVAILABLE else ""
    replay_default_batch_size: int = 10
    replay_max_batch_size: int = 500
    model_dir: str = "../artifacts/late_delivery_v1"
    thresholds_file: str = "../config/thresholds.yaml"
    knowledge_dir: str = "../knowledge"
    managed_knowledge_dir: str = ""  # writable storage for uploaded docs; defaults to <knowledge_dir>/managed
    policy_params_file: str = "../config/policy_params.yaml"
    # Lane B data pack (digital twin): core/, operations/, recovery/ tables. Simulation inputs only.
    twin_operational_crosswalk: str = ""
    twin_data_dir: str = "../data/pack/autorax_data_layer_v1_1/data" if _FULL_TWIN_AVAILABLE else "../data/twin_pack"
    # LLM (optional). No key -> deterministic policy fallback. Never put personal data in prompts.
    llm_provider: Literal["none", "openai"] = "none"
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-5-mini"
    llm_timeout_s: float = 30.0
    # Retrieval: "bm25" is local and deterministic; "openai" embeds with embedding_model (needs key).
    retrieval_backend: Literal["bm25", "openai"] = "bm25"
    embedding_model: str = "text-embedding-3-large"
    python_rag_enabled: bool = False
    qdrant_url: str = ""
    qdrant_api_key: str = ""
    qdrant_customer_collection: str = "autorax_approved_customer"
    qdrant_operator_collection: str = "autorax_approved_operator"
    recovery_approval_hours: int = Field(4, ge=1, le=720)
    recovery_reminder_minutes: int = Field(60, ge=1, le=1440)
    recovery_max_interventions: int = Field(2, ge=1, le=10)
    workspace_password: str = Field(default="", min_length=0)
    batch_operator_token: str = ""
    admin_token: str = "change-me"
    results_archive_dir: str = "../output/results"
    # Optional n8n webhook; approvals remain recorded even if follow-up is unavailable.
    n8n_approval_followup_webhook_url: str = ""
    # Optional website-submitted test-case follow-up; prediction/recommendation are stored first.
    n8n_operational_submission_webhook_url: str = ""
    # Persistent CSV order workflow (WF-17); empty disables the website trigger.
    n8n_order_processing_webhook_url: str = ""
    n8n_order_processing_token_file: str = ""
    n8n_knowledge_webhook_url: str = "http://localhost/webhook/ChatBot"
    n8n_operational_chat_webhook_url: str = ""
    n8n_agent_secret: str = ""
    n8n_approved_knowledge_webhook_url: str = ""
    n8n_customer_agent_webhook_url: str = ""
    n8n_operator_agent_webhook_url: str = ""
    n8n_review_sync_webhook_url: str = ""
    n8n_operational_token_file: str = ""
    # Telegram reminder cadence and browser URL embedded in review alerts.
    telegram_reminder_interval_hours: int = 24
    public_web_url: str = "http://localhost:5173"
    # Built React dashboard; served at / when present (npm run build in frontend/).
    static_dir: str = "../frontend/dist"
    cors_origins: str = "http://localhost:5173,http://localhost:3000"


settings = Settings()
if settings.autorax_mode == "competition_demo":
    # Vercel workers share a PostgreSQL schema reserved for the public demo.
    # Local checks use a clean SQLite database. Ignore configured integration endpoints in both.
    demo_storage = TemporaryDirectory(prefix="autorax-competition-")
    root = Path(__file__).resolve().parents[2]
    hosted = os.getenv("VERCEL") == "1"
    if hosted and (not settings.database_url.startswith(("postgresql://", "postgresql+psycopg://", "postgres://"))
                   or len(settings.admin_token) < 32):
        raise RuntimeError("Hosted demo requires PostgreSQL and a stable server credential.")
    twin_path = root / "data/pack/autorax_data_layer_v1_1/data"
    settings = Settings.model_construct(
        autorax_mode="competition_demo",
        database_url=settings.database_url if hosted else f"sqlite:///{Path(demo_storage.name, 'demo.db').as_posix()}",
        demo_schema="autorax_competition_demo" if hosted else "",
        demo_checkpoint_token_digest=hashlib.sha256(settings.admin_token.encode()).hexdigest()
        if len(settings.admin_token) >= 32 else "",
        demo_session_key=hashlib.sha256(b"AutoraX competition operator:" + settings.admin_token.encode()).digest()
        if hosted else b"",
        cors_origins=settings.cors_origins,
        public_web_url=settings.public_web_url,
        replay_data_class="synthetic_test",
        twin_data_dir=str(twin_path if twin_path.is_dir() else root / "data/twin_pack"),
        model_dir=str(root / "artifacts/late_delivery_v1"),
        knowledge_dir=str(root / "knowledge"),
        managed_knowledge_dir=str(Path(demo_storage.name, "knowledge")),
        thresholds_file=str(root / "config/thresholds.yaml"),
        policy_params_file=str(root / "config/policy_params.yaml"),
        static_dir=str(root / "frontend/dist"),
        n8n_knowledge_webhook_url="",
    )
