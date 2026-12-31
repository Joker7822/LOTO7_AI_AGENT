#!/usr/bin/env bash
# Preserve the remote independently verified result when a concurrent bot
# publishes a v4 checkpoint from an older source report.
set -euo pipefail

git fetch origin main
if git rebase origin/main; then
  exit 0
fi

source_file="loto7_agent_output/source_validation.json"
conflicts="$(git diff --name-only --diff-filter=U)"
if [ "$conflicts" != "$source_file" ]; then
  echo "::error::Research rebase has unexpected conflicting evidence; refusing to override: $conflicts" >&2
  git rebase --abort || true
  exit 1
fi

# During REBASE, --ours is the already-updated main branch, while --theirs is
# the locally replayed research commit. Preserve the remote corroboration.
git checkout --ours -- "$source_file"
if ! python - <<'PY'
from pathlib import Path
import hashlib
import json
import subprocess
import fetch_validate as fv
from joint_set_v2_signal_oos_guard import validate_trusted_source

csv = Path("loto7.csv")
report = Path("loto7_agent_output/source_validation.json")
record = json.loads(report.read_text(encoding="utf-8"))
if record.get("status") != "ok" or record.get("verification") != "verified_two_result_sources":
    raise ValueError("remote result is not independently corroborated")
proof = validate_trusted_source(csv, report)
if not proof["trusted"] or not proof.get("secondary"):
    raise ValueError("remote second-source result is not consistent with current draw CSV")
print("Preserved authoritative concurrent second-source record, round", proof["round"])

# The independent verifier updates the result receipt but does not fetch
# a calendar. Recover only a missing schedule from this exact checkpoint.
# Never replace a remote listing, conflict, or the newer result receipt.
sources = record["sources"]
digest = hashlib.sha256(csv.read_bytes()).hexdigest()
if (fv.schedule_unavailable(sources)
        and record.get("verification_provenance", {}).get("draw_csv_sha256") == digest):
    local = json.loads(subprocess.check_output(["git", "show", f"REBASE_HEAD:{report}"]))
    schedule = fv.prior_draw_schedule(local, fv.latest_row(fv.read_rows(csv)), digest)
    if (schedule and local["latest"] == record["latest"]
            and fv.compare_sources(record["latest"], local["sources"])[0] == record["verification"]
            and not local["sources"].get("schedule_retained_from_verified_prefix")
            and local.get("schedule_continuity") == fv.schedule_continuity(record["latest"], schedule)):
        sources["schedule_refresh_failure"] = sources["official_schedule"]
        sources["official_schedule"] = schedule
        sources["schedule_checkpoint_checked_at_jst"] = local["checked_at_jst"]
        record["schedule_continuity"] = local["schedule_continuity"]
        report.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("Preserved verified next date from same-history checkpoint, round", schedule["round"])
PY
then
  echo "::error::Cannot safely reconcile the remote source with this checkpoint." >&2
  git rebase --abort || true
  exit 1
fi
git add -- "$source_file"
GIT_EDITOR=true git -c core.editor=true rebase --continue
if [ -n "$(git diff --name-only --diff-filter=U)" ]; then
  echo "::error::Research rebase left unresolved conflicts." >&2
  git rebase --abort || true
  exit 1
fi
echo "Research checkpoint rebased while preserving the independently verified remote source."
