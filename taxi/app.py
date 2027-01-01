"""Read-only local analyst dashboard for explicitly selected outputs."""
import argparse
import html
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
import duckdb

def esc(value):
    return html.escape("" if value is None else str(value), quote=True)

def table(columns, rows):
    head = "".join(f"<th>{esc(c)}</th>" for c in columns)
    body = "".join("<tr>" + "".join(f"<td>{esc(v)}</td>" for v in row) + "</tr>" for row in rows)
    return f"<div class='scroll'><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"

def query(con, folder, filename, sql, args=()):
    file = Path(folder) / filename
    if not file.is_file():
        raise ValueError(f"Missing output: {file}")
    cur = con.execute(sql, [str(file), *args])
    return table([d[0] for d in cur.description], cur.fetchall())

def freshness(folder):
    path = Path(folder) / "provenance.json"
    data = json.loads(path.read_text())
    snaps = data.get("snapshots", [])
    rows = [(s.get("month"), s.get("rows"), s.get("completed_at")) for s in snaps]
    return table(["Month", "Rows", "Snapshot completed (UTC)"], rows)

def experiment_section(folder):
    """Allocation experiment view. Every policy number shown here is simulated."""
    r = json.loads((Path(folder) / "report.json").read_text())
    if not r.get("simulated"):
        raise ValueError("Experiment report is not labelled as simulated")
    def row(name, x, unit):
        return (name, f"{x['control']:.2f}", f"{x['treatment']:.2f}", f"{x['estimate']:+.2f} {unit}", f"{x['ci'][0]:+.2f} to {x['ci'][1]:+.2f}")
    g, fleet = r["guardrails"], r["config"]["simulation"]["primary_fleet"]
    rows = [row(f"Requests served, fleet {fleet} (primary)", r["primary"], "pp")]
    rows += [row(f"Requests served, fleet {k}", v, "pp") for k, v in r["secondary_fleets"].items()]
    rows += [row("Served outside 10 busiest areas (guardrail)", g["low_volume_fulfilment_pp"], "pp"),
             row("Empty minutes per served trip (guardrail)", g["empty_minutes_per_served_trip"], "min"),
             row("Reference: hourly demand known in advance", r["reference"]["perfect_foresight_vs_control"], "pp")]
    b = r["forecast_benchmark"]
    scores = [(k.replace("_", " "), f"{b[k]['mae']:.2f}", f"{b[k]['wape']:.1%}") for k in ("control_2024_profile", "last_week_same_hour", "treatment_forecast")]
    return "".join([f"<p>Selected output: <code>{esc(folder)}</code> ({esc(r['split'])}, {esc(r['period'][0])} to {esc(r['period'][1])}, {esc(r['replications'])} paired runs)</p>",
        f"<p><strong>{esc(r['decision'])}</strong></p>",
        table(["Simulated outcome", "Control: 2024 pattern", "Treatment: forecast", "Difference", "95% interval"], rows),
        "<h3>Forecast accuracy on recorded pickups</h3>", table(["Forecast", "MAE", "WAPE"], scores)])

def render_page(aggregate=None, forecast=None, simulation=None, area=1, split="test", experiment=None):
    if area not in range(1, 78) or split not in ("validation", "test"):
        raise ValueError("Invalid area or split")
    con = duckdb.connect()
    parts = ["""<!doctype html><html><head><meta charset="utf-8"><title>Chicago taxi analyst</title>
    <style>body{font:16px system-ui;margin:0;background:#eef3f6;color:#12212d}main{max-width:1080px;margin:auto;padding:28px}h1{margin-bottom:4px}section{background:white;border-radius:12px;padding:20px;margin:18px 0;box-shadow:0 1px 5px #cad5df}.note{background:#fff5dc;padding:12px;border-radius:8px}.scroll{overflow:auto}table{border-collapse:collapse;width:100%;font-size:14px}th,td{text-align:left;border-bottom:1px solid #dce5ec;padding:8px}th{background:#ecf4f8}label{margin-right:8px}input,select,button{font:inherit;padding:5px}code{overflow-wrap:anywhere}</style></head><body><main>
    <h1>Chicago taxi • analyst prototype</h1><p>Read-only, local and retrospective. Not a dispatch system.</p>"""]
    try:
        parts.append("<section><h2>Historical activity & freshness</h2>")
        if aggregate:
            parts.append(f"<p>Selected output: <code>{esc(aggregate)}</code></p>")
            parts.append("<p class='note'>Snapshot completion is retrieval time, not publisher freshness. Records can be late or revised; city trips may be missing. Unknown pickup areas are retained in quality counts.</p>")
            parts.append(freshness(aggregate))
            parts.append("<h3>Monthly quality</h3>")
            parts.append(query(con, aggregate, "quality.parquet", "SELECT * FROM read_parquet(?) ORDER BY month"))
            parts.append("<h3>Top reported pickup areas</h3>")
            parts.append(query(con, aggregate, "community.parquet", "SELECT pickup_community_area AS area, sum(pickups) AS pickups, sum(receipt_sum) AS reported_receipts FROM read_parquet(?) WHERE pickup_community_area IS NOT NULL GROUP BY 1 ORDER BY 2 DESC LIMIT 10"))
            parts.append("<h3>Reported pickups by local clock hour</h3>")
            parts.append(query(con, aggregate, "hour_of_week.parquet", "SELECT hour_of_day, sum(pickups) AS pickups FROM read_parquet(?) GROUP BY 1 ORDER BY 1"))
        else:
            parts.append("<p>No aggregate output selected.</p>")
        parts.append("</section><section><h2>Pickup forecasts • retrospective experiment</h2>")
        parts.append("<p class='note'>Not verified point-in-time: 2024 records are assumed available at cutoff. Publication lag, revisions and DST ambiguity limit interpretation.</p>")
        parts.append(f"<form><label>Community area <input name='area' type='number' min='1' max='77' value='{area}'></label><label>Split <select name='split'><option value='validation' {'selected' if split == 'validation' else ''}>Validation</option><option value='test' {'selected' if split == 'test' else ''}>Test</option></select></label><button>View</button></form>")
        if forecast:
            parts.append(f"<p>Selected output: <code>{esc(forecast)}</code></p><h3>Chronological evaluation</h3>")
            parts.append(query(con, forecast, "metrics.parquet", "SELECT * FROM read_parquet(?) WHERE split=? ORDER BY model", (split,)))
            parts.append("<h3>First 24 local hours in selected split</h3>")
            parts.append(query(con, forecast, "predictions.parquet", "SELECT pickup_hour, actual, area_mean, history_mean, recent_mean FROM read_parquet(?) WHERE area=? AND split=? ORDER BY pickup_hour LIMIT 24", (area, split)))
        else:
            parts.append("<p>No forecast output selected.</p>")
        parts.append("</section><section><h2>Allocation comparison • SIMULATED</h2><p class='note'>Idealized one-trip-per-taxi, instant placement. Not observed outcomes or proof of operational benefit.</p>")
        if simulation:
            parts.append(f"<p>Selected output: <code>{esc(simulation)}</code></p>")
            parts.append(query(con, simulation, "summary.parquet", "SELECT * FROM read_parquet(?) WHERE split=? ORDER BY policy", (split,)))
        else:
            parts.append("<p>No simulation output selected.</p>")
        parts.append("</section>")
        if experiment:
            parts.append("<section><h2>Allocation experiment • SIMULATED</h2><p class='note'>One hypothetical fleet, assumed size, reported trips as requests. Not a field experiment and not evidence of real operational impact.</p>")
            parts.append(experiment_section(experiment))
            parts.append("</section>")
    except (OSError, ValueError, KeyError, duckdb.Error, json.JSONDecodeError) as exc:
        parts.append(f"<p class='note'>Cannot read selected output: {esc(exc)}</p></section>")
    finally:
        con.close()
    parts.append("</main></body></html>")
    return "".join(parts)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--aggregate", type=Path)
    parser.add_argument("--forecast", type=Path)
    parser.add_argument("--simulation", type=Path)
    parser.add_argument("--experiment", type=Path)
    parser.add_argument("--port", type=int, default=8501)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("invalid port")
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            host = self.headers.get("Host", "").split(":")[0]
            if host not in ("localhost", "127.0.0.1") or urlsplit(self.path).path != "/":
                self.send_error(404)
                return
            params = parse_qs(urlsplit(self.path).query)
            try:
                area = int(params.get("area", ["1"])[0])
                split = params.get("split", ["test"])[0]
                page = render_page(args.aggregate, args.forecast, args.simulation, area, split, args.experiment).encode()
            except ValueError:
                self.send_error(400, "Invalid filter")
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(page)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(page)
    server = HTTPServer(("127.0.0.1", args.port), Handler)
    print(f"Local dashboard: http://127.0.0.1:{args.port}/", flush=True)
    server.serve_forever()

if __name__ == "__main__":
    main()
