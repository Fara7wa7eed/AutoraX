from contextlib import asynccontextmanager
import asyncio
import logging
import os
import re
from pathlib import Path

from fastapi import FastAPI, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from sqlalchemy import text

from . import errors, migrate
from .workspace_access import issue_operator_session, matches, workspace_access
from .config import settings
from .db import SessionLocal, engine
from .predictor import get_predictor
from .rag import indexer
from .routers import dashboard, events, operational_reviews, ops, outcomes, pipeline, predict, rag, recommend, results, twin

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("autorax")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.require_production_config:
        if engine.dialect.name != "postgresql":
            raise RuntimeError("Production requires PostgreSQL.")
        secrets = (settings.admin_token, settings.checkpoint_source_token,
                   settings.n8n_webhook_token, settings.n8n_agent_secret)
        if any(len(value) < 32 or value.startswith("REPLACE_") for value in secrets) or len(set(secrets)) != len(secrets):
            raise RuntimeError("Production requires distinct configured admin, checkpoint, webhook and agent secrets.")
    if settings.autorax_mode == "pilot":
        if not settings.workspace_password or settings.llm_provider != "none" or settings.retrieval_backend != "bm25":
            raise RuntimeError("Pilot requires workspace authentication and local scoring and retrieval.")
        if settings.n8n_operational_submission_webhook_url or settings.n8n_review_sync_webhook_url:
            raise RuntimeError("Pilot requires disabled submission and review webhooks.")
    if settings.workspace_password and min(len(settings.workspace_password), len(settings.admin_token)) < 32:
        raise RuntimeError("A protected workspace requires distinct workspace and admin secrets of at least 32 characters.")
    if settings.workspace_password and settings.workspace_password == settings.admin_token:
        raise RuntimeError("Workspace access and administrator credentials must differ.")
    if settings.admin_token == "change-me" and settings.autorax_mode != "competition_demo":
        log.warning("ADMIN_TOKEN is set to default 'change-me'; configure a strong secret before deployment")
    # Versioned migrations (database/migrations). A failure stops startup rather than serve on an unknown schema.
    if settings.autorax_mode == "competition_demo" and settings.demo_schema:
        with engine.begin() as conn:
            conn.execute(text("SELECT pg_advisory_xact_lock(4417202)"))
            conn.execute(text("CREATE SCHEMA IF NOT EXISTS autorax_competition_demo"))
    if settings.autorax_isolated_schema:
        with engine.begin() as conn:
            conn.execute(text("SELECT pg_advisory_xact_lock(4417203)"))
            conn.execute(text("CREATE SCHEMA IF NOT EXISTS autorax_backend"))
    migrate.upgrade(engine)
    if settings.autorax_mode == "competition_demo":
        from .competition_demo import seed
        with SessionLocal() as db:
            seed(db)
    if settings.autorax_mode == "pilot":
        from .models import Event
        from sqlalchemy import select
        with SessionLocal() as db:
            mixed = select(Event.event_id).where((Event.data_class != "operational_input") |
                                                 (Event.source_dataset != "operational_shipments")).limit(1)
            if db.scalar(mixed) is not None:
                raise RuntimeError("Pilot requires its own database with operational shipments only.")
    policy = Path(settings.knowledge_dir) / "late_delivery_policy.md"
    if not policy.is_file():
        log.warning("policy file %s missing; RAG index not built", policy)
    else:
        try:  # never block startup on indexing (e.g. embeddings backend down); the RAG endpoints retry it
            with SessionLocal() as db:
                indexer.ensure_indexed(db, policy)
        except Exception:
            log.exception("policy indexing failed at startup")
    # Load the native model dependencies before accepting the first scoring request.
    try:
        get_predictor()
    except Exception:
        log.exception("Prediction model could not be loaded at startup")
    stop_notifications = asyncio.Event()
    notification_task = None
    if os.getenv("VERCEL") != "1" and settings.autorax_mode == "standard" and settings.n8n_webhook_token and (
        settings.n8n_telegram_dispatch_webhook_url or settings.n8n_customer_email_webhook_url
    ):
        from .notification_dispatch import run
        notification_task = asyncio.create_task(run(stop_notifications))
    try:
        yield
    finally:
        if notification_task:
            stop_notifications.set()
            await notification_task
        if settings.autorax_mode == "competition_demo":
            engine.dispose()


app = FastAPI(title="AutoraX Backend", version="0.1.0", lifespan=lifespan,
              description="Events, predictions, recommendations, historical replay, outcomes and the digital twin. "
                          "Prototype; not a live feed.")
app.middleware("http")(workspace_access)
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
                   allow_methods=["*"], allow_headers=["*"])
errors.install(app)
from .recovery import router as recovery_router
from .recovery_reporting import router as recovery_reporting_router
app.include_router(recovery_router)
app.include_router(recovery_reporting_router)
from .recovery_incidents import router as incident_router
app.include_router(incident_router)
from .command import router as command_router
app.include_router(command_router)
from .tracking import router as tracking_router
app.include_router(tracking_router)
from .customer_mail import router as customer_mail_router
app.include_router(customer_mail_router)
from .agent_tools import router as agent_tools_router
app.include_router(agent_tools_router)
from .source_sync import router as source_sync_router
app.include_router(source_sync_router)
from .support import router as support_router
app.include_router(support_router)
from .customer_accounts import router as accounts_router
app.include_router(accounts_router)
from .model_monitoring import router as monitoring_router
app.include_router(monitoring_router)
app.include_router(events.router)
app.include_router(ops.router)
app.include_router(predict.router)
app.include_router(rag.router)
app.include_router(results.router)
app.include_router(operational_reviews.router)
app.include_router(recommend.router)
app.include_router(outcomes.router)
app.include_router(pipeline.router)
app.include_router(twin.router)
app.include_router(dashboard.router)


if settings.autorax_mode == "pilot":
    # Register only the decision-support API before mounting the web application.
    from fastapi.routing import APIRoute
    allowed = {events.analyze_shipment, dashboard.risk_queue, dashboard.approval_backlog,
               dashboard.list_recommendations}
    app.router.routes[:] = [route for route in app.router.routes
                            if isinstance(route, APIRoute) and route.endpoint in allowed]


from .operators import router as operator_router
app.include_router(operator_router)


@app.get("/internal/recover-pending", include_in_schema=False)
def recover_pending(authorization: str = Header(default=""), x_admin_token: str = Header(default="")):
    scheme, _, token = authorization.partition(" ")
    cron_authorized = scheme.lower() == "bearer" and matches(token, os.getenv("CRON_SECRET", ""))
    if not cron_authorized and not matches(x_admin_token, settings.admin_token):
        raise errors.ApiError(401, "recovery_auth", "Recovery authorization required.")
    from .notification_dispatch import dispatch_due
    dispatch_due()
    if not settings.openai_api_key:
        return {"status": "checked"}
    from .db import get_db
    from .rag.approved import drain_pending
    session = get_db()
    try:
        return {"status": "checked", "knowledge": drain_pending(next(session))}
    finally:
        session.close()


@app.get("/v1/workspace")
def workspace(operator: bool = False):
    result = {"mode": settings.autorax_mode, "operator_login_required": bool(settings.workspace_password) or settings.require_production_config,
              "named_operator_login": settings.require_production_config,
              "reviewer_credential_required": settings.require_production_config}
    if operator and settings.autorax_mode == "competition_demo":
        result["operator_session"] = issue_operator_session()
    return result


@app.get("/v1/workspace/operator-session")
def operator_session():
    return {"authenticated": True}


@app.get("/health", tags=["ops"])
def health():
    return {"status": "ok"}


@app.get("/ready", tags=["ops"])
def ready():
    from .rag.approved import vector_storage

    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
        knowledge_retrieval = "pgvector" if vector_storage(conn) else "bm25"
    try:
        get_predictor()
    except Exception as exc:
        raise errors.ApiError(503, "model_unavailable", "Shipment scoring is unavailable.") from exc
    result = {"status": "ready", "database": engine.dialect.name, "knowledge_retrieval": knowledge_retrieval}
    commit = os.getenv("RENDER_GIT_COMMIT") or os.getenv("VERCEL_GIT_COMMIT_SHA", "")
    if re.fullmatch(r"[0-9a-f]{7,40}", commit):
        result["commit"] = commit
    return result


class SPAStaticFiles(StaticFiles):
    """Unknown non-API paths (client-side routes such as /queue) get index.html, so deep links survive a refresh."""

    async def index_response(self, scope):
        response = await super().get_response("index.html", scope)
        response.headers["Cache-Control"] = "no-store"
        return response

    async def get_response(self, path, scope):
        relative_path = Path(path)
        if relative_path.parts and relative_path.parts[0] in {"v1", "assets"}:
            return await super().get_response(path, scope)
        if "." not in relative_path.name:  # client route, e.g. /events/dataco:row:000036 (':' is not a filename)
            return await self.index_response(scope)
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code != 404:
                raise
            return await self.index_response(scope)


# Built dashboard (frontend/dist), mounted last so it never shadows an API route. Absent in tests and local dev.
if settings.static_dir and Path(settings.static_dir).is_dir():
    app.mount("/", SPAStaticFiles(directory=settings.static_dir, html=True), name="dashboard")
