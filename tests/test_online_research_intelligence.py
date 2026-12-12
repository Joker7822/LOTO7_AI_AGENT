"""Online collected scholarly data: bounded, SHA-anchored analytic tests."""
from __future__ import annotations

import copy
import hashlib
import json
import os
import subprocess
from pathlib import Path

import pytest

import online_research_intelligence as intel

ROOT = Path(__file__).resolve().parents[1]


def test_real_collected_papers_are_reconciled_and_not_approved():
    r = intel.run(ROOT)
    snap = r["research_snapshot"]
    assert 1 <= snap["paper_count"] <= 36
    assert snap["topic_count"] == 6
    assert 1 <= snap["proposal_count"] <= 6
    assert r["quality_checks"]["audit_chain_verified"]
    assert r["quality_checks"]["metadata_lineage_verified"]
    assert sum(r["provider_status_distribution"].values()) == snap["paper_count"]
    assert len(r["topic_analytics"]) == 6
    assert all(t["bibliometric_scope"] == "nonrepresentative_capped_title_filtered_intake"
               and t["full_text_examined"] == 0 and not t["lottery_skill_established"]
               for t in r["topic_analytics"])


def test_stale_or_untrusted_latest_source_is_not_falsely_promoted():
    r = intel.run(ROOT)
    src, previous = r["source"], r["research_snapshot"]
    stale = (previous["draw_sha256"] != src["sha256"]
             or previous["last_resolved_round"] != src["round"])
    assert r["quality_checks"]["literature_synced_to_current_draw"] is not stale
    assert ("online_literature_analysis_uses_older_draw_snapshot" in r["blockers"]) == stale
    # The live research pipeline can catch up within round 700. Trust and
    # freshness must be evaluated from hashes, not a hardcoded round number.
    assert src["round"] >= 1
    assert ("latest_draw_requires_independent_source_corroboration" in
            r["blockers"]) is not src["independent_two_source_verified"]


def test_snapshot_freshness_transitions_do_not_depend_on_lottery_round(monkeypatch):
    baseline = intel.run(ROOT)
    original = baseline["source"]
    # Reproduce the stale evidence path even when a regularly scheduled job
    # has already updated the collected research journal.
    stale_source = dict(original, round=original["round"] + 1)
    monkeypatch.setattr(intel, "current_source", lambda _: stale_source)
    outdated = intel.run(ROOT)
    assert outdated["quality_checks"]["literature_synced_to_current_draw"] is False
    assert "online_literature_analysis_uses_older_draw_snapshot" in outdated["blockers"]
    for field in ("new_real_experiments", "new_predictions_generated"):
        assert outdated[field] == 0
    assert outdated["production_or_champion_changed"] is False
    # Restore the verified source and require a consistent fresh judgment.
    monkeypatch.setattr(intel, "current_source", lambda _: original)
    current = intel.run(ROOT)
    expected = (current["source"]["sha256"] ==
                current["research_snapshot"]["draw_sha256"] and
                current["source"]["round"] ==
                current["research_snapshot"]["last_resolved_round"])
    assert current["quality_checks"]["literature_synced_to_current_draw"] == expected


def test_real_analytical_controls_do_not_run_new_predictors():
    r = intel.run(ROOT)
    null = r["executed_fixed_analytical_controls"]
    assert null["uniform_seven_of_37_expected_top7_hits"] == pytest.approx(49/37)
    assert null["disjoint35_expected_composite"] > null["one_shared34_expected_composite"]
    assert null["first_prize_probability_five_distinct_tickets"] == pytest.approx(
        5 / 10_295_472
    )
    assert r["new_predictions_generated"] == r["new_real_experiments"] == 0
    assert not r["auto_promotion_authorized"]
    assert not r["production_or_champion_changed"]
    assert not r["future_oos_registry_modified"]
    assert not r["registered_protocols_changed"]
    assert not r["automatic_paper_method_execution"]


def test_theme_metrics_are_reconcilable_for_multitag_papers():
    r = intel.run(ROOT)
    for t in r["topic_analytics"]:
        assert t["papers_tagged"] == (
            t["currently_two_provider_matched"] +
            t["previously_matched_not_refreshed"] + t["pending_or_conflicting"]
        )
        assert sum(t["publication_year_counts"].values()) == t["papers_tagged"]
        assert t["distinct_dois"] == sorted(set(t["distinct_dois"]))


def test_practical_handoffs_are_fixed_not_untrusted_external_commands():
    r = intel.run(ROOT)
    a = r["practical_handoffs"]
    assert len(a) == r["research_snapshot"]["proposal_count"]
    assert len({v["action_id"] for v in a}) == len(a)
    for v in a:
        assert v["safe_operational_application"] == intel.SAFE_METHODS[v["topic"]][0]
        assert v["handoff_priority"] in {
            "verify_bibliographic_identity", "review_full_text_methods_and_license"
        }
        for field in ("method_from_external_paper_executed", "experiment_authorized",
                      "new_budget_granted", "future_oos_registered",
                      "production_promotion_allowed"):
            assert v[field] is False


def test_csv_export_is_safe_and_reproducible():
    result = intel.run(ROOT)
    content = intel.csv_export(result)
    assert content.count("\n") == 7
    assert "=HYPERLINK" not in content
    assert "https://" not in content
    assert content == intel.csv_export(result)
    assert intel.markdown(result) == intel.markdown(result)


def test_read_only_inputs_remain_bit_identical_and_run_is_repeatable():
    targets = [
        "loto7.csv", "loto7_agent_output/always_on_accuracy_research_journal.jsonl",
        "loto7_agent_output/always_on_accuracy_research_state.json",
        "loto7_agent_output/research_verified_publications.json",
        "loto7_agent_output/research_cycle_guard.json",
        "loto7_agent_output/research_experiment_proposals.json",
        "research/disjoint_future_oos/freeze_0701.json",
        "loto7_agent_output/model_champion.json",
    ]
    hashes = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in targets}
    assert intel.run(ROOT) == intel.run(ROOT)
    assert all(hashlib.sha256((ROOT / p).read_bytes()).hexdigest() == h
               for p, h in hashes.items())


def test_real_research_inputs_have_provenance_chain():
    papers, reviewed, plans, pub, readiness, guard, statuses = intel.frozen_inputs(ROOT)
    assert len(papers) == len(statuses) == reviewed["count"]
    assert plans["count"] == len(plans["proposals"])
    if pub["discovery_state_sha256"] != reviewed["discovery_state_sha256"]:
        state_path = ROOT / "loto7_agent_output" / intel.discovery.STATE
        state = intel.read(state_path)
        assert state["observation_only"] is True
        if pub["discovery_tip_sha256"] == state["last_record_sha256"]:
            assert pub["discovery_state_sha256"] == hashlib.sha256(state_path.read_bytes()).hexdigest()
        else:
            historic = intel._committed_state(ROOT, pub["discovery_state_sha256"])
            assert historic["last_record_sha256"] == pub["discovery_tip_sha256"]
            assert historic["latest_resolved_round"] == pub["latest_round"]
        assert set(statuses) == {p["doi"] for p in papers}
    else:
        assert pub["discovery_tip_sha256"] == reviewed["discovery_chain_tip"]
    assert readiness["input_draw_sha256"] == plans["draw_history_sha256"]


@pytest.mark.parametrize("name,field,value", [
    ("research_literature_reviews.json", "triage", 999),
    ("research_experiment_proposals.json", "grant", True),
    ("research_verified_publications.json", "verify", False),
    ("research_application_readiness.json", "auto_production_release", True),
])
def test_modified_external_metadata_or_privileges_fail_closed(monkeypatch, name, field, value):
    original = intel.read
    def fake(path):
        obj = original(path)
        if path.name == name:
            obj = copy.deepcopy(obj)
            if field == "triage":
                obj["reviews"][0]["triage_score_not_accuracy"] = value
            elif field == "grant":
                obj["proposals"][0]["new_trial_budget_granted"] = value
            elif field == "verify":
                obj["verifications"][0]["status"] = "two_provider_bibliography_matched"
                obj["verifications"][0]["openalex_consistent"] = value
            else:
                obj[field] = value
        return obj
    monkeypatch.setattr(intel, "read", fake)
    with pytest.raises(ValueError):
        intel.run(ROOT)


def test_unknown_doi_from_bibliography_is_rejected(monkeypatch):
    original = intel.read
    def fake(path):
        obj = original(path)
        if path.name == "research_verified_publications.json":
            obj = copy.deepcopy(obj)
            obj["verifications"][0]["doi"] = "10.9999/forged"
        return obj
    monkeypatch.setattr(intel, "read", fake)
    with pytest.raises(ValueError, match="forged or unknown"):
        intel.run(ROOT)


def test_corrupt_audit_chain_is_rejected(tmp_path, monkeypatch):
    # Mutate the actual serialized journal, then use the real cryptographic
    # SHA-chain verifier. Forging its validated return value would bypass the
    # protected trust boundary and would not be a meaningful test.
    chain_file = ROOT / "loto7_agent_output/always_on_accuracy_research_journal.jsonl"
    corrupted = tmp_path / "mutated.jsonl"
    rows = chain_file.read_text().splitlines()
    first = json.loads(rows[0])
    first["record_sha256"] = "0" * 64
    rows[0] = json.dumps(first, separators=(",", ":"))
    corrupted.write_text("\n".join(rows) + "\n")
    actual_reader = intel.discovery.read_chain
    monkeypatch.setattr(intel.discovery, "read_chain",
                        lambda path: actual_reader(corrupted))
    with pytest.raises(ValueError, match="tampered"):
        intel.run(ROOT)


def test_claimed_source_verification_cannot_override_independent_guard(monkeypatch):
    monkeypatch.setattr(intel.operations.trust, "validate_trusted_source",
                        lambda *_: {"trusted": False, "round": None})
    src = intel.read(ROOT / "loto7_agent_output/source_validation.json")
    if src["verification"] == "verified_two_result_sources":
        with pytest.raises(ValueError, match="fails trust guard"):
            intel.current_source(ROOT)
    else:
        assert not intel.current_source(ROOT)["independent_two_source_verified"]


def test_frozen_research_proposals_use_historically_registered_budget_not_new_round():
    papers, reviewed, plans, verified, readiness, guard, statuses = intel.frozen_inputs(ROOT)
    assert plans["research_mode"] == reviewed["research_mode"]
    assert all(p["same_data_search_currently_permitted"] ==
               (plans["research_mode"] == "SEARCH") for p in plans["proposals"])
    assert all(not p["new_trial_budget_granted"] and
               not p["production_promotion_authorized"] and
               not p["code_execution_authorized"] for p in plans["proposals"])
    report = intel.run(ROOT)
    if guard["data_sha256"] != plans["draw_history_sha256"]:
        assert report["quality_checks"]["literature_synced_to_current_draw"] is False
        assert "online_literature_analysis_uses_older_draw_snapshot" in report["blockers"]
    assert report["new_real_experiments"] == 0
    assert report["new_predictions_generated"] == 0


def test_frozen_proposal_cannot_claim_a_new_budget_on_same_source(monkeypatch):
    original = intel.read
    def same_data_guard(path):
        obj = original(path)
        if path.name == "research_cycle_guard.json":
            obj = copy.deepcopy(obj)
            frozen = original(ROOT / "loto7_agent_output/research_experiment_proposals.json")
            obj["data_sha256"] = frozen["draw_history_sha256"]
            obj["search_enabled"] = frozen["research_mode"] != "SEARCH"
            obj["mode"] = "SEARCH" if obj["search_enabled"] else "WAIT_FOR_NEW_DATA"
        return obj
    monkeypatch.setattr(intel, "read", same_data_guard)
    with pytest.raises(ValueError, match="same-data frozen permission"):
        intel.frozen_inputs(ROOT)


def test_observation_only_snapshot_is_chronologically_anchored_not_falsely_current():
    """Once the hourly journal advances, old verified DOI metadata remains historic."""
    result = intel.run(ROOT)
    rev = intel.read(ROOT / "loto7_agent_output/research_literature_reviews.json")
    current = intel.read(ROOT / "loto7_agent_output/always_on_accuracy_research_state.json")
    snap = result["research_snapshot"]
    if current.get("observation_only") is True and (
        rev.get("discovery_chain_tip") != current.get("last_record_sha256")
    ):
        assert snap["historical_snapshot_validated"] is True
        assert snap["discovery_chain_tip"] == rev["discovery_chain_tip"]
        assert snap["discovery_state_sha256"] == rev["discovery_state_sha256"]
        assert snap["live_discovery_chain_tip"] == current["last_record_sha256"]
        assert result["quality_checks"]["discovery_metadata_is_current"] is False
        assert "research_metadata_anchored_to_prior_observational_snapshot" in result["blockers"]
        assert result["research_snapshot"]["paper_count"] == rev["count"]
    else:
        assert snap["historical_snapshot_validated"] is False
        assert result["quality_checks"]["discovery_metadata_is_current"] is True
    assert not result["auto_promotion_authorized"]
    assert not result["production_or_champion_changed"]


def test_historical_snapshot_without_observation_only_permission_is_rejected(monkeypatch):
    source = intel.read
    def forged(path):
        data = source(path)
        if path.name == intel.discovery.STATE:
            data = copy.deepcopy(data)
            data["observation_only"] = False
        return data
    monkeypatch.setattr(intel, "read", forged)
    rev = source(ROOT / "loto7_agent_output/research_literature_reviews.json")
    state = source(ROOT / "loto7_agent_output/always_on_accuracy_research_state.json")
    if rev["discovery_chain_tip"] != state["last_record_sha256"]:
        with pytest.raises(ValueError, match="stale or altered"):
            intel.run(ROOT)


def test_forged_historical_discovery_catalog_is_rejected(monkeypatch):
    source = intel.read
    def forged(path):
        data = source(path)
        if path.name == intel.review.REVIEW_FILE:
            data = copy.deepcopy(data)
            data["reviews"][0]["title"] = "Tampered DOI metadata"
        return data
    monkeypatch.setattr(intel, "read", forged)
    with pytest.raises(ValueError, match="historical DOI|triage|stale"):
        intel.run(ROOT)


def test_forged_historical_chain_tip_not_accepted(monkeypatch):
    source = intel.read
    def forged(path):
        data = source(path)
        if path.name == intel.review.REVIEW_FILE:
            data = copy.deepcopy(data)
            data["discovery_chain_tip"] = "0" * 64
        return data
    monkeypatch.setattr(intel, "read", forged)
    with pytest.raises(ValueError, match="past SHA chain|stale"):
        intel.run(ROOT)


def test_observation_only_tail_cannot_authorize_external_methods(monkeypatch):
    base = intel.discovery.read_chain
    def changed(path):
        history = copy.deepcopy(base(path))
        history[-1]["automatic_model_selection"] = True
        return history
    monkeypatch.setattr(intel.discovery, "read_chain", changed)
    data = intel.read(ROOT / "loto7_agent_output/always_on_accuracy_research_state.json")
    rev = intel.read(ROOT / "loto7_agent_output/research_literature_reviews.json")
    if data.get("observation_only") and data["last_record_sha256"] != rev["discovery_chain_tip"]:
        with pytest.raises(ValueError, match="unsafe|stale"):
            intel.run(ROOT)


def test_verifier_cannot_claim_unanchored_newer_catalog(monkeypatch):
    original = intel.read
    def fake(path):
        obj = original(path)
        if path.name == intel.verification.EVIDENCE:
            obj = copy.deepcopy(obj)
            obj["discovery_tip_sha256"] = "f" * 64
        return obj
    monkeypatch.setattr(intel, "read", fake)
    with pytest.raises(ValueError, match="does not trace"):
        intel.frozen_inputs(ROOT)


# Actual Nov 30 incidents: review=41, DOI verification=101, current=102/103.
# Build a standalone temporary Git repository containing the exact historical
# state bytes. No network access, live production writes or future OOS changes.
@pytest.fixture(params=[
    "a0eeb689ab171e546b69f0af90c71cfe10c5c5d0",
    "2bba623c4aca9eb7dfbc7f72e98135e62fd912c7",
])
def intermediate_incident(tmp_path, request):
    def git(root, *args):
        return subprocess.check_output(["git", "-C", str(root), *args])
    history_root = Path(os.environ.get("LOTO7_REGRESSION_HISTORY_ROOT", str(ROOT)))
    out = tmp_path / "loto7_agent_output"
    out.mkdir()
    state_path = out / intel.discovery.STATE
    rel = state_path.relative_to(tmp_path).as_posix()
    state_path.write_bytes(git(
        history_root, "show", "715bef077cce0f8a7087809744b059eee3ebd451:" + rel
    ))
    git(tmp_path, "init", "-q")
    git(tmp_path, "add", rel)
    git(tmp_path, "-c", "user.name=Regression", "-c",
        "user.email=regression@example.invalid", "-c", "commit.gpgsign=false",
        "commit", "-qm", "Historical DOI source")
    names = [intel.discovery.STATE, intel.discovery.LEDGER, intel.review.REVIEW_FILE,
             intel.review.DESIGN_FILE, intel.verification.EVIDENCE,
             intel.gate.STATUS_FILE, intel.discovery.FILES["budget"]]
    for name in names:
        target = out / name
        target.write_bytes(git(
            history_root, "show", request.param + ":" + target.relative_to(tmp_path).as_posix()
        ))
    git(tmp_path, "add", ".")
    git(tmp_path, "-c", "user.name=Regression", "-c",
        "user.email=regression@example.invalid", "-c", "commit.gpgsign=false",
        "commit", "-qm", "Incident snapshot")
    return tmp_path


def test_intermediate_incident_reconciles_actual_historical_bytes(intermediate_incident):
    root = intermediate_incident
    out = root / "loto7_agent_output"
    before = {p.name: p.read_bytes() for p in out.iterdir()}
    papers, reviewed, plans, verified, readiness, guard, statuses = intel.frozen_inputs(root)
    assert len(papers) == len(statuses) == 24
    assert len(verified["verifications"]) == 28
    assert verified["latest_round"] == 705
    assert reviewed["last_resolved_round"] == readiness["latest_round"] == 700
    assert verified["discovery_tip_sha256"] != reviewed["discovery_chain_tip"]
    state = intel.read(out / intel.discovery.STATE)
    assert state["sequence"] in (102, 103)
    assert verified["discovery_tip_sha256"] != state["last_record_sha256"]
    assert not guard["search_enabled"]
    assert all(not p["production_promotion_authorized"] for p in plans["proposals"])
    assert {p.name: p.read_bytes() for p in out.iterdir()} == before


@pytest.mark.parametrize("field,value", [
    ("discovery_state_sha256", "0" * 64),
    ("discovery_tip_sha256", "f" * 64),
    ("latest_round", 706),
    ("research_mode", "SEARCH"),
    ("discovery_tip_sha256", "7fb86a08242284d686d4c2e406d6e7c9aa52f3cd9ec8717e05fd5a5ed160efdd"),
])
def test_intermediate_incident_rejects_forged_provenance(intermediate_incident, field, value):
    path = intermediate_incident / "loto7_agent_output" / intel.verification.EVIDENCE
    doc = intel.read(path)
    doc[field] = value
    path.write_text(json.dumps(doc))
    with pytest.raises(ValueError, match="does not trace"):
        intel.frozen_inputs(intermediate_incident)


def test_intermediate_incident_rejects_forged_doi(intermediate_incident):
    path = intermediate_incident / "loto7_agent_output" / intel.verification.EVIDENCE
    doc = intel.read(path)
    doc["verifications"][0]["doi"] = "10.9999/forged"
    path.write_text(json.dumps(doc))
    with pytest.raises(ValueError, match="forged or unknown"):
        intel.frozen_inputs(intermediate_incident)


def test_intermediate_incident_missing_git_history_fails_closed(intermediate_incident):
    import shutil
    shutil.rmtree(intermediate_incident / ".git")
    with pytest.raises(ValueError, match="does not trace"):
        intel.frozen_inputs(intermediate_incident)


def test_each_online_evidence_generation_uses_its_own_research_mode():
    papers, reviewed, plans, verified, readiness, guard, statuses = intel.frozen_inputs(ROOT)
    chain = intel.discovery.read_chain(ROOT / "loto7_agent_output" / intel.discovery.LEDGER)
    by_tip = {row["record_sha256"]: row for row in chain}
    review_mode = by_tip[reviewed["discovery_chain_tip"]]["research_mode"]
    doi_mode = by_tip[verified["discovery_tip_sha256"]]["research_mode"]
    assert reviewed["research_mode"] == plans["research_mode"] == readiness["research_mode"] == review_mode
    assert verified["research_mode"] == doi_mode
    assert set(statuses) == {p["doi"] for p in papers}
    assert not intel.run(ROOT)["auto_promotion_authorized"]


def test_forged_bibliography_mode_fails_against_its_own_anchor(monkeypatch):
    original = intel.read
    def fake(path):
        obj = original(path)
        if path.name == intel.verification.EVIDENCE:
            obj = copy.deepcopy(obj)
            obj["research_mode"] = "SEARCH" if obj["research_mode"] != "SEARCH" else "WAIT_FOR_NEW_DATA"
        return obj
    monkeypatch.setattr(intel, "read", fake)
    with pytest.raises(ValueError, match="does not trace"):
        intel.frozen_inputs(ROOT)
