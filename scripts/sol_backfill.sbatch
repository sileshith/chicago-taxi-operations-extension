#!/usr/bin/env bash
#SBATCH --job-name=chicago-taxi-backfill
#SBATCH --array=0-17%2
#SBATCH --cpus-per-task=2
#SBATCH --mem=4G
#SBATCH --time=08:00:00
#SBATCH --output=logs/slurm-%A_%a.out
set -euo pipefail
# Submit from the repository root after creating logs/. Set account and partition
# with sbatch flags appropriate for your Sol allocation. No GNN env is used.
: "${TAXI_PYTHON:?Set TAXI_PYTHON to the isolated Python executable}"
: "${TAXI_RUN_ID:?Set a stable, new snapshot ID; reuse it only to resume}"
: "${TAXI_BASE:?Set TAXI_BASE to an absolute data directory on suitable storage}"
: "${SLURM_SUBMIT_DIR:?Submit from the repository root}"
: "${SLURM_ARRAY_TASK_ID:?Submit as the specified array}"
[[ "$TAXI_PYTHON" = /* && "$TAXI_BASE" = /* ]] || { echo "Use absolute paths" >&2; exit 2; }
months=(2024-01 2024-02 2024-03 2024-04 2024-05 2024-06 2024-07 2024-08 2024-09 2024-10 2024-11 2024-12 2025-01 2025-02 2025-03 2025-04 2025-05 2025-06)
idx="$SLURM_ARRAY_TASK_ID"
[[ "$idx" =~ ^[0-9]+$ ]] && (( idx < ${#months[@]} )) || { echo "Invalid array index" >&2; exit 2; }
cd "$SLURM_SUBMIT_DIR"
export PYTHONDONTWRITEBYTECODE=1
echo "partition=${months[$idx]} run=$TAXI_RUN_ID job=${SLURM_JOB_ID:-unknown}"
"$TAXI_PYTHON" -m taxi.download "${months[$idx]}" "$TAXI_RUN_ID" --base "$TAXI_BASE" --page-size 5000
