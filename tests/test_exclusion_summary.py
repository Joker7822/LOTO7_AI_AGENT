import pytest

from audit_ledger import fmt
from prediction_report import exclusion_summary, exclusion_choices


def history():
    return [{"回別": f"第{i}回", "本数字": "1 2 3 4 5 6 7"} for i in range(1, 106)]


def issued():
    return {105: [{"predicted_numbers": fmt(range(i, i + 7)), "actual_main_numbers": "1 2 3 4 5 6 7"}
                  for i in range(3, 38, 7)]}


def test_exact_window_and_tie_order():
    past = [set(range(1, 8))] * 78 + [set(range(8, 15))] * 26
    choices = exclusion_choices(past)
    assert choices["直近26回の低頻度"] == {1, 2}
    assert choices["直近104回の低頻度"] == choices["未出期間が長い順"] == {15, 16}
    with pytest.raises(ValueError):
        exclusion_choices(past[:-1])


def test_target_and_future_are_excluded_from_selection():
    rows = history()
    rows[-1]["本数字"] = "8 9 10 11 12 13 14"
    rows.append({"回別": "第106回", "本数字": "1 2 3 4 5 6 7"})
    lines = exclusion_summary({}, rows[::-1])
    # The unseen 8 and 9 are both excluded at 105, then 15 and 16 at 106.
    assert sum("1/2（50.00%）" in line and "2個除外 1回" in line for line in lines) == 3


def test_same_draw_pairing_and_pool_validation():
    data = issued()
    lines = exclusion_summary(data, history())
    assert "第105回 除外 01 02・うち本数字 01 02" in lines
    assert sum("研究のみ成功 1回・正式のみ成功 0回" in line for line in lines) == 3
    assert any("65.32%" in line for line in lines)
    data[105][0]["predicted_numbers"] = "1 2 3 4 5 6 10"
    lines = exclusion_summary(data, history())
    assert any("対象外 1回" in line for line in lines)
    assert not any("研究のみ成功" in line for line in lines)


def test_invalid_or_missing_history_is_not_used():
    rows = history()
    assert "集計保留" in exclusion_summary({}, rows + rows[:1])[0]
    assert "履歴が不足" in exclusion_summary({}, rows[:50] + rows[51:])[-1]
    assert "集計保留" in exclusion_summary(issued(), rows[:-1])[0]
    rows[0]["本数字"] = "1 1 2 3 4 5 6"
    assert "集計保留" in exclusion_summary({}, rows)[0]
