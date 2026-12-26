# Chicago Taxi Operations Analytics
Independent extension by Sileshi Hirpa, building on the Quad Analytics capstone by Abdulrahman Kittaneh, Nardos Haile, Spartakus Kaviani, and Sileshi Hirpa. The original team's materials remain separate and unchanged. See [INVENTORY.md](INVENTORY.md) for the scoped inventory and verification.
## Status (2026-12-26)
This is work in progress, not a completed production deployment. The independent code currently implements monthly Socrata pagination, retries, immutable page checkpoints and SHA-256 checks, resume, and DuckDB conversion to raw and typed analysis Parquet. Nine unit tests pass, including mocked resume and source-count drift cases. Live 20-row pages were resumed to 40 rows; a 5,000-row page also succeeded. A January 2024 download is in progress. No full-period results are claimed.
Forecasting, allocation simulation, descriptive reproduction, app, and Airflow are not yet implemented or validated. The Sol script is a template tested locally for syntax and array mapping, not run on Sol. No remote or push exists as of this status.
## Data and boundaries
Source: [City of Chicago Taxi Trips (2024-)](https://data.cityofchicago.org/Transportation/Taxi-Trips-2024-/ajtu-isnz), resource `ajtu-isnz`. Train: 2024-01-01 through 2024-12-31; validation: 2025-01-01 through 2025-03-31; test: 2025-04-01 through 2025-06-30. Date filters use inclusive starts and exclusive next-month ends.
The city notes that not all trips are reported, timestamps are rounded to 15 minutes, and some location fields are suppressed. Missing community areas cannot be treated as zero demand. Socrata is mutable: start/end count agreement and checksums detect some drift and corruption but do not establish a transactionally isolated snapshot or historical publication availability. Revisions with unchanged counts can go undetected. Retrieval time and run ID must accompany any analysis.
## Isolated setup
In a fresh checkout, create a dedicated Python 3.11 environment. Do not reuse the GNN environment:
```sh
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements-core.txt
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s tests -v
```
The pinned core dependency is DuckDB. The downloader uses the standard library; it can optionally read `SOCRATA_APP_TOKEN` from the environment. Do not commit tokens or data.
## Download one month
Choose a new run ID for each fresh retrieval. The same ID and page size resume that retrieval; do not use an old ID for a new snapshot. First try a bounded partial run:
```sh
.venv/bin/python -m taxi.download 2024-01 example-run --page-size 5000 --max-pages 1
.venv/bin/python -m taxi.download 2024-01 example-run --page-size 5000
```
Default output is `data/snapshots/<month>/<run-id>/`. Each committed page contains source JSON, raw Parquet, cleaned projection, checksummed manifest, and a commit marker; unfinished attempts remain separate. Completion is recorded only after an empty page and source count agreement. The lock prevents concurrent writers for one run where advisory file locks are supported. Do not analyze partial or uncommitted pages as complete data. A changed source count requires a new run, not replacement of old artifacts.
## Sol template
`scripts/sol_backfill.sbatch` maps array indices 0-17 to January 2024 through June 2025. Create `logs/` before submission, then set an isolated `TAXI_PYTHON` executable, stable `TAXI_RUN_ID`, and absolute `TAXI_BASE` on suitable storage. Submit from the repository root with your actual Sol account and partition flags. Resource limits and shared-filesystem locking/network access must be verified on Sol; neither submission nor execution has been tested there. Rerunning failed indices with the same ID resumes; a different ID creates a separate retrieval. Avoid concurrent jobs for the same month and ID.
## Repository hygiene
Local Git was initialized in this separate folder. `.gitignore` excludes data, environments, logs, credentials and transient outputs. Before publishing, review the staged file list and contents. No remote is configured and nothing has been pushed. Full data, evaluated models, simulated results, and operational evidence must not be represented as completed until actually run and checked.
