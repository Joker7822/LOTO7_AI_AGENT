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


def test_current_selection_does_not_mix_older_versions_or_export_seats(tmp_path):
    from production_pair_evidence import VERSION, ROI_COOCCURRENCE_VERSION
    out = tmp_path / "output"
    out.mkdir()
    draw = dict(main=[1, 2, 8, 9, 15, 22, 29], bonus=[36, 37])
    model = f"subset32-no20-v1-m00+{VERSION}+{ROI_COOCCURRENCE_VERSION}"
    settled = {}
    for t in (708, 709, 710, 711):
        group = [dict(ticket=str(i+1), predicted_numbers=" ".join(map(str, range(7*i+1, 7*i+8))),
                      model_version=model) for i in range(5)]
        if t == 710:
            group[0]["model_version"] = "legacy"
        if t == 711:
            for ticket in group:
                ticket["model_version"] = "legacy"
        settled[t] = group, draw, grade(group, draw)
    (tmp_path/"loto7.csv").write_text("回別,本数字,ボーナス数字\n" + "".join(
        f"第{i}回,1 2 8 9 15 22 29,36 37\n" for i in range(604, 712)), encoding="utf-8")
    data = layout_projection(out, settled)
    assert data["compared"] == 4 and data["plan_a_compared"] == 1
    assert "あと25回" in data["focus"]
    for item in data["models"]:
        assert item["wins"] == data["models"][0]["wins"] + item["gained6"] - item["lost6"]
    assert "predicted_numbers" not in str(data) and model not in str(data)
