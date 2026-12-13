"""Publication recovery contracts with behavioral tests in test_production_publication_status."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1] / ".github" / "workflows"

def test_publisher_has_off_zero_crons_and_guarded_wakeup():
    text = (ROOT / "weekly_production_publisher.yml").read_text(encoding="utf-8")
    for cron in ("7 2 * * 5","13 3 * * 5","17 4 * * 5"):
        assert f'cron: "{cron}"' in text
    assert re.search(r"(?m)^  push:\n    branches: \[main\]",text)
    assert "Pair Context v2 Numeric Diagnostics" in text
    assert "github.event.workflow_run.head_repository.full_name == github.repository" in text
    assert "production_publication_status.py --github-output" in text
    assert "production_ticket_geometry35.py --verify-canonical" in text
    assert "git merge-base --is-ancestor" in text

def test_fallback_has_independent_off_zero_cron_and_same_cutoff():
    text = (ROOT / "weekly_production_fallback.yml").read_text(encoding="utf-8")
    assert 'cron: "23 5 * * 5"' in text
    assert "production_publication_status.py --github-output" in text
    assert "production_publication_deadline.py --before-push" in text
    assert "production_ticket_geometry35.py --verify-canonical" in text
    assert "Remote canonical publication verification" in text

def test_watchdog_cannot_publish_outside_friday_gate_and_uses_canonical_dispatch():
    text=(ROOT/"friday_production_publication_watchdog.yml").read_text(encoding="utf-8")
    assert 'cron: "0,15,30,45 4-7 * * 5"' in text
    assert 'cron: "1 8 * * 5"' in text
    assert "workflow_run:" in text and "types: [completed]" in text
    assert "github.event.workflow_run.head_repository.full_name == github.repository" in text
    assert "github.event.workflow_run.event != 'pull_request'" in text
    assert "production_publication_status.py --github-output" in text
    assert "steps.publication.outputs.publish == 'true'" in text
    assert 'if [ "$STATUS" != "NEEDS_PUBLICATION" ]; then' in text
    assert text.index("Final recovery check") < text.index("gh workflow run weekly_production_publisher.yml")
    assert "git reset --hard FETCH_HEAD" in text
    assert "DISPATCHED (not yet published)" in text
    assert "PUBLISHER_ACTIVE" in text
    assert "weekly_production_fallback.yml" in text
    assert "python weekly_production_prediction.py" not in text
    assert "git push" not in text


def test_single_final_alert_and_automatic_after_cutoff_noops():
    watchdog=(ROOT/"friday_production_publication_watchdog.yml").read_text()
    assert "github.event.schedule == '1 8 * * 5'" in watchdog
    assert "ARGS+=(--skip-after-cutoff)" in watchdog
    for name in ("weekly_production_publisher.yml","weekly_production_fallback.yml"):
        text=(ROOT/name).read_text()
        assert 'if [ "$GITHUB_EVENT_NAME" != "workflow_dispatch" ]; then' in text
        assert "ARGS+=(--skip-after-cutoff)" in text


def test_final_scheduled_probe_uses_read_only_delayed_audit():
    w=(ROOT/"friday_production_publication_watchdog.yml").read_text()
    assert "ARGS+=(--final-audit)" in w
    assert "ARGS+=(--skip-after-cutoff)" in w
    assert 'if [ "$GITHUB_EVENT_NAME" = "schedule" ] && [ "$FINAL_ALERT" = "true" ]; then' in w
