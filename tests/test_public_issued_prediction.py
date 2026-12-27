"""Only already-published canonical Production tickets may be displayed."""
from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path

import pytest

from public_issued_prediction import VERSION, preview


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "readonly"
    out = root / "loto7_agent_output"
    out.mkdir(parents=True)
    shutil.copyfile("loto7.csv", root / "loto7.csv")
    for name in ("source_validation.json", "weekly_production_prediction_state.json",
                 "predictions.csv", "prediction_corrections.csv", "actual_results.csv"):
        shutil.copyfile(Path("loto7_agent_output") / name, out / name)
    return root



def append_actual(path, main, bonus):
    with path.open(encoding="utf-8-sig", newline="") as f:
        fieldnames=list(csv.DictReader(f).fieldnames)
    row={k:"" for k in fieldnames}
    row.update({"result_id":"synthetic", "recorded_at_jst":"2026-10-23T21:00:00+09:00",
                "round":"第700回", "draw_date":"2026-10-23",
                "main_numbers":main, "bonus_numbers":bonus,
                "source_verification":"verified_two_result_sources",
                "source_status":"ok", "source_report_sha256":"abc"})
    with path.open("a", encoding="utf-8", newline="") as f:
        csv.DictWriter(f, fieldnames=fieldnames).writerow(row)


def evidence(root):
    p = root / "loto7_agent_output"
    return (json.loads((p / "source_validation.json").read_text()),
            json.loads((p / "weekly_production_prediction_state.json").read_text()))


def overwrite_csv(path, fn):
    with path.open(encoding="utf-8-sig", newline="") as f:
        original = list(csv.DictReader(f))
    fn(original)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(original[0]))
        writer.writeheader()
        writer.writerows(original)


def test_latest_canonical_published_five_tickets_and_verified_result_gate(project):
    src, published = evidence(project)
    p, hashes = preview(project, src, published)
    target = int(published["target_round"].strip("第回"))
    assert p["version"] == VERSION
    assert p["status"] == "published"
    assert p["target_round"] == target
    assert p["source_base_round"] == target - 1
    assert target <= src["latest"]["round"] + 1
    assert p["result_status"] == ("independently_verified" if p["current_result"]
                                  else "awaiting_independently_verified_draw")
    assert [t["ticket"] for t in p["tickets"]] == [1, 2, 3, 4, 5]
    assert all(len(t["numbers"]) == len(set(t["numbers"])) == 7 for t in p["tickets"])
    if target == 701:
        # Actual, immutable first ticket of the original 701 Production freeze.
        assert p["tickets"][0]["numbers"] == [6, 16, 22, 23, 24, 25, 28]
    if p["current_result"] is not None:
        assert p["current_result"]["round"] == target
        assert len(p["current_result"]["tickets"]) == 5
    if p["latest_verified"] is not None:
        last = p["latest_verified"]
        assert 1 <= last["round"] <= target
        assert last["source_verification"] == "verified_two_result_sources"
        assert len(last["tickets"]) == 5
        assert all(len(t["numbers"]) == 7 for t in last["tickets"])
        if p["current_result"] is not None:
            assert last["round"] == target
    assert p["accuracy_claim"] is False
    assert p["no_future_oos_vectors"] is True
    assert set(hashes) == {"prediction_ledger", "prediction_corrections", "production_actuals"}


def test_unpublished_state_never_exposes_even_existing_ledger_tickets(project):
    src, pub = evidence(project)
    pub["published"] = False
    p, hashes = preview(project, src, pub)
    assert p["status"] == "not_published"
    assert p["tickets"] == []
    assert p["latest_verified"] is None
    assert hashes == {}


def test_forbid_all_invalidated_current_tickets(project):
    src, pub = evidence(project)
    out = project / "loto7_agent_output"
    active = preview(project, src, pub)[0]["tickets"]
    assert len(active) == 5
    with (out / "predictions.csv").open(encoding="utf-8-sig", newline="") as f:
        raw = [r for r in csv.DictReader(f)
               if r["target_round"] == pub["target_round"] and r["ticket"] == "1"]
    assert len(raw) == 1
    with (out / "prediction_corrections.csv").open("a", encoding="utf-8") as f:
        f.write("\n" + raw[0]["prediction_id"] + ",2099-01-01T00:00:00+09:00,invalidate,stale,abc,def\n")
    with pytest.raises(ValueError, match="count is not five"):
        preview(project, src, pub)


@pytest.mark.parametrize("column,wrong,err", [
    ("predicted_numbers", "01 01 02 03 04 05 06", "duplicate or unsorted"),
    ("model_version", "unregistered-shadow", r"(model version mismatch|model policy is missing or changed|mixed Production model versions)"),
    ("target_round", "第9999回", "count is not five"),
    ("prediction_created_at_jst", "2099-01-01T00:00:00+09:00", "not recorded before draw"),
])
def test_canonical_ledger_mismatch_blocks_public_projection(project, column, wrong, err):
    src, pub = evidence(project)
    path = project / "loto7_agent_output" / "predictions.csv"
    def tamper(rows):
        for r in rows:
            if r["target_round"] == pub["target_round"] and r["ticket"] == "1":
                r[column] = wrong
                break
    overwrite_csv(path, tamper)
    with pytest.raises(ValueError, match=err):
        preview(project, src, pub)


def test_stale_source_for_current_new_forecast_is_blocked(project):
    src, pub = evidence(project)
    pub["data_sha256"] = "e" * 64
    with pytest.raises(ValueError, match="another source snapshot"):
        preview(project, src, pub)


def test_current_published_forecast_requires_independent_result_evidence(project):
    src, pub = evidence(project)
    target = int(pub["target_round"].strip("第回"))
    if src["latest"]["round"] != target:
        pytest.skip("latest issued target has not yet been graded")
    p, _ = preview(project, src, pub)
    assert p["result_status"] == "independently_verified"
    assert p["current_result"]["round"] == target
    assert len(p["current_result"]["tickets"]) == 5

    src["verification"] = "degraded_single_result_source"
    degraded, _ = preview(project, src, pub)
    assert degraded["current_result"] is None
    assert degraded["result_status"] == "awaiting_independently_verified_draw"


def test_source_disagreement_never_creates_graded_draw(project):
    src, pub = evidence(project)
    target = int(pub["target_round"].strip("第回"))
    if src["latest"]["round"] != target:
        pytest.skip("latest issued target has not yet been graded")
    src["status"] = "ok"
    src["verification"] = "verified_two_result_sources"
    # Preserve the recorded verified actual; forge only the current claimed
    # source result. This must not create a false lottery grade.
    src["latest"]["main"] = [4, 5, 6, 7, 8, 9, 10]
    src["latest"]["bonus"] = [11, 12]
    with pytest.raises(ValueError, match="disagrees"):
        preview(project, src, pub)


def test_future_702_dashboard_never_displays_overlapping_issued_tickets():
    import production_ticket_geometry35 as geometry
    from public_issued_prediction import forecast_group
    tickets = geometry.portfolio_for_target(702)
    rows = [
        {"prediction_id": f"future-{i}", "target_round": "第702回",
         "base_round": "第701回", "ticket": str(i),
         "prediction_created_at_jst": "2026-11-06T15:00:00+09:00",
         "target_draw_date_estimate": "2026-11-06",
         "predicted_numbers": " ".join(f"{n:02d}" for n in numbers),
         "model_version": "baseline-test+" + geometry.VERSION}
        for i, numbers in enumerate(tickets, 1)
    ]
    assert len(forecast_group(rows, 702, required=True)) == 5
    bad = [dict(r) for r in rows]
    bad[1]["predicted_numbers"] = bad[0]["predicted_numbers"]
    with pytest.raises(ValueError, match="overlap"):
        forecast_group(bad, 702, required=True)
    bad = [dict(r) for r in rows]
    bad[2]["model_version"] = "champion_original"
    with pytest.raises(ValueError, match="policy"):
        forecast_group(bad, 702, required=True)


def test_frozen_701_remains_displayable_even_with_overlapping_numbers(project):
    src, state = evidence(project)
    if state["target_round"] != "第701回":
        pytest.skip("canonical file now tracks a later issued target")
    result, _ = preview(project, src, state)
    assert result["target_round"] == 701
    assert len(result["tickets"]) == 5
    assert len({n for r in result["tickets"] for n in r["numbers"]}) < 35



def test_verified_current_701_is_also_recent_history_not_empty(project):
    src, pub = evidence(project)
    if src["latest"]["round"] != 701 or pub["target_round"] != "第701回":
        pytest.skip("this fixture does not have a verified current 701 target")
    result, hashes = preview(project, src, pub)
    assert result["current_result"] is not None
    assert result["latest_verified"]["round"] == 701
    assert result["latest_verified"]["source_verification"] == "verified_two_result_sources"
    assert [r["main_hits"] for r in result["latest_verified"]["tickets"]] == [2, 1, 2, 3, 2]
    assert result["latest_verified"]["tickets"][3]["grade"] == "6等"
    assert result["latest_verified"]["tickets"][3]["numbers"] == [6, 10, 12, 21, 22, 23, 24]
    assert result["latest_verified"]["issued_at_jst"] == "2026-10-30T15:20:56+09:00"
    assert set(hashes) == {"prediction_ledger", "prediction_corrections", "production_actuals"}


def test_degraded_700_does_not_hide_older_verified_699(project):
    src, pub = evidence(project)
    if src["latest"]["round"] != 701 or pub["target_round"] != "第701回":
        pytest.skip("fixture does not include round 701")
    # Untrust ONLY the present 701 result in this isolated fixture.
    # The archived 700 draw is already single-source, so the latest safe
    # earlier grade must skip 700 and select a genuinely trusted prior draw.
    src["verification"] = "degraded_single_result_source"
    result, _ = preview(project, src, pub)
    assert result["current_result"] is None
    assert result["result_status"] == "awaiting_independently_verified_draw"
    assert result["latest_verified"]["round"] == 699
    assert len(result["latest_verified"]["tickets"]) == 5
    assert all("numbers" in t for t in result["latest_verified"]["tickets"])


def test_previously_issued_history_rejects_backdated_tickets(project):
    src, pub = evidence(project)
    if src["latest"]["round"] != 701 or pub["target_round"] != "第701回":
        pytest.skip("fixture does not include round 701")
    src["verification"] = "degraded_single_result_source"
    path = project / "loto7_agent_output" / "predictions.csv"
    def make_late(rows):
        for r in rows:
            if r["target_round"] == "第699回":
                r["prediction_created_at_jst"] = "2026-10-16T20:01:00+09:00"
    overwrite_csv(path, make_late)
    with pytest.raises(ValueError, match="not recorded before draw"):
        preview(project, src, pub)



def test_issued_v2_705_is_public_and_wrong_policy_is_blocked(project):
    """Dashboard reads ACTUALLY frozen v2 only; research previews stay hidden."""
    from loto7_evolving_agent import fingerprint_file
    from production_disjoint35_policy import ROI_CASH_VERSION
    source, published = evidence(project)
    if source.get("latest", {}).get("round", 0) < 704:
        pytest.skip("pinned historical fixture predates future v2 public issuance")
    out = project / "loto7_agent_output"
    path = out / "predictions.csv"
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames)
        existing = list(reader)
    if source.get("latest", {}).get("round", 0) >= 705:
        # Round 705 is now real evidence: test the actual frozen rows rather
        # than appending duplicate synthetic tickets or pretending ungraded.
        if published.get("target_round") != "第705回":
            pytest.skip("current publication is no longer round 705")
        view,_=preview(project,source,published)
        assert view["target_round"]==705
        assert view["model"].endswith("+"+ROI_CASH_VERSION)
        assert len(view["tickets"])==5
        published["ticket_policy"]="production-disjoint35-layout-v1"
        with pytest.raises(ValueError,match="wrong ticket policy"):
            preview(project,source,published)
        return
    # Add a valid synthetic, newly issued five-ticket group. No draw result
    # for #705 exists and nothing is written to the real Production ledger.
    model = "baseline-5fdb8dc2ad+" + ROI_CASH_VERSION
    at = "2026-11-27T13:15:00+09:00"
    new = []
    for i in range(1, 6):
        t = {key: "" for key in fieldnames}
        t.update({
            "prediction_id": f"v2-safe-test-{i}",
            "prediction_created_at_jst":at,
            "base_round":"第704回",
            "base_draw_date":"2026-11-20",
            "target_round":"第705回",
            "target_draw_date_estimate":"2026-11-27",
            "ticket":str(i),
            "predicted_numbers":" ".join(f"{n:02d}" for n in range((i-1)*7+1,i*7+1)),
            "model_version":model,
            "data_sha256":fingerprint_file(project / "loto7.csv"),
        })
        new.append(t)
    with path.open("w",encoding="utf-8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(existing+new)
    published.update({
        "published":True,"target_round":"第705回",
        "published_at_jst":"2026-11-27T13:25:00+09:00",
        "ticket_policy":ROI_CASH_VERSION,
        "model_version":model,
        "data_sha256":fingerprint_file(project / "loto7.csv"),
    })
    view,_ = preview(project,source,published)
    assert view["target_round"]==705
    assert view["model"]==model
    assert len(view["tickets"])==5
    assert view["current_result"] is None
    assert view["result_status"]=="awaiting_independently_verified_draw"
    assert all(len(t["numbers"])==7 for t in view["tickets"])
    published["ticket_policy"]="production-disjoint35-layout-v1"
    with pytest.raises(ValueError, match="wrong ticket policy"):
        preview(project,source,published)


def test_dashboard_rejects_stale_publication_pointer(project):
    src, published = evidence(project)
    def append_new(rows):
        rows.append(dict(rows[-1], target_round="第9999回", prediction_id="later"))
    overwrite_csv(project / "loto7_agent_output/predictions.csv", append_new)
    with pytest.raises(ValueError, match="lags"):
        preview(project, src, published)
