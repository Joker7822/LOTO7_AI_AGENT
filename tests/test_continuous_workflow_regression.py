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
