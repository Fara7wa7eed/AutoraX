from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", protected_namespaces=())

    autorax_mode: Literal["standard", "local", "pilot"] = "standard"
    database_url: str = "sqlite:///./autorax_dev.db"
    # Versioned schema migrations, applied at startup (app/migrate.py). Resolved from this file, not the cwd,
    # because startup fails without them: <repo>/database/migrations, or /database/migrations in the container.
    migrations_dir: str = str(Path(__file__).resolve().parents[2] / "database" / "migrations")
    replay_csv: str = "../data/person1_handoff/02_DataCo_clean_deduplicated.csv"
    replay_source_dataset: str = "DataCo_clean_ml_dataset.csv"
    replay_data_class: Literal["real_historical_benchmark", "synthetic_test"] = "real_historical_benchmark"
    # 1-based rows of the original file dropped by P1 de-duplication (03_Exact_Duplicate_Review.csv).
    replay_removed_rows: str = "53599"
    replay_default_batch_size: int = 10
    replay_max_batch_size: int = 500
    model_dir: str = "../artifacts/late_delivery_v1"
    thresholds_file: str = "../config/thresholds.yaml"
    knowledge_dir: str = "../knowledge"
    managed_knowledge_dir: str = ""  # writable storage for uploaded docs; defaults to <knowledge_dir>/managed
    policy_params_file: str = "../config/policy_params.yaml"
    # Lane B data pack (digital twin): core/, operations/, recovery/ tables. Simulation inputs only.
    twin_operational_crosswalk: str = ""
    twin_data_dir: str = "../data/pack/autorax_data_layer_v1_1/data"
    # LLM (optional). No key -> deterministic policy fallback. Never put personal data in prompts.
    llm_provider: Literal["none", "openai"] = "none"
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-5-mini"
    llm_timeout_s: float = 30.0
    # Retrieval: "bm25" is local and deterministic; "openai" embeds with embedding_model (needs key).
    retrieval_backend: Literal["bm25", "openai"] = "bm25"
    embedding_model: str = "text-embedding-3-large"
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
