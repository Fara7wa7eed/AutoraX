"""Run only the WF-21 sandbox adapter against a disposable FastAPI database.

Requires an isolated n8n SQLite user folder with the local exports already imported.
Set AUTORAX_TEST_N8N_CLI to the n8n JS entrypoint and AUTORAX_TEST_N8N_HOME to that folder.
Run from backend with python -m scripts.check_sandbox_n8n.
"""
import json
import os
import secrets
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path


def main():
    home = Path(os.environ["AUTORAX_TEST_N8N_HOME"])
    cli = Path(os.environ["AUTORAX_TEST_N8N_CLI"])
    with sqlite3.connect((home / ".n8n/database.sqlite").as_uri()+"?mode=ro",uri=True) as conn:
        rows = conn.execute("select id,name,nodes,active,connections from workflow_entity").fetchall()
    if any(row[3] for row in rows):
        raise RuntimeError("This test requires an isolated n8n instance with every workflow inactive.")
    wid, _, nodes, _, connections = next(r for r in rows if r[1] == "WF-21 Sandbox fulfillment reconciliation")
    expected = json.loads((Path(__file__).resolve().parents[2]/"n8n/workflows/WF-21.json").read_text(encoding="utf8"))
    actual = [{k:n[k] for k in ("name","parameters","type")} for n in json.loads(nodes)]
    assert actual == [{k:n[k] for k in ("name","parameters","type")} for n in expected["nodes"]]
    assert json.loads(connections) == expected["connections"]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        env = dict(os.environ)
        env.update(DATABASE_URL="sqlite:///"+(Path(temp)/"demo.db").as_posix(),ADMIN_TOKEN=secrets.token_urlsafe(36),
            WORKSPACE_PASSWORD=secrets.token_urlsafe(36),
            AUTORAX_API="http://127.0.0.1:18529",N8N_BLOCK_ENV_ACCESS_IN_NODE="false",N8N_DIAGNOSTICS_ENABLED="false",
            N8N_TEMPLATES_ENABLED="false",N8N_VERSION_NOTIFICATIONS_ENABLED="false",LLM_PROVIDER="none",
            OPENAI_API_KEY="",MANAGED_KNOWLEDGE_DIR=str(Path(temp)/"knowledge"),N8N_USER_FOLDER=str(home),
            N8N_LOG_LEVEL="error",N8N_RUNNERS_BROKER_PORT="18530")
        for key in ("N8N_APPROVAL_FOLLOWUP_WEBHOOK_URL","N8N_REVIEW_SYNC_WEBHOOK_URL","N8N_ORDER_PROCESSING_WEBHOOK_URL",
                    "N8N_OPERATIONAL_SUBMISSION_WEBHOOK_URL","N8N_KNOWLEDGE_WEBHOOK_URL","N8N_OPERATIONAL_CHAT_WEBHOOK_URL"):
            env[key]=""
        env["AUTORAX_ADMIN_TOKEN"]=env["ADMIN_TOKEN"]
        os.environ.update(env)
        from app import migrate, recovery
        from app.db import engine, SessionLocal
        from app.models import Event, Recommendation
        from app.schemas import ReviewIn
        migrate.upgrade(engine)
        with SessionLocal() as db:
            actor=recovery.enroll(recovery.ReviewerIn(reviewer_id="sandbox-planner",region="*"),db)
            event=Event(event_id="sandbox-fixture",event_type="order",schema_version="v1",source_dataset="runtime-test",
                        source_record_id="sandbox-fixture",data_class="operational_input",features={},payload_hash="fixture")
            db.add(event);db.flush()
            rec=Recommendation(event_id=event.event_id,risk_summary="Test",evidence_status="partial",
                               payload={"recommended_actions":[{"action":"PRIORITISE"}]})
            db.add(rec);db.flush();recovery.open_case(db,rec,event)
            recovery.decide(db,rec,ReviewIn(decision="approved",reviewer="fixture"),actor["token"])
            db.commit()
            rid=rec.recommendation_id
        server=subprocess.Popen([sys.executable,"-m","uvicorn","app.main:app","--port","18529"],env=env,
                                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            for _ in range(60):
                if server.poll() is not None:
                    raise RuntimeError("Disposable API failed to start")
                try:
                    with urllib.request.urlopen(env["AUTORAX_API"]+"/ready",timeout=2): break
                except OSError: time.sleep(1)
            else: raise RuntimeError("Disposable API readiness timed out")
            result=subprocess.run(["node",str(cli),"execute","--id="+wid],env=env,timeout=180,
                                  capture_output=True,encoding="utf8",errors="replace")
            with SessionLocal() as db:
                state=recovery.detail(rid,db)
                if result.returncode or state["handoff"]["state"]!="acknowledged":
                    output=(result.stderr+result.stdout).replace(env["ADMIN_TOKEN"],"[redacted]")
                    raise RuntimeError("WF-21 verification failed: "+output[:2500])
                assert sum(e["action"]=="sandbox_acknowledged" for e in state["timeline"])==1
                print("PASS WF-21 on n8n, FastAPI, and a disposable sandbox ledger")
        finally:
            server.terminate();server.wait(20);engine.dispose()


if __name__=="__main__":
    main()
