import json
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / "n8n" / "workflows"
legacy_only = pytest.mark.skipif(not WORKFLOWS.is_dir(), reason="Legacy workflow exports are excluded from this release.")


def read(name):
    return json.loads((WORKFLOWS / name).read_text(encoding="utf-8"))


def test_submission_workflow_exports_pass_offline_contract_checks():
    checker = ROOT / "n8n" / "trial" / "check_exports.py"
    runpy.run_path(str(checker))


@legacy_only
def test_existing_workflows_and_rag_export_are_preserved():
    assert all((WORKFLOWS / f"WF-{number}.json").is_file() for number in range(1, 13))
    assert (WORKFLOWS / "RAG_autorax.json").is_file()
    assert read("WF-3.json")["name"] == "WF-3 Event ingest"
    assert read("WF-14.json")["name"] == "WF-14 Approved strategy planning handoff"


@legacy_only
def test_wf1_remains_five_minute_replay_and_wakes_individual_telegram_worker():
    wf = read("WF-1.json")
    by_name = {node["name"]: node for node in wf["nodes"]}
    interval = by_name["Every 5 minutes"]["parameters"]["rule"]["interval"][0]
    assert wf["settings"]["errorWorkflow"] == "WF-2 Error handler"
    assert interval["field"] == "minutes" and interval["minutesInterval"] == 5
    assert by_name["Run historical replay batch"]["parameters"]["url"].endswith("/v1/pipeline/run-batch")
    assert "New high-risk alerts?" in wf["connections"]
    assert "Start individual Telegram delivery" in by_name
    assert "AUTORAX_TELEGRAM_DISPATCH_WEBHOOK_URL" in by_name["Start individual Telegram delivery"]["parameters"]["url"]
    assert not any(node["type"] == "n8n-nodes-base.telegram" for node in wf["nodes"])
    success_body = next(node["parameters"]["jsonBody"] for node in wf["nodes"]
                        if node["name"] == "Record replay run succeeded")
    assert "telegram_dispatch_started" in success_body


@legacy_only
def test_website_followup_and_manual_telegram_check_are_separate():
    operational = read("WF-15.json")
    by_name = {node["name"]: node for node in operational["nodes"]}
    assert by_name["Website order assessed"]["parameters"]["path"] == "autorax-operational-submission"
    assert "operational_input" in by_name["Prepare order notification"]["parameters"]["jsCode"]
    assert "Ensure one HIGH-risk notification exists" in by_name
    assert "Wake Telegram delivery workflow" in by_name
    assert not any(node["type"] == "n8n-nodes-base.telegram" for node in operational["nodes"])
    assert operational["settings"]["errorWorkflow"] == "WF-2 Error handler"
    test = read("WF-16.json")
    assert test["nodes"][0]["type"] == "n8n-nodes-base.manualTrigger"
    assert not any(node["type"] == "n8n-nodes-base.scheduleTrigger" for node in test["nodes"])


@legacy_only
def test_daily_digest_uses_existing_gmail_credential_and_logs_outcome():
    wf = read("WF-13-daily-digest-email.json")
    by_name = {node["name"]: node for node in wf["nodes"]}
    assert wf["active"] is True
    assert wf["settings"]["errorWorkflow"] == "WF-2 Error handler"
    assert by_name["Send daily digest (Gmail)"]["credentials"]["gmailOAuth2"]["id"] == "cNwkVHIKnkzKW0O8"
    assert "AUTORAX_DAILY_DIGEST_TO" in by_name["Build daily digest"]["parameters"]["jsCode"]
    assert by_name["Send daily digest (Gmail)"]["parameters"]["emailType"] == "html"
    assert any(n["name"] == "Daily 08:00 Africa/Cairo" and n["parameters"]["rule"]["interval"][0]["triggerAtHour"] == 8 for n in wf["nodes"])
    assert "http://api:8000" not in json.dumps(wf)
    assert "Record digest run started" in by_name and "Record digest run succeeded" in by_name
    assert "{{{{" not in by_name["Record digest run succeeded"]["parameters"]["jsonBody"]
    assert "payload?.recommended_actions" in by_name["Build daily digest"]["parameters"]["jsCode"]
    assert "status=pending_review" in by_name["Fetch strategy decisions"]["parameters"]["url"]


@legacy_only
def test_existing_automation_outcomes_are_saved_for_dashboard():
    for number in (1, *range(3, 13), 14, 15, 16, 17, 18):
        wf = read(f"WF-{number}.json")
        bodies = [n.get("parameters", {}).get("jsonBody", "") for n in wf["nodes"]]
        logged = any('/v1/workflows/' in n.get("parameters", {}).get("url", "") and
                     ('"status":"succeeded"' in body or '"status": "succeeded"' in body or
                      '"status": "{{ $json.status }}"' in body)
                     for n, body in zip(wf["nodes"], bodies))
        assert logged, wf["name"]
    rag = read("RAG_autorax.json")
    assert any(n.get("name") == "Log ingestion success" for n in rag["nodes"])
    assert any(n.get("name") == "Wait for vector store and API sync" for n in rag["nodes"])
    classified_outputs = rag["connections"]["Validate and classify document"]["main"]
    assert len(classified_outputs) == 1
    assert [edge["node"] for edge in classified_outputs[0]].count("Sync AutoraX Knowledge API") == 1
    assert {edge["node"] for edge in classified_outputs[0]} == {"Qdrant Vector Store", "Sync AutoraX Knowledge API"}


@legacy_only
def test_wf17_reads_persistent_csv_and_uses_independent_cursor():
    wf = read("WF-17.json")
    by_name = {n["name"]: n for n in wf["nodes"]}
    assert by_name["Check CSV every minute"]["type"] == "n8n-nodes-base.scheduleTrigger"
    assert by_name["Process incoming orders"]["type"] == "n8n-nodes-base.webhook"
    assert by_name["Read CSV progress"]["parameters"]["url"].endswith("/v1/order-processing/status")
    assert "state.remaining <= 0" in by_name["Skip completed or active batches"]["parameters"]["jsCode"]
    assert by_name["Predict and recommend claimed batch"]["parameters"]["url"].endswith("/v1/pipeline/run-batch")
    assert any(q["name"] == "cursor" and q["value"] == "incoming_orders" for q in by_name["Predict and recommend claimed batch"]["parameters"]["queryParameters"]["parameters"])
    assert any(q["name"] == "size" and "batch_size" in q["value"] for q in by_name["Predict and recommend claimed batch"]["parameters"]["queryParameters"]["parameters"])
    assert "Record order processing started" in by_name
    assert "batch_processed_" in by_name["Record order-batch outcome"]["parameters"]["jsonBody"]
    assert any(q["name"] == "channel" and q["value"] == "telegram" for q in by_name["Predict and recommend claimed batch"]["parameters"]["queryParameters"]["parameters"])
    assert wf["connections"]["Predict and recommend claimed batch"]["main"][1][0]["node"] == "Record batch failure"


@legacy_only
def test_wf18_sends_individual_alerts_with_review_recheck_and_retry():
    wf = read("WF-18.json")
    by_name = {n["name"]: n for n in wf["nodes"]}
    assert wf["settings"]["errorWorkflow"] == "WF-2 Error handler"
    assert any(n["name"] == "Check outstanding orders every minute" for n in wf["nodes"])
    assert any(n["name"] == "Immediate Telegram dispatch" for n in wf["nodes"])
    assert "Loop through due order alerts" in by_name
    assert by_name["Loop through due order alerts"]["type"] == "n8n-nodes-base.splitInBatches"
    assert "Record Telegram delivery finished" in by_name
    assert by_name["Send individual Telegram alert"]["retryOnFail"] is True
    assert by_name["Send individual Telegram alert"]["onError"] == "continueErrorOutput"
    assert "claim" in by_name["Recheck review status and claim alert"]["parameters"]["url"]
    assert "telegram/confirmed" in by_name["Record provider-confirmed delivery"]["parameters"]["url"]
    assert "telegram/failed" in by_name["Keep failed delivery queued"]["parameters"]["url"]
    assert any(q["name"] == "limit" and q["value"] == "500" for q in by_name["Fetch due order alerts"]["parameters"]["queryParameters"]["parameters"])


