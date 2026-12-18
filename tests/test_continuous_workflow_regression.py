"""Regression checks for v4 workflow bootstrap triggers.

The v4 job runs the complete pytest suite before its research loop. Changes to
tests or their shared inputs must therefore start a fresh workflow on main;
otherwise a test-only fix can leave the last research run marked as failed.
"""
from pathlib import Path


WORKFLOW = Path(".github/workflows/continuous_loto7_v4.yml")


def test_v4_push_paths_track_full_suite_and_shared_inputs():
    text = WORKFLOW.read_text(encoding="utf-8")
    paths = text.split("    paths:", 1)[1].split("  schedule:", 1)[0]
    for path in (
        '"tests/**"',
        '"requirements.txt"',
        '"loto7.csv"',
        '"loto7_evolving_agent.py"',
        '"agent_role_council.py"',
    ):
        assert f"- {path}" in paths, f"missing v4 push trigger: {path}"


def test_v4_checks_run_before_research_loop():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert text.index("name: Verify newest evidence and locked historical regressions") < text.index(
        "name: Run continuous v4 research"
    )
    assert "python -m pytest -q tests/test_live_evidence_boundaries.py" in text
    assert "bash scripts/ci_verify_frozen_regressions.sh" in text


def test_wait_mode_has_single_terminal_checkpoint():
    text = WORKFLOW.read_text(encoding="utf-8")
    loop = text.split("          while true; do", 1)[1].split("      - name: Show latest state", 1)[0]
    assert loop.count('if [ "$MODE" = "WAIT_FOR_NEW_DATA" ]; then') == 2
    for branch in loop.split('if [ "$MODE" = "WAIT_FOR_NEW_DATA" ]; then')[1:]:
        first = branch.split("break", 1)[0]
        assert not any(line.strip() == "checkpoint" for line in first.splitlines())
    assert 'elif [ "$MODE" = "VALIDATION_ONLY" ]; then' in loop
    assert loop.rstrip().endswith("checkpoint")
    assert "refresh_sources" in loop
    assert "update_guard" in loop


def test_watchdog_noop_never_queues_a_writer():
    import json
    import subprocess
    text = WORKFLOW.read_text()
    assert text.index("jobs:") < text.index("continuous-research:") < text.index("concurrency:")
    assert "needs.check-result-change.outputs.unchanged != 'true'" in text
    assert "github.event.workflow_run.conclusion == 'success'" in text
    assert "github.event.workflow_run.head_repository.full_name == github.repository" in text
    assert "cancel-in-progress: false" in text
    query = text.split("--jq '", 1)[1].split("'", 1)[0]
    for status, expected in [("skipped", "true"), ("success", "false"), (None, "false")]:
        steps = [{"name": "Recover missing results or reconciliation from fresh main",
                  "conclusion": status}] if status else []
        sample = {"jobs": [{"name": "ensure-result-check", "conclusion": "success", "steps": steps}]}
        assert subprocess.check_output(["jq", "-r", query], input=json.dumps(sample),
                                       text=True).strip() == expected


def test_publication_window_boundaries():
    import subprocess
    text = WORKFLOW.read_text()
    assert text.count("if bash scripts/v4_publication_window.sh; then") == 2
    assert 'cron: "10 8 * * 5"' in text
    for stamp, held in [("51244", False), ("51245", True), ("51645", True),
                        ("51704", True), ("51705", False), ("61300", False)]:
        result = subprocess.run(["bash", "scripts/v4_publication_window.sh", stamp])
        assert result.returncode == (0 if held else 1)


def test_v4_backlog_excludes_running_writer_and_completed_cancellations():
    from datetime import datetime, timezone
    from v4_queue_monitor import inspect_queue
    now = datetime(2026, 12, 19, 1, tzinfo=timezone.utc)
    rows = [dict(id=i, status="in_progress", event="push", created_at="2026-12-19T00:00:00Z")
            for i in range(4)]
    rows[0].update(status="completed", conclusion="cancelled")
    rows[3].update(status="pending", created_at="2026-12-19T00:01:00Z")
    def fetch(path):
        assert path != "runs/0/jobs"
        status = "in_progress" if path == "runs/1/jobs" else "pending"
        return {"jobs": [{"name": "continuous-research", "status": status}]}
    lines = inspect_queue(rows, now, fetch)
    assert len(lines) == 4 and "1/4" in lines[1]
    assert "LONG_WAIT run 2" in lines[2] and "WAITING run 3" in lines[3]
