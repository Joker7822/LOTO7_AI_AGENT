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


def test_event_only_time_gate_preserves_scheduled_and_manual_checks():
    import os
    import subprocess
    from tempfile import TemporaryDirectory
    for name in ("friday_production_publication_watchdog.yml","weekly_production_publisher.yml"):
        text=(ROOT/name).read_text()
        section=text.split("id: event_window\n",1)[1].split("\n      - name:",1)[0]
        shell=section.split("run: |\n",1)[1]
        import textwrap
        shell=textwrap.dedent(shell)
        assert "if: steps.event_window.outputs.active == 'true'" in text
        with TemporaryDirectory() as d:
            d=Path(d)
            fake=d/"date"
            fake.write_text('#!/bin/sh\nprintf "%s\\n" "$TEST_CLOCK"\n')
            fake.chmod(0o755)
            for event,clock,expected in (
                ("workflow_run","1 1300","false"),
                ("workflow_run","5 1259","false"),
                ("workflow_run","5 1300","true"),
                ("workflow_run","5 1659","true"),
                ("workflow_run","5 1700","false"),
                ("schedule","6 0100","true"),
                ("workflow_dispatch","1 0100","true"),
                ("push","1 0100","true"),
            ):
                output=d/"out"
                output.write_text("")
                summary=d/"summary"
                env={**os.environ,"PATH":str(d)+":"+os.environ["PATH"],"TEST_CLOCK":clock,
                     "GITHUB_EVENT_NAME":event,"GITHUB_OUTPUT":str(output),"GITHUB_STEP_SUMMARY":str(summary)}
                subprocess.run(["bash","-c",shell],env=env,check=True)
                assert output.read_text().strip()=="active="+expected


def test_final_audit_concurrency_is_isolated_from_routine_events():
    w=(ROOT/"friday_production_publication_watchdog.yml").read_text()
    assert "github.event.schedule == '1 8 * * 5' && 'final-audit' || 'routine'" in w
    assert "cancel-in-progress: false" in w


def test_watchdog_recovery_not_suppressed_by_republish_only(tmp_path):
    import os
    import subprocess
    import textwrap

    watchdog = (ROOT / "friday_production_publication_watchdog.yml").read_text()
    section = watchdog.split("- name: Dispatch recovery when needed", 1)[1]
    shell = textwrap.dedent(section.split("run: |\n", 1)[1])
    # Simulate active workflow queries and the final canonical verifier; no
    # real GitHub calls, clock, repository writes or credentials are needed.
    gh = tmp_path / "gh"
    gh.write_text("""#!/bin/sh
printf '%s\\n' "$*" >> "$CALLS"
case "$*" in
  *publish_production_now.yml*) echo 1 ;;
  *weekly_production_publisher.yml/runs*) echo "$PRIMARY_ACTIVE" ;;
  *weekly_production_fallback.yml/runs*) echo "$FALLBACK_ACTIVE" ;;
  "workflow run weekly_production_publisher.yml "*) exit 0 ;;
  *) exit 2 ;;
esac
""")
    git = tmp_path / "git"
    git.write_text("#!/bin/sh\nexit 0\n")
    for cmd in (gh, git):
        cmd.chmod(0o755)
    # Use the real Python JSON parser in the last pipeline segment.
    shell = shell.replace('python3 production_publication_status.py --skip-after-cutoff --summary-label "Final recovery check"',
                          'printf \'%s\\n\' "$CANONICAL_STATUS"')
    for primary, fallback, status, expected_dispatch in (
        (0, 0, "NEEDS_PUBLICATION", True),
        (1, 0, "NEEDS_PUBLICATION", False),
        (0, 1, "NEEDS_PUBLICATION", False),
        (0, 0, "PUBLISHED", False),
        (0, 0, "SKIPPED_OUTSIDE_WINDOW", False),
    ):
        calls = tmp_path / "calls"
        summary = tmp_path / "summary"
        calls.write_text("")
        summary.write_text("")
        env = {**os.environ, "PATH": str(tmp_path) + ":" + os.environ["PATH"],
               "CALLS": str(calls), "GITHUB_STEP_SUMMARY": str(summary),
               "GITHUB_EVENT_NAME": "workflow_run", "GITHUB_REPOSITORY": "test/example", "PRIMARY_ACTIVE": str(primary),
               "FALLBACK_ACTIVE": str(fallback),
               "CANONICAL_STATUS": '{"status":"' + status + '"}'}
        subprocess.run(["bash", "-c", shell], env=env, check=True)
        log = calls.read_text()
        assert "publish_production_now.yml" not in log
        assert ("workflow run weekly_production_publisher.yml" in log) == expected_dispatch
        assert ("DISPATCHED (not yet published)" in summary.read_text()) == expected_dispatch


def test_probe_is_an_inert_main_only_trigger():
    text = (ROOT / "friday_production_publication_watchdog.yml").read_text()
    push = text.split("  push:", 1)[1].split("  workflow_dispatch:", 1)[0]
    assert 'branches: [main]' in push and '"ops/publication_probe.txt"' in push
    assert "publication_probe" not in text.split("jobs:", 1)[1]
    assert "github.ref == 'refs/heads/main'" in text
    assert "contents: read" in text and "contents: write" not in text


def test_push_probe_rechecks_latest_main_and_fails_closed(tmp_path):
    import os
    import subprocess
    import textwrap

    text = (ROOT / "friday_production_publication_watchdog.yml").read_text()
    shell = textwrap.dedent(text.split("- name: Dispatch recovery when needed", 1)[1].split("run: |\n", 1)[1])
    scripts = {
        "git": 'echo "git $*" >> "$LOG"',
        "gh": 'echo "gh $*" >> "$LOG"\nif [ "$1" = api ]; then echo "$ACTIVE"; fi',
        "python3": """
if [ "$1" = -c ]; then exec "$REAL_PYTHON" "$@"; fi
echo "$1" >> "$LOG"
if [ "$1" = "$BLOCK" ]; then exit 1; fi
if [ "$1" = production_publication_status.py ]; then printf '{"status":"%s"}' "$STATUS"; fi
""",
    }
    for name, body in scripts.items():
        cmd = tmp_path / name
        cmd.write_text("#!/bin/sh\n" + body + "\n")
        cmd.chmod(0o755)
    log = tmp_path / "calls"
    for active, status, blocked in [
        ("1", "NEEDS_PUBLICATION", ""), ("0", "VERIFIED_PUBLISHED", ""),
        ("0", "SKIPPED_NO_DRAW", ""), ("0", "SKIPPED_OUTSIDE_WINDOW", ""),
        ("0", "BLOCKED_INCONSISTENT", ""), ("0", "MISSED_DEADLINE", ""),
        ("0", "NEEDS_PUBLICATION", "result_recovery_status.py"),
        ("0", "NEEDS_PUBLICATION", "prediction_ledger_integrity.py"),
        ("0", "NEEDS_PUBLICATION", "production_publication_deadline.py"),
        ("0", "NEEDS_PUBLICATION", ""),
    ]:
        log.write_text("")
        env = dict(os.environ, GITHUB_EVENT_NAME="push", GITHUB_REPOSITORY="test/example",
                   GITHUB_STEP_SUMMARY=str(tmp_path / "summary"), LOG=str(log),
                   REAL_PYTHON=__import__("sys").executable, ACTIVE=active, STATUS=status,
                   BLOCK=blocked, PATH=str(tmp_path) + ":" + os.environ["PATH"])
        run = subprocess.run(["bash", "-c", shell], env=env, cwd=tmp_path)
        assert (run.returncode != 0) == bool(blocked)
        calls = log.read_text()
        dispatch = active == "0" and status == "NEEDS_PUBLICATION" and not blocked
        assert calls.count("gh workflow run weekly_production_publisher.yml") == int(dispatch)
        if dispatch:
            assert calls.index("git reset --hard FETCH_HEAD") < calls.index("production_publication_status.py")
            assert calls.index("production_publication_status.py") < calls.index("result_recovery_status.py")
            assert calls.index("prediction_ledger_integrity.py") < calls.index("production_publication_deadline.py")
            assert calls.index("production_publication_deadline.py") < calls.index("gh workflow run")
