"""Direct monthly CSV export with checked, non-clobbering publication."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid
import duckdb
ROOT = Path(__file__).resolve().parents[1] / "data" / "snapshots"
LAND = ROOT / "manual-exports-20261226"
BASE = "https://data.cityofchicago.org/resource/ajtu-isnz"
LIMIT = 10000000
def bounds(month):
    start = dt.date.fromisoformat(month + "-01")
    if start < dt.date(2024, 5, 1) or start > dt.date(2025, 6, 1):
        raise ValueError("month outside requested range")
    end = dt.date(start.year + (start.month == 12), start.month % 12 + 1, 1)
    return start.isoformat(), end.isoformat()
def curl_to(dest, suffix, params):
    args = ["curl", "-fsS", "--compressed", "--connect-timeout", "30", "--max-time", "1800", "-G", BASE + suffix]
    for key, value in params.items():
        args.extend(["--data-urlencode", key + "=" + value])
    with dest.open("xb") as out:
        subprocess.run(args, stdout=out, check=True)
def source_count(where, dest):
    curl_to(dest, ".json", {"$select": "count(*) as n", "$where": where})
    return int(json.loads(dest.read_text())[0]["n"])
def check_csv(path, start, end):
    sql = """SELECT count(*), count(DISTINCT trip_id), count(*) FILTER (WHERE trip_id IS NULL OR trip_id = ''), min(trip_start_timestamp), max(trip_start_timestamp), count(*) FILTER (WHERE try_cast(trip_start_timestamp AS TIMESTAMP) IS NULL OR try_cast(trip_start_timestamp AS TIMESTAMP) < ?::TIMESTAMP OR try_cast(trip_start_timestamp AS TIMESTAMP) >= ?::TIMESTAMP) FROM read_csv(?, all_varchar=true)"""
    return duckdb.connect().execute(sql, [start, end, str(path)]).fetchone()
def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1048576), b""):
            h.update(chunk)
    return h.hexdigest()
def export_one(month):
    start, end = bounds(month)
    LAND.mkdir(parents=True, exist_ok=True)
    final = LAND / (month + ".csv")
    if final.exists():
        raise FileExistsError(f"refusing existing file: {final}")
    where = f"trip_start_timestamp >= '{start}T00:00:00' AND trip_start_timestamp < '{end}T00:00:00'"
    for retry in range(3):
        attempt = ROOT / "bulk-export-attempts" / (month + "-" + uuid.uuid4().hex)
        attempt.mkdir(parents=True, exist_ok=False)
        try:
            print(f"{month}: attempt {retry + 1}, source count", flush=True)
            before = source_count(where, attempt / "source-count-start.json")
            if not 0 < before < LIMIT:
                raise ValueError(f"source count outside safe limit: {before}")
            path = attempt / "trips.csv"
            print(f"{month}: downloading {before} source rows", flush=True)
            curl_to(path, ".csv", {"$where": where, "$limit": str(LIMIT)})
            after = source_count(where, attempt / "source-count-end.json")
            n, ids, missing, first, last, bad = check_csv(path, start, end)
            if not (n == ids == before == after and missing == 0 and bad == 0):
                raise ValueError(f"verification mismatch: {before}, {after}, {(n, ids, missing, first, last, bad)}")
            checks = {"month": month, "start": start, "end_exclusive": end, "source_count_start": before, "source_count_end": after, "rows": n, "distinct_ids": ids, "missing_ids": missing, "first": first, "last": last, "bad_dates": bad, "sha256": digest(path), "source": BASE, "note": "Matching counts do not prove snapshot isolation"}
            with (attempt / "checks.json").open("x") as out:
                json.dump(checks, out, indent=2)
            os.link(path, final)
            print(f"{month}: placed {final}, {n:,} rows; checks in {attempt}", flush=True)
            return
        except FileExistsError:
            raise
        except Exception as exc:
            print(f"{month}: attempt {retry + 1} failed; retained {attempt}: {exc}", flush=True)
            if retry == 2:
                raise
            time.sleep(2 ** retry)
if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("supply YYYY-MM months")
    for month in sys.argv[1:]:
        export_one(month)
