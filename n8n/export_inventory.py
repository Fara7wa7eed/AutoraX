"""Generate the browser-safe workflow inventory from local exports."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def build():
    entries = []
    for path in (ROOT / "n8n/workflows").glob("*.json"):
        wf = json.loads(path.read_text(encoding="utf8"))
        nodes = []
        for node in wf["nodes"]:
            kind = node["type"].rsplit(".", 1)[-1]
            if kind == "stickyNote":
                continue
            links = wf.get("connections", {}).get(node["name"], {})
            next_nodes = [edge["node"] for groups in links.values() for group in groups if group for edge in group]
            nodes.append({"name": node["name"], "kind": kind, "next": next_nodes})
        match = re.match(r"WF-(\d+)", path.name)
        entries.append({"id": f"WF-{match[1]}" if match else path.stem, "name":wf["name"], "nodes":nodes})
    entries.sort(key=lambda x:int(x["id"][3:]) if x["id"].startswith("WF-") else 999)
    return entries


if __name__ == "__main__":
    dest = ROOT / "frontend/src/workflow-inventory.json"
    dest.write_text(json.dumps(build(),ensure_ascii=False,indent=2)+"\n",encoding="utf8")
