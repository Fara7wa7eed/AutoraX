import os

from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import settings


class Base(DeclarativeBase):
    pass


def make_engine(url: str):
    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url[len("postgres://"):]
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    kwargs = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    if url.startswith("postgresql+psycopg://"):
        url = make_url(url)
        if url.host and url.host.endswith(".pooler.supabase.com"):
            if os.getenv("VERCEL") == "1" and url.port in (None, 5432):
                # Reuse the configured Supavisor host and credentials with transaction pooling.
                url = url.set(port=6543)
            if url.port == 6543:
                # Supavisor owns the pool. A transaction can be served by a different backend.
                kwargs.update(poolclass=NullPool, connect_args={"prepare_threshold": None})
                if "sslmode" not in url.query:
                    url = url.update_query_dict({"sslmode": "require"})
    return create_engine(url, **kwargs)


engine = make_engine(settings.database_url)


if settings.autorax_mode == "competition_demo" and settings.demo_schema:
    @event.listens_for(engine, "begin")
    def set_demo_schema(connection):
        # Transaction-scoped for pooled/serverless connections. No public-schema fallback.
        connection.exec_driver_sql("SET LOCAL search_path TO autorax_competition_demo")


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


if settings.autorax_isolated_schema and engine.dialect.name == "postgresql":
    @event.listens_for(engine, "begin")
    def set_backend_schema(connection):
        connection.exec_driver_sql("SET LOCAL search_path TO autorax_backend")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
