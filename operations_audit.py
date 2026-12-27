"""Read-only checks. Also runnable outside Actions against a fresh checkout."""
import argparse
import csv
from datetime import datetime, time, timedelta, timezone
from production_publication_status import final_audit, inspect, stamp
import json
import os
from pathlib import Path
import urllib.request

JST = timezone(timedelta(hours=9))
# Alert budgets in hours, allowing delays beyond the nominal cron period.
BUDGETS = {"dashboard_ops_snapshot": 3, "always_on_accuracy_research": 4,
           "research_health_monitor": 10, "friday_result_check_watchdog": 26,
           "weekly_production_publisher": 8 * 24,
           "friday_production_publication_watchdog": 8 * 24}


def run_health(runs, now, hours):
    successful = [datetime.fromisoformat(r["created_at"]) for r in runs
                  if r["conclusion"] == "success" and r["head_branch"] == "main"
                  and r["event"] in ("schedule", "workflow_run", "workflow_dispatch", "push")]
    if not successful:
        return "NO_SUCCESS"
    age = now - max(successful)
    return "OK" if timedelta() <= age <= timedelta(hours=hours) else "STALE"


PUBLICATION_JOBS = ("weekly_production_publisher", "weekly_production_fallback",
                    "friday_production_publication_watchdog")


def publication_check(root, now):
    """A scheduled wakeup alone never proves publication."""
    if now.tzinfo is None:
        raise ValueError("timezone-aware clock required")
    local = now.astimezone(JST)
    if local.weekday() == 4 and local.time() < time(17, 1):
        if local.time() < time(13):
            return "BEFORE_WINDOW", local.date()
        status = inspect(root, local)["status"]
        return status, local.date()
    report = final_audit(root, local)
    return report["status"], datetime.fromisoformat(report["audited_draw_date"]).date()


def schedule_health(runs, day):
    """Measure actual start time. Exclude event wakes, delayed jobs and reruns."""
    for run in runs:
        if (run.get("event") != "schedule" or run.get("head_branch") != "main"
                or run.get("conclusion") != "success" or run.get("run_attempt", 1) != 1):
            continue
        started = stamp(run["run_started_at"])
        if started.date() == day and time(13) <= started.time() < time(17):
            return "IN_WINDOW"
    return "NO_IN_WINDOW_SUCCESS"


def audit_publication(root, now, actions):
    status, day = publication_check(root, now)
    lines = [f"発行監査 {day} JST — {status}"]
    failures = []
    if status not in {"BEFORE_WINDOW", "SKIPPED_NO_DRAW", "VERIFIED_PUBLISHED", "NEEDS_PUBLICATION"}:
        failures.append(status)
    if status == "NEEDS_PUBLICATION":
        print("::warning::Publication still pending during the open window")
    if actions and status not in {"SKIPPED_NO_DRAW", "BEFORE_WINDOW"}:
        local = now.astimezone(JST)
        closed = day < local.date() or local.time() >= time(17)
        for name in PUBLICATION_JOBS:
            try:
                result = schedule_health(recent_runs(name, scheduled=True), day)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                result = "UNKNOWN " + type(exc).__name__
                failures.append("schedule check " + name)
            if result == "NO_IN_WINDOW_SUCCESS":
                if closed:
                    print(f"::warning::{day} {name} had no successful scheduled start during 13:00-17:00 JST")
                else:
                    result = "WINDOW_OPEN"
            lines.append(f"- {name} — {result}")
    print("\n".join(lines))
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as stream:
            stream.write("### " + "\n".join(lines) + "\n\n")
    return failures


def recent_runs(name, *, scheduled=False):
    url = ("https://api.github.com/repos/Joker7822/LOTO7_AI_AGENT/actions/workflows/"
           + name + ".yml/runs?branch=main&per_page=50")
    if scheduled:
        # Query cron separately so frequent workflow_run events cannot crowd it out.
        url += "&event=schedule"
    headers = {"Accept": "application/vnd.github+json"}
    if os.getenv("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=15) as response:
        return json.load(response)["workflow_runs"]


def effect(out):
    state = json.loads((out / "future_holdout_state.json").read_text())
    with (out / "future_holdout_results.csv").open(encoding="utf-8-sig", newline="") as f:
        records = list(csv.DictReader(f))
    if [int(r["round"]) for r in records] != state["graded_rounds"]:
        raise ValueError("holdout history mismatch")
    trusted = []
    for row in records:
        frozen = datetime.fromisoformat(row["frozen_at_jst"])
        if frozen.tzinfo is None or frozen >= datetime.fromisoformat(row["draw_date"] + "T18:00:00+09:00"):
            raise ValueError("missing pre-draw evidence")
        if row["trusted"].lower() == "true" and row["source_verification"] == "verified_two_result_sources":
            trusted.append(row)
    n = len(trusted)
    if n != state["trusted_draws"] or not n:
        raise ValueError("trusted holdout count mismatch")
    result = {"trusted": n, "required": state["horizon_trusted_draws"],
              "interpretation": "incomplete" if n < state["horizon_trusted_draws"] else "review registered gates",
              "promotion_authorized": False}
    for opponent in ("champion", "random"):
        differences = [float(r["holdout_score"]) - float(r[opponent + "_score"]) for r in trusted]
        if not abs(sum(differences) - state["sum_delta_vs_" + opponent]) <= 0.000002 * n:
            raise ValueError("score history mismatch")
        result[opponent] = {"mean_score_delta": round(sum(differences) / n, 6),
                            "wins": sum(x > 0 for x in differences)}
    return result


def dashboard_matches(root, out, snapshot):
    from public_issued_prediction import preview
    source = json.loads((out / "source_validation.json").read_text())
    state = json.loads((out / "weekly_production_prediction_state.json").read_text())
    return preview(root, source, state)[0] == snapshot["latest_prediction"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--actions", action="store_true")
    args = parser.parse_args()
    root = Path.cwd()
    out = root / "loto7_agent_output"
    now = datetime.now(JST)
    failures = audit_publication(root, now, args.actions)
    if args.actions:
        for name, hours in BUDGETS.items():
            try:
                health = run_health(recent_runs(name), now, hours)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                health = "UNKNOWN " + type(exc).__name__
            print(name, health)
            if health != "OK":
                failures.append(name)
    for path in sorted(out.rglob("*.jsonl")):
        size = path.stat().st_size
        if size >= 10 * 1024**2:
            print(f"::warning::{path.name} {size / 1024**2:.2f} MiB. Review archival before further growth.")
    print("Prospective scores", json.dumps(effect(out)))
    snapshot = json.loads((root / "docs/data/dashboard_snapshot.json").read_text())
    age = now - datetime.fromisoformat(snapshot["generated_at_jst"])
    if not timedelta() <= age <= timedelta(hours=3):
        failures.append("snapshot age")
    if not dashboard_matches(root, out, snapshot):
        failures.append("dashboard differs from ledger")
    if failures:
        raise SystemExit("Review: " + ", ".join(failures))


if __name__ == "__main__":
    main()
