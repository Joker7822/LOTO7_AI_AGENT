import pytest

from audit_ledger import grade_ticket, write_csv, PRED_FIELDS
from prediction_report import grade_summary, render_results


def test_thresholds_count_draws_once_and_tickets_separately():
    lines = grade_summary([
        ["6等", "6等", "5等", "はずれ", "はずれ"],
        ["1等", "2等", "3等", "4等", "はずれ"],
        ["はずれ"] * 5,
    ], 0)
    assert "6等以上 2/3（66.67%）" in lines
    assert "5等以上 2/3（66.67%）" in lines
    assert "4等以上 1/3（33.33%）" in lines
    assert "全当選口の割合 7/15（46.67%）" in lines
    assert "6等 抽選回 1/3（33.33%） / 口数 2/15（13.33%）" in lines


@pytest.mark.parametrize("bonus,expected", [((8, 9), "はずれ"), ((10, 9), "6等"), ((10, 11), "6等")])
def test_three_main_requires_bonus(bonus, expected):
    assert grade_ticket((1, 2, 3, 10, 11, 12, 13), tuple(range(1, 8)), bonus)[2] == expected


@pytest.mark.parametrize("issue", ["pending", "partial", "duplicate", "mixed", "stale", "unknown", "valid"])
def test_report_eligibility(tmp_path, issue):
    preds = tmp_path / "predictions.csv"
    rows = [dict(target_round="第710回", ticket=str(i), prediction_id=f"p{i}",
                 result_id="a", grade="5等", prize_amount="1000円") for i in range(1, 6)]
    write_csv(preds, [{k: r.get(k, "") for k in PRED_FIELDS} for r in rows], PRED_FIELDS)
    if issue == "pending":
        rows.clear()
    elif issue == "partial":
        rows.pop()
    elif issue == "duplicate":
        rows.append(rows[0])
    elif issue == "mixed":
        rows[0]["result_id"] = "b"
    elif issue == "stale":
        rows[0]["prediction_id"] = "old"
    elif issue == "unknown":
        rows[0]["grade"] = ""
    report = render_results(preds, tmp_path / "actuals.csv", rows)
    if issue == "valid":
        assert "6等以上 1/1（100.00%）" in report
        assert "全当選口の割合 5/5（100.00%）" in report
    else:
        assert "6等以上 対象なし" in report
        assert "判定待ち・不完全 1回" in report
