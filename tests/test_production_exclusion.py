"""Plan A production cohort. All synthetic issues stay in pytest's tmp_path."""
import json
from itertools import combinations

import pytest

import audit_ledger as ledger
import production_exclusion as monitor
from test_production_bonus_pair import issued


def validate_source(path, out):
    rows = ledger.read_csv(path)
    last = rows[-1]
    source = dict(status="ok", verification="verified_two_result_sources",
                  latest=dict(round=len(rows), date=last["抽せん日"],
                              main=list(ledger.nums(last["本数字"])), bonus=list(ledger.nums(last["ボーナス数字"]))),
                  verification_provenance=dict(draw_csv_sha256=monitor.sha_bytes(path.read_bytes())))
    (out/"source_validation.json").write_text(json.dumps(source))


@pytest.fixture
def issue(tmp_path, monkeypatch):
    args, state, group = issued(tmp_path, monkeypatch)
    out, path = args["out_dir"], args["csv_path"]
    ledger.write_csv(out/"prediction_corrections.csv", [], ledger.CORRECTION_FIELDS)
    ledger.write_csv(out/"actual_results.csv", [], ledger.ACTUAL_FIELDS)
    validate_source(path, out)
    monkeypatch.setattr(ledger, "now_jst", lambda: "2026-12-25T20:30:00+09:00")
    pair = state["production_pair_fixed"]["excluded"]
    tickets = [list(ledger.nums(r["predicted_numbers"])) for r in group]

    def settle(missed, *, win=False):
        if win:
            main = tickets[0][:4] + [t[0] for t in tickets[1:4-missed]] + pair[:missed]
        else:
            main = [t[0] for t in tickets] + tickets[0][1:3-missed] + pair[:missed]
        bonus = (pair[missed:] + tickets[4][-2:])[:2]
        rows = ledger.read_csv(path)[:708]
        row = dict(rows[-1], 回別="第709回", 抽せん日="2026-12-25",
                   本数字=ledger.fmt(main), ボーナス数字=ledger.fmt(bonus))
        ledger.write_csv(path, rows+[row], list(row))
        validate_source(path, out)
        assert ledger.append_actual_snapshots([row], out/"predictions.csv", out/"actual_results.csv",
            out/"source_validation.json", out/"prediction_corrections.csv") == 1
    return out, path, settle


def test_uniform_pair_reference_is_exact():
    lost = [len({a, b} & set(range(1, 8))) for a, b in combinations(range(1, 38), 2)]
    assert [lost.count(i) for i in range(3)] == [435, 210, 21]
    assert monitor.RANDOM == tuple(lost.count(i)/len(lost) for i in range(3))


def test_pending_never_scored_and_latest_correction_replaces_observation(issue):
    out, path, settle = issue
    before = monitor.project(out, path)
    assert before["waiting"] == [709] and before["held"] == []
    assert before["counts"] == [0, 0, 0] and before["last"] is None
    assert "0/0" not in "".join(monitor.report_lines(before))
    for missed in range(3):
        for won in (False, True):
            settle(missed, win=won)
            inputs = {p:p.read_bytes() for p in out.rglob("*") if p.is_file()}
            data = monitor.project(out, path)
            assert data["last"] == dict(round=709, missed=missed, won=won)
            assert data["counts"] == [int(i == missed) for i in range(3)]
            assert data["initial_missed"] == missed
            assert data["wins"] == int(won) and data["retained_wins"] == int(won and not missed)
            assert data["waiting"] == data["held"] == [] and data["automatic_promotion"] is False
            text = "\n".join(monitor.report_lines(data))
            assert "65.32%" in text and "18.92%" in text and "第710回以降はまだ照合なし" in text
            assert set(data) == {"version", "first", "through", "initial_missed", "counts", "wins",
                                 "retained_wins", "last", "waiting", "held", "automatic_promotion"}
            assert {p:p.read_bytes() for p in out.rglob("*") if p.is_file()} == inputs
    latest = ledger.read_csv(out/"actual_results.csv")[-1]
    ledger.append_csv(out/"actual_results.csv", [dict(latest, source_status="historical")], ledger.ACTUAL_FIELDS)
    assert monitor.project(out, path)["waiting"] == [709]
    assert monitor.project(out, path)["counts"] == [0, 0, 0]


def test_archive_prefix_corrections_and_result_checks(issue):
    out, path, settle = issue
    settle(0)
    for filename, change in (
        ("bonus_pair_oos/freeze_0709.json", lambda b:b.replace(b'"target": 709', b'"target": 710')),
        ("predictions.csv", lambda b:b.replace(b"pair-ridge-bonus-v2", b"pair-ridge-fixed-v1")),
        ("actual_results.csv", lambda b:b.replace(b"20:30:00", b"13:30:00")),
        ("prediction_corrections.csv", lambda b:b + (
            ledger.read_csv(out/"predictions.csv")[0]["prediction_id"]+",,invalidate,,,\n").encode()),
    ):
        p = out/filename
        old = p.read_bytes()
        p.write_bytes(change(old))
        invalid = monitor.project(out, path)
        assert invalid["held"] == [709] and invalid["last"] is None, filename
        p.write_bytes(old)
    corrections = out/"prediction_corrections.csv"
    corrections.write_bytes(b"first-invalidated-id,,invalidate,,,\n")
    assert monitor.project(out, path) is None
    ledger.write_csv(corrections, [], ledger.CORRECTION_FIELDS)
    rows = ledger.read_csv(path)
    rows[0]["5等当選金額"] = "3300円"
    ledger.write_csv(path, rows, list(rows[0]))
    assert monitor.project(out, path) is None
    validate_source(path, out)
    assert monitor.project(out, path)["held"] == [709]
    (out/"prediction_corrections.csv").unlink()
    assert monitor.project(out, path) is None
    assert "集計保留" in monitor.report_lines(None)[-1]


def test_after_paired_study_only_approved_model_and_timely_issue_allowed(issue):
    out, path, _ = issue
    rows = ledger.read_csv(out/"predictions.csv")
    def restamp(clock):
        for r in rows:
            r.update(target_round="第735回", base_round="第734回", target_draw_date_estimate="2027-07-02",
                     prediction_created_at_jst=f"2027-07-02T{clock}:00+09:00")
            key = f"735|{r['ticket']}|{r['predicted_numbers']}|{r['prediction_created_at_jst']}"
            r["prediction_id"] = ledger.sha_text(key)[:20]
    prefix = rows[0]["data_sha256"]
    restamp("14:00")
    assert monitor._issued(out, rows, 735, prefix) == rows
    restamp("17:00")
    with pytest.raises(ValueError, match="issuance"):
        monitor._issued(out, rows, 735, prefix)
    restamp("14:00")
    rows[0]["prediction_id"] = "bad"
    with pytest.raises(ValueError, match="mismatched"):
        monitor._issued(out, rows, 735, prefix)
    assert not monitor.plan._path(out, 735).exists()
