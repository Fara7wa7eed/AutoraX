"""Provision approved semantic retrieval in the existing application database."""
import logging

from sqlalchemy import MetaData
from sqlalchemy.exc import DBAPIError

from app.rag.approved import DIMENSIONS, vector_schema

metadata = MetaData()


def upgrade(conn):
    if conn.dialect.name != "postgresql":
        return
    try:
        with conn.begin_nested():
            namespace = vector_schema(conn)
            if not namespace:
                conn.exec_driver_sql("CREATE EXTENSION IF NOT EXISTS vector")
                namespace = vector_schema(conn)
            conn.exec_driver_sql(f"""
                CREATE TABLE IF NOT EXISTS approved_knowledge_vectors (
                    chunk_id varchar(160) PRIMARY KEY REFERENCES documents(chunk_id) ON DELETE CASCADE,
                    sha256 varchar(64) NOT NULL,
                    embedding {namespace}.vector({DIMENSIONS}) NOT NULL
                )
            """)
            conn.exec_driver_sql("ALTER TABLE approved_knowledge_vectors ENABLE ROW LEVEL SECURITY")
            conn.exec_driver_sql("""
                UPDATE documents
                SET metadata_json = jsonb_set(CAST(metadata_json AS jsonb), '{vector_status}', '"pending"')
                WHERE metadata_json ->> 'vector_status' = 'indexed'
                  AND NOT EXISTS (SELECT 1 FROM approved_knowledge_vectors v WHERE v.chunk_id = documents.chunk_id)
            """)
    except DBAPIError as exc:
        if getattr(exc.orig, "sqlstate", None) not in ("42501", "0A000", "58P01"):
            raise
        logging.getLogger(__name__).warning("pgvector provisioning unavailable; using approved BM25")
