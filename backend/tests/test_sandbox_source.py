"""Synthetic source release times and stable event identifiers."""
import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path


def test_sandbox_source_releases_ordered_immutable_checkpoints():
    path = Path(__file__).resolve().parents[2] / "deploy" / "sandbox_source.py"
    spec = importlib.util.spec_from_file_location("sandbox_source", path)
    adapter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(adapter)
    start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    scenario = adapter.create_scenario("test-event", "AX-SBX-test", 60, start)
    replayed = json.loads(json.dumps(scenario))
    assert adapter.released(replayed, start - timedelta(seconds=1))["checkpoints"] == []
    first = adapter.released(replayed, start + timedelta(seconds=59))
    assert first["synthetic"] is True
    assert [row["stage"] for row in first["checkpoints"]] == ["Factory"]
    second = adapter.released(replayed, start + timedelta(minutes=1))
    assert [row["stage"] for row in second["checkpoints"]] == ["Factory", "Storage in"]
    assert second["checkpoints"][0] == first["checkpoints"][0]
    final = adapter.released(replayed, start + timedelta(minutes=5))
    assert final["checkpoints"][-1]["stage"] == "Delivered"
    assert len({row["external_id"] for row in final["checkpoints"]}) == 6
    assert all(row["location"].startswith("Sandbox") for row in final["checkpoints"])
    assert all(row["event_id"] == "test-event" for row in final["checkpoints"])
