from pathlib import Path

import weekly_production_prediction as weekly


def test_weekly_prediction_cron_is_owned_by_dedicated_publisher():
    publisher = Path(".github/workflows/weekly_production_publisher.yml").read_text(encoding="utf-8")
    continuous = Path(".github/workflows/continuous_loto7_v4.yml").read_text(encoding="utf-8")

    assert '- cron: "7 2 * * 5"' in publisher
    assert '- cron: "13 3 * * 5"' in publisher
    assert '- cron: "17 4 * * 5"' in publisher
    assert "production_publication_status.py --github-output" in publisher
    assert "weekly_production_prediction.py" in publisher
    assert "--production-snapshot" in publisher
    assert '- cron: "0 4 * * 5"' not in continuous
    assert "weekly_production_prediction.py" not in continuous
    assert "research_v4_no_production.py" in continuous


def test_event_driven_recovery_wakes_publisher_after_delayed_scheduler():
    publisher = Path(".github/workflows/weekly_production_publisher.yml").read_text(encoding="utf-8")

    assert "workflow_run:" in publisher
    assert '"Champion Calibration Future OOS"' in publisher
    assert '"Signal Expert Attribution Future OOS"' in publisher
    assert '"Pair Context v2 Numeric Diagnostics"' in publisher
    assert "    branches: [main]" in publisher
    assert "Gate Production publication window" in publisher
    assert "production_publication_status.py --github-output" in publisher
    assert "steps.publication_gate.outputs.publish == 'true'" in publisher
    assert "Remote canonical publication verification" in publisher


def test_fallback_noops_after_success_and_fails_closed_after_cutoff():
    fallback = Path(".github/workflows/weekly_production_fallback.yml").read_text(encoding="utf-8")
    assert "Gate Production publication window" in fallback
    assert "production_publication_status.py --github-output" in fallback
    assert "production_publication_deadline.py --before-push" in fallback
    assert "Remote canonical publication verification" in fallback
    assert "steps.publication_gate.outputs.publish == 'true'" in fallback


def test_primary_and_fallback_share_production_concurrency_group():
    publisher = Path(".github/workflows/weekly_production_publisher.yml").read_text(encoding="utf-8")
    fallback = Path(".github/workflows/weekly_production_fallback.yml").read_text(encoding="utf-8")

    assert "group: loto7-production-publisher" in publisher
    assert "group: loto7-production-publisher" in fallback
    assert '- cron: "23 5 * * 5"' in fallback
    assert "--production-snapshot" in fallback


def test_render_latest_prediction_has_expected_fields():
    state = {
        "target_round": "第693回",
        "latest_round": "第692回",
        "latest_draw_date": "2026-08-28",
        "model_version": "baseline-test",
    }
    text = weekly.render_latest_prediction(
        state,
        [
            "01 02 03 04 05 06 07",
            "08 09 10 11 12 13 14",
            "15 16 17 18 19 20 21",
            "22 23 24 25 26 27 28",
            "29 30 31 32 33 34 35",
        ],
        "2026-09-04T15:00:00+09:00",
    )
    assert "対象回: 第693回" in text
    assert "予測基準: 第692回 / 2026-08-28" in text
    assert "予測作成(JST): 2026-09-04T15:00:00+09:00" in text
    assert "モデル: baseline-test" in text
    assert "5. 29 30 31 32 33 34 35" in text


def test_current_production_outputs_are_current_with_five_tickets(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "agent_state.json").write_text(
        '{"model_version":"baseline-test","data_sha256":"sha-a","latest_round":"第692回","target_round":"第693回"}',
        encoding="utf-8",
    )
    (out / "candidate_tickets.csv").write_text(
        "ticket,numbers\n"
        "1,01 02 03 04 05 06 07\n"
        "2,08 09 10 11 12 13 14\n"
        "3,15 16 17 18 19 20 21\n"
        "4,22 23 24 25 26 27 28\n"
        "5,29 30 31 32 33 34 35\n",
        encoding="utf-8",
    )
    assert weekly.current_production_outputs_are_current(out, "sha-a", "baseline-test") is True
    assert weekly.current_production_is_frozen_and_current(out, "sha-a", "baseline-test") is True
    assert weekly.current_production_outputs_are_current(
        out, "sha-a", "baseline-test", expected_latest_round=692, expected_target_round=693
    ) is True
    assert weekly.current_production_outputs_are_current(
        out, "sha-a", "baseline-test", expected_latest_round=691, expected_target_round=693
    ) is False
    assert weekly.current_production_outputs_are_current(out, "sha-b", "baseline-test") is False


def test_current_production_outputs_reject_incomplete_ticket_set(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "agent_state.json").write_text(
        '{"model_version":"baseline-test","data_sha256":"sha-a"}',
        encoding="utf-8",
    )
    (out / "candidate_tickets.csv").write_text(
        "ticket,numbers\n1,01 02 03 04 05 06 07\n",
        encoding="utf-8",
    )
    assert weekly.current_production_outputs_are_current(out, "sha-a", "baseline-test") is False


def test_every_publisher_validates_disjoint35_before_commit():
    for file in ("weekly_production_publisher.yml", "weekly_production_fallback.yml",
                 "publish_production_now.yml"):
        text = Path(".github/workflows", file).read_text(encoding="utf-8")
        assert "production_ticket_geometry35.py --verify-canonical" in text
        assert text.index("production_ticket_geometry35.py --verify-canonical") < text.index("git add")


def test_publish_now_is_manual_republish_only():
    text = Path(".github/workflows/publish_production_now.yml").read_text(encoding="utf-8")
    assert "workflow_dispatch:" in text
    assert "\n  push:" not in text
    assert "--republish-only" in text


def test_production_publishers_have_no_retired_external_db_sync():
    for filename in ("weekly_production_publisher.yml", "weekly_production_fallback.yml",
                     "publish_production_now.yml"):
        workflow = Path(".github/workflows", filename).read_text(encoding="utf-8")
        assert "prediction_db_sync.py" not in workflow
        assert "SAKURA_PREDICTION_" not in workflow
        assert "production_ticket_geometry35.py --verify-canonical" in workflow


def test_documented_production_deadline_matches_fail_closed_policy():
    readme = Path("README.md").read_text(encoding="utf-8")
    policy = Path("PRODUCTION_DISJOINT35_POLICY.md").read_text(encoding="utf-8")
    status_renderer = Path("audit_ledger.py").read_text(encoding="utf-8")
    for text in (readme, policy):
        assert "19:59" not in text
        assert "13:00以上17:00未満 JST" in text
        assert "16:59" in text
        assert "17:01" in text
    assert "金曜13:00以上17:00未満 JST" in status_renderer
    assert "安全なpush開始は16:59未満" in status_renderer
    assert "Productionの凍結は金曜13:00〜15:00 JST" not in status_renderer
