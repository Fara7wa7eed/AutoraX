import json
from io import BytesIO
from zipfile import ZipFile

from app.config import settings
from conftest import make_event


def test_archive_preserves_results_and_requires_admin(client, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "results_archive_dir", str(tmp_path))
    url = "/v1/results/archives"
    assert client.post(url).status_code == 401
    assert client.post("/v1/events", json=make_event("archive-1")).status_code == 201

    admin = {"X-Admin-Token": settings.admin_token}
    response = client.post(url, headers=admin)
    assert response.status_code == 201, response.text
    result = response.json()
    assert result["row_counts"]["events"] == 1
    assert result["row_counts"]["predictions"] == 0
    assert sorted(path.name for path in tmp_path.iterdir()) == [result["name"]]
    assert client.get(result["download_path"]).status_code == 401
    assert client.get(f"{url}/missing.zip", headers=admin).status_code == 404

    download = client.get(result["download_path"], headers=admin)
    assert download.status_code == 200
    with ZipFile(BytesIO(download.content)) as archive:
        assert json.loads(archive.read("manifest.json"))["row_counts"] == result["row_counts"]
        assert json.loads(archive.read("events.jsonl"))["event_id"] == "archive-1"
        assert "workflow_executions.jsonl" in archive.namelist()
