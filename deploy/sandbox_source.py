"""Serve a persistent synthetic logistics feed on loopback for WF-27."""
import argparse
import json
import re
import uuid
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


ROUTE = (
    ("factory", "Factory", "Sandbox · Cairo factory", {}),
    ("warehouse", "Storage in", "Sandbox · Giza receiving dock", {"inventory_units": 24}),
    ("warehouse", "Storage out", "Sandbox · Giza dispatch bay", {"inventory_units": 23}),
    ("carrier", "Shipping", "Sandbox · Carrier line haul", {"capacity_units": 1}),
    ("market", "Market", "Sandbox · Alexandria distribution centre", {}),
    ("carrier", "Delivered", "Sandbox · Alexandria delivery", {}),
)


def create_scenario(event_id, order_reference, step_seconds, started):
    prefix = "SBX-" + uuid.uuid4().hex[:16]
    items = []
    for step, (source, stage, location, observations) in enumerate(ROUTE):
        occurred_at = started + timedelta(seconds=step * step_seconds)
        items.append({
            "source": source,
            "stage": stage,
            "external_id": f"{prefix}-{step}",
            "event_id": event_id,
            "occurred_at": occurred_at.isoformat(),
            "location": location,
            **observations,
        })
    return {"synthetic": True, "order_reference": order_reference, "checkpoints": items}


def released(scenario, now):
    return {**scenario, "checkpoints": [
        event for event in scenario["checkpoints"] if datetime.fromisoformat(event["occurred_at"]) <= now
    ]}


def serve(scenario, port):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/feed":
                self.send_error(404)
                return
            body = json.dumps(released(scenario, datetime.now(timezone.utc))).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"Synthetic sandbox feed: http://127.0.0.1:{server.server_port}/feed", flush=True)
        server.serve_forever()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", required=True, type=Path, help="Sandbox JSON state file, reused on restart")
    parser.add_argument("--event-id", required=True, help="Tracked synthetic AutoraX event ID")
    parser.add_argument("--reference", required=True, help="Order reference beginning with AX-SBX-")
    parser.add_argument("--step-seconds", type=int, default=60)
    parser.add_argument("--port", type=int, default=8971)
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", args.event_id):
        parser.error("Invalid event identifier")
    if not re.fullmatch(r"AX-SBX-[A-Za-z0-9_-]{1,40}", args.reference):
        parser.error("Use a dedicated AX-SBX- sandbox order")
    if not 1 <= args.step_seconds <= 3600:
        parser.error("Step interval must be 1–3600 seconds")

    if args.state.exists():
        scenario = json.loads(args.state.read_text(encoding="utf-8"))
    else:
        scenario = create_scenario(args.event_id, args.reference, args.step_seconds, datetime.now(timezone.utc))
        args.state.parent.mkdir(parents=True, exist_ok=True)
        with args.state.open("x", encoding="utf-8") as handle:
            json.dump(scenario, handle, indent=2)
    if (scenario.get("synthetic") is not True or scenario.get("order_reference") != args.reference
            or not scenario.get("checkpoints")
            or any(event["event_id"] != args.event_id for event in scenario["checkpoints"])):
        parser.error("Scenario state belongs to a different order or is not synthetic")
    serve(scenario, args.port)


if __name__ == "__main__":
    main()
