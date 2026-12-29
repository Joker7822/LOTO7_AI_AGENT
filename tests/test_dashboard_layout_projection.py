from dashboard_prize_totals import layout_projection
from public_issued_prediction import grade


def test_layout_projection_keeps_only_counts(tmp_path):
    out = tmp_path / "output"
    out.mkdir()
    main = [1, 2, 8, 9, 15, 22, 29]
    draw = dict(main=main, bonus=[36, 37])
    group = [dict(ticket=str(i+1), predicted_numbers=" ".join(map(str, range(7*i+1, 7*i+8))))
             for i in range(5)]
    (tmp_path/"loto7.csv").write_text("回別,本数字,ボーナス数字\n" + "".join(
        f"第{i}回,1 2 8 9 15 22 29,36 37\n" for i in range(1, 106)), encoding="utf-8")
    data = layout_projection(out, {105: (group, draw, grade(group, draw))})
    assert data["wins"] == data["fifth"] == 0
    assert data["spread"] == data["compared"] == 1
    assert len(data["models"]) == 4 and data["minimum"] == 26
    assert "predicted_numbers" not in str(data)
