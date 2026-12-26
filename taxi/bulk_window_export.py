"""Windowed, checked bulk CSV export; preserves attempts and never overwrites."""
import datetime as dt
import json, os, shutil, sys, time, uuid
from . import bulk_monthly_export as m

def windows(month):
    start, end = m.bounds(month)
    a, stop = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
    result = []
    while a < stop:
        b = min(a + dt.timedelta(days=7), stop)
        result.append((a.isoformat(), b.isoformat()))
        a = b
    return result

def where(a, b):
    return f"trip_start_timestamp >= '{a}T00:00:00' AND trip_start_timestamp < '{b}T00:00:00'"

def validate(path, a, b, before, after):
    n, ids, missing, first, last, bad = m.check_csv(path, a, b)
    if not (n == ids == before == after and missing == 0 and bad == 0):
        raise ValueError(f"verification mismatch: {before}, {after}, {(n, ids, missing, first, last, bad)}")
    return {"rows": n, "distinct_ids": ids, "missing_ids": missing, "first": first, "last": last, "bad_dates": bad, "sha256": m.digest(path)}

def collect(run, a, b, index):
    clause = where(a, b)
    for retry in range(3):
        attempt = run / f"window-{index:02d}-try-{retry + 1}"
        attempt.mkdir(exist_ok=False)
        try:
            print(f"{a}..{b}: attempt {retry + 1}, source count", flush=True)
            before = m.source_count(clause, attempt / "source-count-start.json")
            if not 0 < before < m.LIMIT:
                raise ValueError(f"source count outside safe limit: {before}")
            path = attempt / "trips.csv"
            print(f"{a}..{b}: downloading {before} source rows", flush=True)
            m.curl_to(path, ".csv", {"$where": clause, "$limit": str(m.LIMIT)})
            after = m.source_count(clause, attempt / "source-count-end.json")
            checks = validate(path, a, b, before, after)
            checks.update({"start": a, "end_exclusive": b, "source_count_start": before, "source_count_end": after})
            with (attempt / "checks.json").open("x") as out:
                json.dump(checks, out, indent=2)
            print(f"{a}..{b}: verified {checks['rows']} rows in {attempt}", flush=True)
            return path, checks
        except Exception as exc:
            print(f"{a}..{b}: attempt {retry + 1} failed; retained {attempt}: {exc}", flush=True)
            if retry == 2:
                raise
            time.sleep(2 ** retry)

def merge(paths, dest):
    header = None
    with dest.open("xb") as out:
        for path in paths:
            with path.open("rb") as src:
                current = src.readline()
                if not current.endswith(b"\n"):
                    raise ValueError(f"missing header newline: {path}")
                if header is None:
                    header = current
                    out.write(header)
                elif current != header:
                    raise ValueError(f"header mismatch: {path}")
                src.seek(-1, 2)
                if src.read(1) != b"\n":
                    raise ValueError(f"missing final newline: {path}")
                src.seek(len(current))
                shutil.copyfileobj(src, out, 1048576)

def export_one(month):
    start, end = m.bounds(month)
    m.LAND.mkdir(parents=True, exist_ok=True)
    final = m.LAND / (month + ".csv")
    if final.exists():
        raise FileExistsError(f"refusing existing file: {final}")
    run = m.ROOT / "window-export-attempts" / (month + "-" + uuid.uuid4().hex)
    run.mkdir(parents=True, exist_ok=False)
    print(f"{month}: monthly source count", flush=True)
    before = m.source_count(where(start, end), run / "source-count-start.json")
    if not 0 < before < m.LIMIT:
        raise ValueError(f"monthly source count outside safe limit: {before}")
    paths, segments = [], []
    for index, (a, b) in enumerate(windows(month), 1):
        path, checks = collect(run, a, b, index)
        paths.append(path)
        segments.append({"path": str(path), **checks})
    merged = run / "trips.csv"
    merge(paths, merged)
    after = m.source_count(where(start, end), run / "source-count-end.json")
    checks = validate(merged, start, end, before, after)
    if sum(s["rows"] for s in segments) != checks["rows"]:
        raise ValueError("window and monthly row counts disagree")
    checks.update({"month": month, "start": start, "end_exclusive": end, "source_count_start": before, "source_count_end": after, "source": m.BASE, "method": "seven-day windows", "segments": segments, "note": "Matching counts do not prove snapshot isolation"})
    with (run / "checks.json").open("x") as out:
        json.dump(checks, out, indent=2)
    os.link(merged, final)
    print(f"{month}: placed {final}, {checks['rows']:,} rows; checks in {run}", flush=True)

if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("supply YYYY-MM months")
    for month in sys.argv[1:]:
        export_one(month)
