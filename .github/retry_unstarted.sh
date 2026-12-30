#!/usr/bin/env bash
# retry_unstarted.sh <run id>: re-runs a workflow run's jobs that GitHub cancelled before they started (no hosted
# runner free: «The job was not acquired by Runner of type hosted», zero steps). A job that ran and failed is a real
# failure: it is left as it is. Needs GH_TOKEN and GITHUB_REPOSITORY; MAX_ATTEMPTS counts the first run too.
set -euo pipefail
run=$1 max=${MAX_ATTEMPTS:-6} pause=${PAUSE:-60} retried=0
api="repos/$GITHUB_REPOSITORY/actions/runs/$run"
while :; do
  state=$(gh api "$api" -q '[.status, .conclusion // "none", .run_attempt] | @tsv') || state=""
  read -r status conclusion attempt <<< "$state" || true
  # GitHub did not answer, the run is still going, or it has not taken the last retry yet
  if [ -z "$state" ] || [ "$status" != completed ] || [ "$attempt" = "$retried" ]; then sleep "$pause"; continue; fi
  if [ "$conclusion" != failure ]; then echo "attempt $attempt: $conclusion, nothing to retry"; exit 0; fi
  ran=$(gh api "$api/jobs" -q '[.jobs[] | select(.conclusion != "success" and .conclusion != "skipped")
        | select(.conclusion != "cancelled" or (.steps | length) > 0)] | length') || { sleep "$pause"; continue; }
  if [ "$ran" != 0 ]; then echo "attempt $attempt: a job ran and failed, a real failure: not retried"; exit 0; fi
  if [ "$attempt" -ge "$max" ]; then echo "attempt $attempt: still no runner, giving up"; exit 1; fi
  echo "attempt $attempt: a job never got a runner, running it again"
  if gh run rerun "$run" -R "$GITHUB_REPOSITORY" --failed; then retried=$attempt; fi
  sleep "$pause"
done
