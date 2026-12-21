"""The grade-based replay uses only completed outcomes and never promotes models."""
from pathlib import Path

import pytest

import audit_ledger as ledger
from production_roi_cash35_v2 import training_arrays_from_canonical_rows
from research import subset32_draw_replay as replay

TICKETS = [tuple(range(i, i+7)) for i in range(1, 36, 7)]


def outcome(main, bonus):
    return {"本数字": main, "ボーナス数字": bonus,
            "6等当選金額": "1,000円", "5等当選金額": "1,300円"}


def test_three_main_hits_require_bonus_and_multiple_wins_count_once():
    miss = replay.evaluate(TICKETS, outcome("1 2 3 8 9 10 36", "15 37"))
    assert miss["main_ge3"] == 1 and miss["any_prize"] == 0
    assert miss["excluded_main"] == miss["excluded_bonus"] == 1
    sixth = replay.evaluate(TICKETS, outcome("1 2 3 8 9 10 36", "4 11"))
    assert sixth["any_prize"] == 1 and sixth["winning_tickets"] == 2
    assert sixth["best_grade"] == "6等" and sixth["reference_yen"] == 2000
    assert sixth["ticket_grades"] == "6等|6等|はずれ|はずれ|はずれ"
    assert sixth["excluded_pair"] == "36 37"
    five = replay.evaluate(TICKETS, outcome("1 2 3 4 8 9 10", "11 37"))
    assert five["best_grade"] == "5等" and five["reference_yen"] == 2300
    assert five["main_ge4"] == 1 and five["main_ge5"] == 0


def test_unknown_jackpot_amount_and_missing_portfolio_are_not_losses():
    result = replay.evaluate(TICKETS, outcome("1 2 3 4 5 6 7", "8 9"))
    assert result["best_grade"] == "1等" and result["reference_yen"] is None
    assert result["any_prize"] == 1
    assert replay.evaluate(None, {})["any_prize"] is None


def test_no_target_access_or_future_contamination(monkeypatch):
    rows = ledger.read_csv(Path("loto7.csv"))[:127]
    original = replay.portfolios
    seen = []
    def capture(prefix, history):
        assert len(prefix) == len(history)
        assert prefix == rows[:len(history)]
        seen.append(len(prefix))
        return original(prefix, history)
    monkeypatch.setattr(replay, "portfolios", capture)
    before = replay.replay(rows)
    assert seen == [124, 125, 126]
    changed = [*rows[:-1], dict(rows[-1], 本数字="1 2 3 4 5 6 7", ボーナス数字="8 9")]
    after = replay.replay(changed)
    assert after[:-1] == before[:-1]
    assert [r["draw"] for r in before] == [125, 126, 127]
    with pytest.raises(ValueError, match="insufficient history"):
        replay.replay(rows[:124])


def test_recovered_round_and_denominators():
    rows = ledger.read_csv(Path("loto7.csv"))[:655]
    h, _, _ = training_arrays_from_canonical_rows(rows)
    name, reason, arms = replay.portfolios(rows, h)
    assert name == "gap+pair" and reason["matches"][0]["draw"] == "第655回"
    assert arms["original"] is None
    assert arms["protected"] == arms["uniform_v4"]
    assert set().union(*arms["protected"]) == set().union(*arms["same35"])
    draw = ledger.read_csv(Path("loto7.csv"))[655]
    rec = dict(signal=name, retry=1)
    for key, tickets in arms.items():
        rec.update({key+"_"+k: v for k, v in replay.evaluate(tickets, draw).items()})
    report = replay.summarize([rec])
    assert report["original"]["held"] == 1
    assert report["original"]["win_rate"] is None
    assert report["protected"]["winning_draws"] == 1
    assert report["protected"]["reference_yen"] == 1100
    assert report["protected_vs_original"]["matched"] == 0
    assert report["protected_vs_uniform_v4"]["both"] == 1


def test_grade_and_exclusion_totals_are_independent_of_draw_win_count():
    outcome_row = outcome("1 2 3 8 9 10 36", "4 11")
    record = {"signal": "uniform", "retry": 0}
    for method in replay.ARMS:
        record.update({method+"_"+k: v for k, v in replay.evaluate(TICKETS, outcome_row).items()})
    stats = replay.summarize([record])["protected"]
    assert stats["winning_draws"] == 1 and stats["winning_tickets"] == 2
    assert stats["tickets_by_grade"]["6等"] == 2
    assert stats["tickets_by_grade"]["はずれ"] == 3
    assert sum(stats["tickets_by_grade"].values()) == 5
    assert stats["exclusion_success_rate"] == 0
    assert stats["excluded_main_hits"] == 1
