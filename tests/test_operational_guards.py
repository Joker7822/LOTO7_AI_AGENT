import csv
import hashlib
import json
from datetime import datetime, timedelta
from pathlib import Path
import shutil
import sys

import numpy as np
import pytest
import fetch_validate as fetch
import operations_audit as ops
import production_publication_status as pub
import result_recovery_status as recovery
from prediction_ledger_integrity import audit
from production_subset32 import production_rank

NOW = datetime(2027, 1, 1, 13, tzinfo=fetch.JST)


def test_prior_schedule_survives_advanced_listing_and_holiday(tmp_path, monkeypatch):
    path = tmp_path / "loto7.csv"
    path.write_text("回別,抽せん日,本数字,ボーナス数字\n第709回,2026-12-25,01 02 03 04 05 06 07,08 09\n")
    out = tmp_path / "loto7_agent_output"
    out.mkdir()
    report = out / "source_validation.json"
    primary = fetch.validate_row(fetch.read_rows(path)[0])
    schedule = {"round": 710, "date": "2027-01-08"}
    advanced = {"round": 711, "date": "2027-01-15"}
    previous = dict(status="ok", verification=pub.TRUST, latest=primary,
                    verification_provenance={"draw_csv_sha256": hashlib.sha256(path.read_bytes()).hexdigest()},
                    sources={"official_schedule": schedule})
    report.write_text(json.dumps(previous))
    assert fetch.prior_draw_schedule(previous, fetch.read_rows(path)[0], "wrong") is None
    monkeypatch.setattr(sys, "argv", ["fetch_validate.py", "--csv", str(path), "--report", str(report),
                                      "--max-attempts", "1", "--require-two-result-sources"])
    monkeypatch.setattr(fetch, "now_jst", lambda: NOW)
    monkeypatch.setattr(fetch.scrapingloto7, "update_loto7_csv", lambda *a, **k: None)
    monkeypatch.setattr(fetch, "source_snapshot", lambda n: dict(rakuten_bank=primary, official_schedule=advanced))
    assert fetch.main() == 0
    sources = json.loads(report.read_text())["sources"]
    assert sources["advanced_listing"] == advanced and sources["official_schedule"] == schedule
    (out / "weekly_production_prediction_state.json").write_text('{"published":false}')
    for name in ("predictions.csv", "prediction_corrections.csv"):
        (out / name).write_text("prediction_id,target_round\n")
    assert pub.final_audit(tmp_path, NOW.replace(hour=18))["status"] == "SKIPPED_NO_DRAW"
    assert pub.inspect(tmp_path, NOW.replace(day=8))["target_round"] == 710
    assert pub.final_audit(tmp_path, NOW.replace(day=8, hour=18))["status"] == "MISSED_DEADLINE"


@pytest.mark.parametrize("bad", ["[]", "null", "{", '{"sources":["bad"]}'])
def test_invalid_report_still_fetches_and_verifies(tmp_path, monkeypatch, bad):
    path = tmp_path / "loto7.csv"
    shutil.copyfile("loto7.csv", path)
    report = tmp_path / "source_validation.json"
    report.write_text(bad)
    primary = fetch.validate_row(fetch.latest_row(fetch.read_rows(path)))
    calls = []
    monkeypatch.setattr(sys, "argv", ["fetch_validate.py", "--csv", str(path), "--report", str(report),
                                      "--max-attempts", "1", "--production-snapshot", "--require-two-result-sources"])
    monkeypatch.setattr(fetch.scrapingloto7, "update_loto7_csv", lambda *a, **k: calls.append(True))
    monkeypatch.setattr(fetch, "source_snapshot", lambda n: {"rakuten_bank": primary, "official_schedule": {}})
    assert fetch.main() == 0 and calls == [True]
    assert report.with_suffix(".invalid").read_text() == bad
    assert json.loads(report.read_text())["verification"] == pub.TRUST


def test_issue_disappearing_from_both_ledgers_blocks_automatic_recovery(tmp_path):
    out = tmp_path / "loto7_agent_output"
    out.mkdir()
    shutil.copyfile("loto7.csv", tmp_path / "loto7.csv")
    for name in ("weekly_production_prediction_state.json", "source_validation.json", "actual_results.csv",
                 "prediction_corrections.csv", "recovered_prediction_reconciliation.csv"):
        p = Path("loto7_agent_output") / name
        if p.exists():
            shutil.copyfile(p, out / name)
    target = json.loads((out / "weekly_production_prediction_state.json").read_text())["target_round"]
    for name in ("predictions.csv", "reconciliation.csv"):
        with (Path("loto7_agent_output") / name).open(encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            with (out / name).open("w", newline="") as dest:
                writer = csv.DictWriter(dest, reader.fieldnames)
                writer.writeheader()
                writer.writerows(row for row in reader if row["target_round"] != target)
    assert recovery.inspect(tmp_path, NOW, check_ledger=True) == "BLOCKED_LEDGER"
    assert any("issue coverage" in e for e in audit(tmp_path)["errors"])


def test_health_does_not_confuse_manual_pr_failures_or_old_runs_with_success():
    run = dict(head_branch="main", conclusion="success", event="schedule", created_at=NOW.isoformat())
    assert ops.run_health([run], NOW, 3) == "OK"
    assert ops.run_health([run], NOW + timedelta(hours=4), 3) == "STALE"
    for change in (dict(event="pull_request"), dict(conclusion="failure"), dict(head_branch="dev")):
        assert ops.run_health([{**run, **change}], NOW, 3) == "NO_SUCCESS"


def test_effect_is_read_only_and_cannot_promote():
    result = ops.effect(Path("loto7_agent_output"))
    assert result["promotion_authorized"] is False and result["trusted"] > 0


def test_future_or_missing_observations_fail_before_ranking():
    for n in (708, 710, 711):
        with pytest.raises(ValueError, match="boundary"):
            production_rank(np.zeros((n, 37)), 710)


def test_both_publishers_retry_only_the_same_commit():
    for suffix in ("publisher", "fallback"):
        text = Path(f".github/workflows/weekly_production_{suffix}.yml").read_text()
        assert "group: loto7-production-publisher" in text and "cancel-in-progress: false" in text
        retry = text.split("for attempt in 1 2 3; do", 1)[1].split("            done", 1)[0]
        assert "weekly_production_prediction.py" not in retry and "--force" not in retry
        assert retry.index("--require-published") < retry.index("--before-push") < retry.index("git push")


def test_history_survives_complete_loss_of_an_older_issue(tmp_path):
    (tmp_path / "prediction_history.csv").write_text("target_round\n第708回\n")
    with pytest.raises(ValueError, match="第708回"):
        recovery.check_issue_coverage(tmp_path, [], set())


def test_research_log_compaction_preserves_prior_bytes_and_fields(tmp_path):
    import feedback_optimizer
    import research_feedback
    first = b'{"past": 1}\n'
    row = {"score": 1.5, "nested": [1, 2, 3], "name": "履歴"}
    for module in (feedback_optimizer, research_feedback):
        path = tmp_path / module.__name__
        path.write_bytes(first)
        module.append_jsonl(path, row)
        data = path.read_bytes()
        assert data.startswith(first)
        assert json.loads(data[len(first):]) == row
        assert len(data[len(first):]) < len((json.dumps(row, ensure_ascii=False) + "\n").encode())


def test_advanced_listing_without_saved_date_never_guesses_january_first(tmp_path):
    out = tmp_path / "loto7_agent_output"
    out.mkdir()
    (out / "source_validation.json").write_text(json.dumps({
        "latest": {"round": 709, "date": "2026-12-25"},
        "sources": {"official_schedule": {"round": 711, "date": "2027-01-15"}}}))
    (out / "weekly_production_prediction_state.json").write_text('{"published":false}')
    for name in ("predictions.csv", "prediction_corrections.csv"):
        (out / name).write_text("prediction_id,target_round\n")
    report = pub.final_audit(tmp_path, NOW.replace(hour=18))
    assert report["status"] == "BLOCKED_INCONSISTENT" and report["target_round"] is None


def test_schedule_uses_actual_start_and_excludes_non_cron():
    day = NOW.date()
    row = dict(event="schedule", conclusion="success", head_branch="main",
               created_at="2027-01-01T03:59:00Z", run_started_at="2027-01-01T04:00:00Z")
    assert ops.schedule_health([row], day) == "IN_WINDOW"
    for change in (dict(event="workflow_run"), dict(head_branch="dev"), dict(run_attempt=2),
                   dict(conclusion="failure"), dict(run_started_at="2027-01-01T08:00:00Z"),
                   dict(run_started_at="2027-01-08T04:00:00Z")):
        assert ops.schedule_health([{**row, **change}], day) == "NO_IN_WINDOW_SUCCESS"


def test_publication_monitor_respects_cutoff_and_never_reopens(tmp_path, monkeypatch):
    monkeypatch.setattr(ops, "inspect", lambda root, now: {"status": "NEEDS_PUBLICATION"})
    monkeypatch.setattr(ops, "final_audit", lambda root, now: {
        "status": "MISSED_DEADLINE", "audited_draw_date": "2027-01-01"})
    assert ops.publication_check(tmp_path, NOW.replace(hour=12))[0] == "BEFORE_WINDOW"
    assert ops.audit_publication(tmp_path, NOW, False) == []
    assert ops.audit_publication(tmp_path, NOW.replace(hour=17, minute=1), False) == ["MISSED_DEADLINE"]
    assert ops.audit_publication(tmp_path, NOW + timedelta(days=2), False) == ["MISSED_DEADLINE"]


def test_late_schedule_warning_does_not_erase_valid_issue(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(ops, "publication_check", lambda *a: ("VERIFIED_PUBLISHED", NOW.date()))
    monkeypatch.setattr(ops, "recent_runs", lambda name, *, scheduled: [] if scheduled else None)
    assert ops.audit_publication(tmp_path, NOW + timedelta(days=1), True) == []
    output = capsys.readouterr().out
    assert "VERIFIED_PUBLISHED" in output and output.count("::warning::") == 3
    monkeypatch.setattr(ops, "publication_check", lambda *a: ("SKIPPED_NO_DRAW", NOW.date()))
    assert ops.audit_publication(tmp_path, NOW + timedelta(days=1), True) == []
    assert "::warning::" not in capsys.readouterr().out
