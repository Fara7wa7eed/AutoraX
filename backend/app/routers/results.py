"""Store complete snapshots of the AutoraX database records as local ZIP files."""
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from fastapi import APIRouter, Depends
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse
from sqlalchemy import select

from ..config import settings
from ..db import Base, engine
from ..errors import ApiError
from .ops import require_admin

router = APIRouter(prefix="/v1/results", tags=["results"], dependencies=[Depends(require_admin)])
archive_name = re.compile(r"autorax-\d{8}T\d{6}Z-[a-f0-9]{32}\.zip")


@router.post("/archives", status_code=201)
def save_archive():
    if settings.autorax_isolated_schema:
        raise ApiError(503, "persistent_archive_required", "Use a PostgreSQL backup for the hosted backend.")
    started = datetime.now(timezone.utc)
    name = f"autorax-{started:%Y%m%dT%H%M%SZ}-{uuid4().hex}.zip"
    directory = Path(settings.results_archive_dir)
    directory.mkdir(parents=True, exist_ok=True)
    staging = directory / f"{name}.partial"
    destination = directory / name
    counts = {}
    try:
        with engine.connect() as conn, ZipFile(staging, "x", compression=ZIP_DEFLATED) as archive:
            if conn.dialect.name == "postgresql":
                conn = conn.execution_options(isolation_level="REPEATABLE READ")
            elif conn.dialect.name == "sqlite":
                conn.exec_driver_sql("BEGIN")
            for table in sorted(Base.metadata.tables.values(), key=lambda table: table.name):
                count = 0
                with archive.open(f"{table.name}.jsonl", "w", force_zip64=True) as member:
                    query = select(table).order_by(*table.primary_key.columns)
                    with conn.execution_options(yield_per=1000).execute(query) as rows:
                        for row in rows.mappings():
                            line = json.dumps(jsonable_encoder(dict(row)), ensure_ascii=False)
                            member.write((line + "\n").encode("utf-8"))
                            count += 1
                counts[table.name] = count
            archive.writestr("manifest.json", json.dumps({
                "format_version": 1, "created_at": started.isoformat(), "row_counts": counts,
            }, indent=2))
        staging.replace(destination)
    finally:
        staging.unlink(missing_ok=True)
    return {"name": name, "created_at": started, "row_counts": counts,
            "download_path": f"/v1/results/archives/{name}"}


@router.get("/archives/{name}", response_class=FileResponse)
def download_archive(name: str):
    if settings.autorax_isolated_schema:
        raise ApiError(503, "persistent_archive_required", "Use a PostgreSQL backup for the hosted backend.")
    directory = Path(settings.results_archive_dir)
    archive = directory / name
    if not archive_name.fullmatch(name) or not archive.is_file():
        raise ApiError(404, "archive_not_found", "Results archive not found.")
    return FileResponse(archive, media_type="application/zip", filename=name)
