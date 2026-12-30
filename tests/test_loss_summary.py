import pytest

from audit_ledger import PRED_FIELDS, write_csv
from prediction_report import loss_detail, loss_summary, render_results


def losing_rows():
    return [
        dict(target_round="第710回", prediction_id=str(i), ticket=str(i), result_id="result",
             actual_main_numbers="1 2 3 4 5 6 7", actual_bonus_numbers="8 9",
             predicted_numbers=ticket, main_hits=str(main), bonus_hits=str(bonus),
             grade="はずれ", prize_amount="0円")
        for i, (ticket, main, bonus) in enumerate([
            ("1 2 3 10 11 12 13", 3, 0),
            ("4 5 8 14 15 16 17", 2, 1),
            ("6 7 18 19 20 21 22", 2, 0),
            ("23 24 25 26 27 28 29", 0, 0),
            ("30 31 32 33 34 35 36", 0, 0),
        ], 1)
    ]


def test_report_preserves_ticket_order_and_excludes_incomplete_and_winning_draws(tmp_path):
    rows = losing_rows()
    preds = tmp_path / "predictions.csv"
    write_csv(preds, [{k: row.get(k, "") for k in PRED_FIELDS} for row in rows], PRED_FIELDS)

    def report(data):
        return render_results(preds, tmp_path / "actuals.csv", data)

    result = report(rows[::-1])
    assert "全7個を含む回 1回" in result
    assert "各口 3/2/2/0/0・最多 3個・本数字3個の口にボーナスなし" in result
    assert "分析 0回" in report(rows[:-1])
    rows[0].update(grade="6等", predicted_numbers="1 2 3 8 11 12 13", bonus_hits="1")
    assert "分析 0回" in report(rows)


def test_repeated_hits_count_once_and_missing_bonus_is_distinguished():
    rows = losing_rows()
    rows[1].update(predicted_numbers="1 2 10 14 15 16 17", bonus_hits="0")
    rows[2].update(predicted_numbers="2 3 18 19 20 21 22")
    covered, best, detail = loss_detail(rows)
    assert (covered, best) == (3, 3)
    assert "未採用 04 05 06 07" in detail
    assert "ボーナス未採用" in detail
    assert "3個以下 1回" in loss_summary([rows])[2]


@pytest.mark.parametrize("change", [
    dict(actual_main_numbers="1 2 3 4 5 6 9"), dict(actual_bonus_numbers="8 10"),
    dict(main_hits="1"), dict(predicted_numbers="1 2 3 10 11 12 12"),
    dict(predicted_numbers="1 2 3 10 11 12 38"), dict(predicted_numbers="1 2 3 8 11 12 13"),
])
def test_inconsistent_loss_is_not_classified(change):
    rows = losing_rows()
    rows[0].update(change)
    assert "分析 0回・照合不整合 1回" in loss_summary([rows])[0]
