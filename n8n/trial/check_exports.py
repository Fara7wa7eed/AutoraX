"""Check the release exports offline, without starting any workflow."""
import json
from pathlib import Path

root = Path(__file__).resolve().parent / "workflows"
daily = {"AX-04": (7, 0), "AX-05": (7, 15), "AX-08": (7, 30), "AX-15": (8, 0)}
seen = set()
paths = set()
print("Workflow | nodes | production webhook path | enabled schedule")
for file in sorted(root.glob("*.json")):
    workflow = json.loads(file.read_text(encoding="utf-8"))
    code = file.name[:5]
    assert code not in seen, file.name
    seen.add(code)
    assert workflow["active"] is False, code
    nodes = {node["name"]: node for node in workflow["nodes"]}
    assert len(nodes) == len(workflow["nodes"]), code
    for source, outputs in workflow.get("connections", {}).items():
        assert source in nodes, (code, source)
        for groups in outputs.values():
            for group in groups:
                for connection in group or []:
                    assert connection["node"] in nodes, (code, connection)
    schedules = []
    webhook_paths = []
    for node in nodes.values():
        parameters = node["parameters"]
        if node["type"] == "n8n-nodes-base.webhook":
            assert parameters.get("authentication") == "headerAuth", (code, node["name"])
            path = parameters["path"]
            assert path not in paths, (code, path)
            paths.add(path)
            webhook_paths.append("/webhook/" + path)
        if node["type"] == "n8n-nodes-base.scheduleTrigger" and not node.get("disabled"):
            assert workflow["settings"]["timezone"] == "Africa/Cairo", code
            for interval in parameters["rule"]["interval"]:
                assert interval["field"] == "days" and interval.get("daysInterval", 1) == 1, code
                schedules.append((interval["triggerAtHour"], interval.get("triggerAtMinute", 0)))
        url = parameters.get("url", "")
        if isinstance(url, str) and "/v1/" in url:
            assert "https://autorax-api.example.invalid" in url, (code, node["name"])
        for header in parameters.get("headerParameters", {}).get("parameters", []):
            if header.get("name", "").lower() in {"x-admin-token", "x-reviewer-token", "authorization",
                                                "x-autorax-agent", "x-autorax-webhook-token"}:
                assert not header.get("value") or header["value"].startswith("={{"), (code, node["name"])
    assert schedules == ([daily[code]] if code in daily else []), code
    print(f"{code} | {len(nodes)} | {', '.join(webhook_paths) or '—'} | "
          + (f"{schedules[0][0]:02}:{schedules[0][1]:02} Cairo" if schedules else "—"))
assert seen == {f"AX-{number:02}" for number in range(1, 21)}
