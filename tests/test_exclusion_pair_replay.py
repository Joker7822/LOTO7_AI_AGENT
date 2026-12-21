"""Regression checks for the historical two-number comparison."""
import csv
import math
from pathlib import Path
import sys

import numpy as np
import pytest

import production_pair_ridge as ridge
from research import exclusion_pair_replay as study


@pytest.fixture(scope="module")
def rows():
    with Path("loto7.csv").open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))[:130]


@pytest.fixture(scope="module")
def records(rows):
    return study.replay(rows[:126])


def test_exact_pair_count_and_centered_features(rows):
    h, b, _ = study.training_arrays_from_canonical_rows(rows)
    assert len(set(zip(study.LEFT, study.RIGHT))) == 666
    assert all(study.safe_pairs(x).sum() == 435 for x in h)
    f = study.features(h, b)
    assert f.shape == (666, 6)
    assert np.allclose(f.mean(axis=0), 0)
    assert np.allclose(f.std(axis=0), 1)
    for col, width in enumerate((26, 52, 104)):
        direct = sum(study.safe_pairs(x) for x in h[-width:])
        assert np.allclose((direct-direct.mean())/direct.std(), f[:, col])
    with pytest.raises(ValueError):
        study.features(h[:103], b[:103])


def test_target_and_future_cannot_affect_selection(rows):
    h, b, _ = study.training_arrays_from_canonical_rows(rows)
    before = list(study.pair_plans(h, b))
    h2, b2 = h.copy(), b.copy()
    h2[125:], b2[125:] = h[:5], b[:5]
    after = list(study.pair_plans(h2, b2))
    assert before[:2] == after[:2] == list(study.pair_plans(h[:126], b[:126]))
    assert before[2][3] != after[2][3]
    assert [i+1 for i, *_ in before] == list(range(125, 131))


def test_ridge_matches_full_batch_solution(rows):
    h, b, _ = study.training_arrays_from_canonical_rows(rows)
    t, _, pair, w = next(study.pair_plans(h, b))
    x = np.vstack([study.features(h[:j], b[:j]) for j in range(104, t)])
    y = np.concatenate([study.safe_pairs(h[j]) - 435/666 for j in range(104, t)])
    manual = np.linalg.solve(x.T @ x + 6660*np.eye(6), x.T @ y)
    assert np.allclose(w, manual)
    scores = study.features(h[:t], b[:t]) @ manual
    pos = np.flatnonzero((study.LEFT == pair[0]-1) & (study.RIGHT == pair[1]-1))
    assert len(pos) == 1 and scores[pos[0]] == pytest.approx(max(scores), abs=1e-12)


def test_exact_ties_use_target_neutral_order(rows, monkeypatch):
    h, b, _ = study.training_arrays_from_canonical_rows(rows)
    monkeypatch.setattr(ridge, "features", lambda *args: np.zeros((666, 6)))
    for i, neutral, selected, _ in study.pair_plans(h, b):
        order = study.subset.rank_order(np.ones(37), i+1)
        assert neutral == selected == tuple(sorted(order[-2:]))


@pytest.mark.parametrize("pair", [(36, 37), (2, 36), (3, 4), (35, 1)])
def test_minimum_seat_changes(pair):
    original = list(range(1, 38))
    result, swaps = study.replace_pair(original, pair)
    assert sorted(result) == original
    assert set(result[35:]) == set(pair)
    assert sum(a != b for a, b in zip(original[:35], result[:35])) == len(swaps)
    assert set(swaps) == set(original[:35]).intersection(pair)
    assert all(n == result[i] for i, n in enumerate(original[:35]) if n not in pair)


@pytest.mark.parametrize("bad", [(1, 1), (1, 0), (3,), (1, 2, 3)])
def test_invalid_pair_rejected(bad):
    with pytest.raises(ValueError, match="invalid ranking or pair"):
        study.replace_pair(list(range(1, 38)), bad)


def test_exact_uniform_placement():
    # No bonus retained, two tickets cannot each have >=4 of seven mains.
    direct = 5*sum(math.comb(7, i)*math.comb(28, 7-i) for i in range(4, 8))/math.comb(35, 7)
    assert study.random_layout_rate(7, 0) == pytest.approx(direct)
    assert study.fair_win_rate() == pytest.approx(0.1897359712415657, abs=1e-14)
    assert study.upper_tail(2, 3, 0.5) == pytest.approx(0.5)
    assert study.upper_tail(0, 584, study.BASE) == 1.0
    with pytest.raises(ValueError):
        study.random_layout_rate(5, 1)


def test_actual_layout_uses_only_prefix_and_exclusions(rows, records):
    alternate = [*rows[:124], dict(rows[124], 本数字=rows[0]["本数字"],
                                   ボーナス数字=rows[0]["ボーナス数字"])]
    changed = study.replay(alternate)
    assert len(records) == 6
    for before, after in zip(records[:3], changed, strict=True):
        for key in ("pair", "fixed_tickets", "v4_tickets", "retry"):
            assert before[key] == after[key]
    for i in (0, 3):
        base = records[i]
        assert base["fixed_tickets"] == base["v4_tickets"]
        for r in records[i:i+3]:
            fixed = r["fixed_tickets"].split("|")
            for t, new in zip(base["v4_tickets"].split("|"), fixed, strict=True):
                assert set(t.split()) - set(r["pair"].split()) <= set(new.split())
            for layout in ("fixed", "v4"):
                seats = r[layout+"_tickets"].replace("|", " ").split()
                assert sorted(map(int, seats+r["pair"].split())) == list(range(1, 38))
    with pytest.raises(ValueError, match="insufficient"):
        study.replay(rows[:124])


def test_held_is_not_scored_as_loss(records):
    edited = [dict(r, v4_any_prize=None) if r["arm"] == "ridge" else r for r in records]
    data = study.report(edited, "test")
    model = data["all"]["ridge"]
    assert model["v4"]["win_rate"] is None and model["v4"]["held"] == 2
    assert model["v4"]["vs_protected"]["matched"] == 0
    assert model["fixed"]["generated"] == 2
    assert model["avoidance_vs_protected"]["matched"] == 2
    assert data["exploratory_one_sided_p"]["ridge_v4_any_prize"] is None
    assert not data["production_promotion"] and data["future_test_draws"] == 0
    with pytest.raises(ValueError, match="incomplete"):
        study.summarize(edited[:-1])


def test_reference_mismatch_stops(records, tmp_path):
    path = tmp_path/"draws.csv"
    path.write_text("draw\n999\n", encoding="utf-8")
    with pytest.raises(ValueError, match="stage 1 mismatch"):
        study.check_reference(records, path)


def test_cli_will_not_overwrite_or_accept_modified_source(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["replay", "--out-dir", str(tmp_path)])
    with pytest.raises(FileExistsError):
        study.main()
    path = tmp_path/"loto7.csv"
    path.write_bytes(Path("loto7.csv").read_bytes())
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["replay", "--out-dir", "new"])
    monkeypatch.setattr(study, "verify_source", lambda *args: path.write_bytes(b"changed"))
    with pytest.raises(ValueError, match="source changed"):
        study.main()
    assert not Path("new").exists()
