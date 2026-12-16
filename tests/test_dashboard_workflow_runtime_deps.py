"""Prevent dashboard scheduled/workflow_run jobs from missing runtime packages."""
from pathlib import Path


WORKFLOW = Path(__file__).resolve().parents[1] / ".github/workflows/dashboard_ops_snapshot.yml"


def test_dashboard_dependencies_installed_on_every_event_before_execution():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "schedule:" in text
    assert "workflow_run:" in text
    start = text.index("      - name: Install dashboard runtime dependencies for all triggers")
    stop = text.index("      - name: Validate telemetry builder and UI", start)
    install_step = text[start:stop]
    # Only the proven fresh backup heartbeat may bypass dependency setup.
    assert [line.strip() for line in install_step.splitlines() if line.lstrip().startswith("if:")] == [
        "if: steps.freshness.outputs.refresh_required != 'false'"
    ]
    gate = text.split("      - name: Check backup heartbeat freshness", 1)[1].split("      - name: Setup Python", 1)[0]
    assert "github.event_name == 'workflow_run' && github.event.workflow_run.name == 'Recursive Code and Meta Evolution'" in gate
    assert "id: freshness" in gate
    assert "python -m pip install -r requirements.txt" in install_step
    assert "import numpy, pandas" in install_step
    assert stop < text.index("      - name: Update only public snapshot on main")
    # Runtime installation must still execute for all actual refreshes.
    validation = text[stop:text.index("      - name: Dry run (PR only)", stop)]
    assert "if: github.event_name" in validation
    assert "tests/test_dashboard_workflow_runtime_deps.py" in validation


def test_privileged_workflow_run_requires_successful_first_party_main():
    text = WORKFLOW.read_text(encoding="utf-8")
    # Restrict the trigger itself, then fail closed again at the job boundary.
    trigger = text.split("  workflow_run:\n", 1)[1].split("  workflow_dispatch:", 1)[0]
    assert 'LOTO7 Independent Result Corroboration' in trigger
    assert 'Weekly Production Publisher' in trigger
    assert "types: [completed]" in trigger
    assert "branches: [main]" in trigger

    job = text.split("  build-public-status:\n", 1)[1].split("    runs-on:", 1)[0]
    assert "if: >-" in job
    assert "github.event_name != 'workflow_run' ||" in job
    assert "github.event.workflow_run.conclusion == 'success'" in job
    assert "github.event.workflow_run.head_branch == 'main'" in job
    assert "github.event.workflow_run.head_repository.full_name == github.repository" in job
    assert "&&" in job

    # Scheduled refresh, main pushes, manual dispatch and PR dry-runs remain.
    assert '    - cron: "13,43 * * * *"' in text
    assert "  pull_request:" in text
    assert "  push:" in text
    assert "  schedule:" in text
    assert "  workflow_dispatch:" in text
    assert "      - name: Dry run (PR only)" in text
    publish = text.split("      - name: Update only public snapshot on main", 1)[1]
    assert "if: github.event_name != 'pull_request'" in publish


def test_workflow_run_trust_gate_cannot_be_accidentally_removed():
    # These checks deliberately enforce independent event provenance checks.
    text = WORKFLOW.read_text(encoding="utf-8")
    gate = text.split("    if: >-\n", 1)[1].split("    runs-on:", 1)[0]
    checks = (
        "github.event.workflow_run.conclusion",
        "github.event.workflow_run.head_branch",
        "github.event.workflow_run.head_repository.full_name",
    )
    assert all(check in gate for check in checks)
    assert "github.event_name != 'workflow_run'" in gate
    assert "github.repository" in gate


def test_read_only_validation_isolated_from_write_enabled_publication():
    text = WORKFLOW.read_text(encoding="utf-8")
    top, jobs = text.split("\njobs:\n", 1)
    assert "permissions:\n  contents: read\n  actions: read" in top
    read, write = jobs.split("  build-public-status:\n", 1)
    assert read.startswith("  validate-public-status:\n")
    assert "    permissions:\n      contents: read\n      actions: read" in read
    assert "persist-credentials: false" in read
    assert "persist-credentials: true" not in read
    assert "git push" not in read
    assert "      - name: Dry run (PR only)" in read
    assert "    needs: validate-public-status" in write
    assert "github.event_name != 'pull_request' &&" in write
    # A manual dispatch can select another branch: never issue a write token there.
    assert "github.ref == 'refs/heads/main'" in write
    assert "needs.validate-public-status.result == 'success'" in write
    assert "    permissions:\n      contents: write\n      actions: read" in write
    assert "persist-credentials: true" in write
    assert "      - name: Dry run (PR only)" not in write
    assert "      - name: Update only public snapshot on main" in write
    assert "git push origin HEAD:main" in write


def test_no_untrusted_workflow_run_can_start_validation_or_publication():
    text = WORKFLOW.read_text(encoding="utf-8")
    _, jobs = text.split("\njobs:\n", 1)
    read, write = jobs.split("  build-public-status:\n", 1)
    for section in (read, write):
        gate = section.split("    if: >-\n", 1)[1].split("    permissions:", 1)[0]
        assert "github.event_name != 'workflow_run' ||" in gate
        assert "github.event.workflow_run.conclusion == 'success'" in gate
        assert "github.event.workflow_run.head_branch == 'main'" in gate
        assert "github.event.workflow_run.head_repository.full_name == github.repository" in gate


def test_backup_heartbeat_rechecks_latest_main_without_fresh_snapshot_writes():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert 'Recursive Code and Meta Evolution' in text
    assert "github.event.workflow_run.event != 'pull_request'" in text
    assert "needs.validate-public-status.outputs.refresh_required != 'false'" in text
    assert "--github-output" in text
    publisher = text.split("      - name: Update only public snapshot on main", 1)[1]
    assert publisher.index("git reset --hard origin/main") < publisher.index("--is-fresh")
    assert publisher.index("--is-fresh") < publisher.index("python dashboard_status_snapshot.py")


def test_event_only_snapshot_dedup_preserves_critical_refresh_and_remote_verification():
    text = WORKFLOW.read_text(encoding="utf-8")
    writer = text.split("  build-public-status:", 1)[1]
    assert "EVENT_REFRESH: ${{ github.event_name == 'workflow_run' }}" in writer
    assert 'if [ "$EVENT_REFRESH" = true ] && python dashboard_snapshot_freshness.py' in writer
    assert writer.index('python dashboard_status_snapshot.py') < writer.index('--equivalent-to') < writer.index('cp "$CANDIDATE"')
    assert "git merge-base --is-ancestor HEAD origin/main" in writer
    assert "fetch-depth: 1" in writer
    assert "R25 Independent Prospective OOS" in text
