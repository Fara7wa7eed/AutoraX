"""Validate a checkpoint CSV and optionally submit it to authenticated WF-26."""
import argparse
import csv
import json
import os
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

SOURCE_STAGE = {
    "Factory":"factory", "Storage in":"warehouse", "Storage out":"warehouse",
    "Shipping":"carrier", "Market":"market", "Delivered":"carrier",
}
REQUIRED = {"source","external_id","event_id","occurred_at","stage","location"}
OPTIONAL = {"estimated_delivery","inventory_units","capacity_units","incident_reference"}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def read_rows(path):
    if path.stat().st_size > 2_000_000:
        raise ValueError("Use a CSV under 2 MB.")
    rows = []
    seen = set()
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = reader.fieldnames or []
        if len(fields) != len(set(fields)) or not REQUIRED <= set(fields) <= REQUIRED | OPTIONAL:
            raise ValueError("CSV columns must match the source checkpoint schema.")
        for line, raw in enumerate(reader, 2):
            if line > 501:
                raise ValueError("Use up to 500 checkpoint rows per file.")
            if None in raw:
                raise ValueError(f"Line {line}: too many columns.")
            data = {key:value.strip() for key,value in raw.items() if value and value.strip()}
            try:
                if not REQUIRED <= data.keys() or SOURCE_STAGE.get(data["stage"]) != data["source"]:
                    raise ValueError("missing required value or invalid source/checkpoint pair")
                for field in ("occurred_at","estimated_delivery"):
                    if field in data and datetime.fromisoformat(data[field]).utcoffset() is None:
                        raise ValueError(f"{field} requires a timezone")
                for field in ("inventory_units","capacity_units"):
                    if field in data:
                        data[field] = int(data[field])
                        if data[field] < 0:
                            raise ValueError(f"{field} must be nonnegative")
                if "inventory_units" in data and data["source"] != "warehouse":
                    raise ValueError("inventory requires a warehouse record")
                key = (data["source"],data["external_id"])
                if key in seen:
                    raise ValueError("duplicate source and external ID")
                seen.add(key)
            except ValueError as error:
                raise ValueError(f"Line {line}: {error}") from error
            rows.append((line,data))
    if not rows:
        raise ValueError("The CSV has no data rows.")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_file", type=Path)
    parser.add_argument("--send", action="store_true", help="Send validated rows using WF-26.")
    args = parser.parse_args()
    try:
        rows = read_rows(args.csv_file)
    except (OSError,ValueError) as error:
        parser.error(str(error))
    if not args.send:
        print(f"Validated {len(rows)} records. Run with --send to submit.")
        return
    url = os.environ.get("AUTORAX_SOURCE_WEBHOOK", "")
    header = os.environ.get("AUTORAX_SOURCE_HEADER", "X-Source-Key")
    secret = os.environ.get("AUTORAX_SOURCE_SECRET", "")
    target = urlsplit(url)
    safe_host = target.scheme=="https" or target.scheme=="http" and target.hostname in {"127.0.0.1","localhost","::1"}
    if not safe_host or not target.hostname or target.username or target.password or not secret:
        parser.error("Set the authorized webhook URL and Header Auth secret. Use HTTPS outside loopback.")
    opener = build_opener(NoRedirect())
    failed = 0
    for line,row in rows:
        request = Request(url,headers={"Content-Type":"application/json",header:secret},
                          data=json.dumps(row).encode(),method="POST")
        try:
            with opener.open(request,timeout=20) as response:
                result=json.load(response)
                status=result.get("status")
                if status not in {"accepted","duplicate"}:
                    raise ValueError("unexpected workflow result")
                print(f"Line {line}: {status}")
        except HTTPError as error:
            print(f"Line {line}: HTTP {error.code}")
            failed += 1
        except (URLError,TimeoutError,ValueError,AttributeError):
            print(f"Line {line}: confirmation unavailable")
            failed += 1
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()

