from pathlib import Path


def test_preview_saves_valid_records_and_resumes_without_duplicates(client, monkeypatch):
    def unexpected_dispatch(*args, created, **kwargs):
        assert created is False
        return "not_configured"

    monkeypatch.setattr("app.routers.events.trigger_operational_followup", unexpected_dispatch)
    template = Path("../frontend/public/samples/operational_shipments.csv").read_text(encoding="utf-8")
    header, valid = template.splitlines()
    incomplete = valid.replace("SUBMISSION-SYNTHETIC-001", "SUBMISSION-INCOMPLETE").replace(",4,Sporting", ",,Sporting")
    contents = "\n".join((header, valid, valid, incomplete))
    url = "/v1/shipments/import-csv"
    response = client.post(url, json={"csv_text": contents})
    assert response.status_code == 200, response.text
    assert [row["status"] for row in response.json()["rows"]] == ["ready", "duplicate_in_file", "invalid"]
    response = client.post(url, json={"csv_text": contents, "preview": False})
    assert response.status_code == 200, response.text
    verified = response.json()["rows"][0]
    assert verified["status"] == "saved"
    assert verified["tier"] in {"HIGH", "MEDIUM", "LOW"}
    assert client.get(f"/v1/events/{verified['event_id']}").json()["predictions"]
    retry = client.post(url, json={"csv_text": contents, "preview": False}).json()["rows"][0]
    assert retry["status"] == "already_saved"
    assert retry["event_id"] == verified["event_id"]
