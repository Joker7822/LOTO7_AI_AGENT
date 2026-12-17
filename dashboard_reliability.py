"""Rolling main-branch Actions observations. No workflow or model authority."""
from datetime import timedelta, timezone
import json
import subprocess
from urllib.parse import urlencode

from research_health_monitor import WORKERS, timestamp

REPO = "Joker7822/LOTO7_AI_AGENT"
FAILED = {"failure", "timed_out", "startup_failure", "action_required"}
EVENTS = {"schedule", "workflow_dispatch", "workflow_run", "push"}


def runs(filename, now):
    since = (now - timedelta(days=30)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    found = {}
    for page in range(1, 11):
        query = urlencode(dict(branch="main", created=">=" + since, page=page, per_page=100))
        path = f"repos/{REPO}/actions/workflows/{filename}/runs?{query}"
        data = json.loads(subprocess.check_output(["gh", "api", path], timeout=15))
        total = data["total_count"]
        if type(total) is not int or not 0 <= total <= 1000:
            raise ValueError("incomplete range")
        for row in data["workflow_runs"]:
            found[row["id"]] = row
        if len(found) == total:
            return list(found.values())
        if len(data["workflow_runs"]) < 100:
            break
    raise ValueError("missing pages")


def summarize(name, rows, now):
    valid = []
    for row in rows:
        if (row["head_branch"] != "main" or row["event"] not in EVENTS
                or (row.get("head_repository") or {}).get("full_name") != REPO):
            continue
        created = timestamp(row["created_at"])
        if not now - timedelta(days=30) <= created <= now:
            continue
        if row["status"] != "completed":
            continue
        end = timestamp(row["updated_at"])
        if not created <= end <= now or type(row["id"]) is not int or row["id"] <= 0:
            raise ValueError("invalid observation")
        valid.append((end, row["id"], row))
    incidents, intervals, repairs = [], [], []
    auto = successes = failures = excluded = 0
    last_repair = None
    open_issue = None
    timeouts = {}
    weeks = [0, 0]
    for end, ident, row in sorted(valid):
        result = row["conclusion"]
        if result not in FAILED | {"success"}:
            excluded += 1
            continue
        if (name == "pair_context" and row["event"] == "workflow_dispatch"
                and (row.get("actor") or {}).get("login") == "github-actions[bot]"
                and row.get("run_attempt") == 1
                and row.get("display_title") in timeouts
                and timeouts[row["display_title"]] <= timestamp(row["created_at"])):
            auto += 1
            successes += int(result == "success")
        if result == "timed_out":
            timeouts[f"Pair recovery from {ident}"] = end
        if result in FAILED:
            failures += 1
            if open_issue is None:
                if last_repair is not None:
                    intervals.append((end - last_repair).total_seconds())
                open_issue = end
                incidents.append(dict(run=ident, at=end.isoformat(), cause=result, restored=None, seconds=None))
                if end >= now - timedelta(days=7):
                    weeks[0] += 1
                elif end >= now - timedelta(days=14):
                    weeks[1] += 1
        elif open_issue is not None and timestamp(row["created_at"]) >= open_issue:
            duration = int((end - open_issue).total_seconds())
            repairs.append(duration)
            incidents[-1].update(restored=ident, seconds=duration)
            last_repair = end
            open_issue = None
    return dict(evaluated=len(valid)-excluded, excluded=excluded, failed=failures,
                incidents=len(incidents), unresolved=open_issue is not None,
                recent=weeks[0], previous=weeks[1], automatic=auto, succeeded=successes,
                mttr=round(sum(repairs)/len(repairs)) if repairs else None,
                mtbf=round(sum(intervals)/len(intervals)) if intervals else None,
                history=incidents[-5:][::-1])


def collect_history(now):
    results = {}
    for key, (filename, _) in WORKERS.items():
        try:
            results[key] = summarize(key, runs(filename, now), now)
        except (subprocess.SubprocessError, OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError):
            results[key] = None
    return results
