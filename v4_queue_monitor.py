"""Read-only sample of v4 queue pressure for the existing QA summary."""
from datetime import datetime, timezone
import json
import subprocess
import sys

WORKFLOW = "continuous_loto7_v4.yml"
WAIT_MINUTES = 60


def api(path):
    return json.loads(subprocess.check_output(
        ["gh", "api", "repos/{owner}/{repo}/actions/" + path], timeout=10))


def inspect_queue(rows, now, fetch=api):
    lines = ["## Continuous v4 queue (latest 50 main runs)"]
    cancelled = sum(r.get("conclusion") == "cancelled" for r in rows)
    lines.append(f"- Cancelled runs in sample: {cancelled}/{len(rows)}")
    for row in rows:
        if row["status"] == "completed":
            continue
        run_id = int(row["id"])
        jobs = fetch(f"runs/{run_id}/jobs")["jobs"]
        writers = [j for j in jobs if j["name"] == "continuous-research"]
        if writers and writers[0]["status"] in ("in_progress", "completed"):
            continue
        if not writers and jobs and not all(j["status"] == "completed" for j in jobs):
            continue
        created = datetime.fromisoformat(row["created_at"].replace("Z", "+00:00"))
        minutes = max(0, int((now - created).total_seconds() // 60))
        label = "LONG_WAIT" if minutes >= WAIT_MINUTES else "WAITING"
        lines.append(f"- {label} run {run_id} ({row['event']}): {minutes} min since trigger")
    return lines


if __name__ == "__main__":
    try:
        sample = api(f"workflows/{WORKFLOW}/runs?branch=main&per_page=50")
        for line in inspect_queue(sample["workflow_runs"], datetime.now(timezone.utc)):
            print(line)
            if "LONG_WAIT" in line:
                print("::warning::" + line, file=sys.stderr)
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError):
        print("::warning::v4 queue data unavailable", file=sys.stderr)
        print("## Continuous v4 queue unavailable")
