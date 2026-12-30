import json
from pathlib import Path
from shutil import copyfile

import numpy as np
import pytest

import audit_ledger as ledger
from research import multi_swap_prospective as check
from test_production_bonus_pair import issued


def test_registration_binds_model_history_and_code(tmp_path):
    inputs = check.registration(Path("."))
    assert inputs["through_708"]["n"] == 584
    with pytest.raises(ValueError, match="709"):
        check._initial_fit(inputs, [{}]*709)
    path = Path("research/multi_swap_oos/registration.json")
    (tmp_path/path).parent.mkdir(parents=True)
    for f in (*check.FILES, path):
        copyfile(f, tmp_path/f)
    assert check.registration(tmp_path) == inputs
    (tmp_path/check.FILES[0]).write_text("changed")
    with pytest.raises(ValueError, match="protocol"):
        check.registration(tmp_path)
    copyfile(check.FILES[0], tmp_path/check.FILES[0])
    data = check.load_json(tmp_path/path)
    data["inputs"]["through_708"]["rhs"][1][1] += .1
    (tmp_path/path).write_text(json.dumps(data))
    with pytest.raises(ValueError, match="protocol"):
        check.registration(tmp_path)


def test_only_the_full_fixed_horizon_can_report_a_difference():
    pairs = dict.fromkeys(range(710, 735), (0, 0))
    pairs.update({710: (0, 1), 711: (3, 0), 712: (1, 2), 734: (0, 2)})
    result = check._finish(pairs)
    assert result["any_prize"] == dict(plan_a=2, candidate=3, gained=2, lost=1, net=1, paired_p=1.)
    assert result["grade_5_or_better"]["net"] == 1
    assert result["grade_4_or_better"]["net"] == -1
    del pairs[713]
    with pytest.raises(ValueError):
        check._finish(pairs)
    pairs[735] = (0, 1)
    with pytest.raises(ValueError):
        check._finish(pairs)


def test_first_commitment_and_prefix_boundaries():
    inputs = check.registration(Path("."))
    base = [tuple(range(i, i+7)) for i in range(1, 36, 7)]
    fit = check.study.RollingFit()
    fit.n = 585
    rows = ledger.read_csv(Path("loto7.csv"))[:699]
    main, bonus, _ = check.study.training_arrays_from_canonical_rows(rows)
    with pytest.raises(ValueError, match="prefix"):
        check._decision(fit, 710, base, main, bonus, inputs)
    main = np.concatenate((main, main[-10:]))
    bonus = np.concatenate((bonus, bonus[-10:]))
    with pytest.raises(ValueError, match="commitment"):
        check._decision(fit, 710, base, main, bonus, inputs)
    expected = check.sha_object([710, base, base])  # all weights zero
    assert check._decision(fit, 710, base, main, bonus, dict(inputs, first_comparison_sha256=expected))[0] == 0


def test_checked_issuance_initialization_excluded_and_missing_freeze_rejected(tmp_path, monkeypatch):
    # Synthetic ledger via the real weekly publisher, using isolated fixture files.
    args, _, _ = issued(tmp_path, monkeypatch)
    out, path = tmp_path/"loto7_agent_output", tmp_path/"loto7.csv"
    args["out_dir"].rename(out)
    args["csv_path"].rename(path)
    rows = ledger.read_csv(path)
    row = dict(rows[0], 回別="第709回", 抽せん日="2026-12-25")
    rows.append(row)
    ledger.write_csv(path, rows, list(rows[0]))
    source = out/"source_validation.json"
    source.write_text(json.dumps({
        "status": "ok", "verification": check.plan.TRUST,
        "verification_provenance": {"draw_csv_sha256": check.sha_bytes(path.read_bytes())},
        "latest": {"round": 709, "date": row["抽せん日"], "main": ledger.nums(row["本数字"]),
                   "bonus": ledger.nums(row["ボーナス数字"])},
    }))
    monkeypatch.setattr(ledger, "now_jst", lambda: "2026-12-25T20:00:00+09:00")
    actuals = out/"actual_results.csv"
    assert ledger.append_actual_snapshots([row], out/"predictions.csv", actuals, source) == 1
    inputs = dict(check.registration(Path(".")), prefix_sha256=check.sha_object(rows))
    monkeypatch.setattr(check, "registration", lambda _: inputs)
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    assert check.evaluate(tmp_path) == dict(status="awaiting_issuance", target=710, scored=0)
    assert before == {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    actual = ledger.read_csv(actuals)[0]
    ledger.write_csv(actuals, [actual, dict(actual, source_status="historical")], ledger.ACTUAL_FIELDS)
    with pytest.raises(ValueError, match="unverified"):
        check.evaluate(tmp_path)
    check.plan._path(out, 709).unlink()
    with pytest.raises(ValueError, match="missing original"):
        check.evaluate(tmp_path)
