#!/usr/bin/env python3
"""Read-only CI verification of a prospective learning transition in a sandbox.

Never run this against the production checkout: the supplied sandbox may
receive a single new, independently trusted grade and a subsequent freeze.
The registered learner and its algorithm manifest remain unchanged.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import continuous_learning_agent as loop


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError("prospective dry-run: " + message)


def verify_transition(root: Path, out: Path, source_report: Path, *, now=None) -> dict:
    root, out, source_report = root.resolve(), out.resolve(), source_report.resolve()
    x, clean, latest = loop.validated_draws(root / "loto7.csv")
    source = loop.validate_trusted_source(root / "loto7.csv", source_report)
    trusted = bool(source["trusted"])
    require(int(source["round"]) == latest, "source round mismatch")

    def bytes_or_empty(path: Path) -> bytes:
        return path.read_bytes() if path.exists() else b""

    immutable_inputs = {p: p.read_bytes() for p in (
        root / "loto7.csv", source_report, *(root / name for name in loop.FILES_LOCKED)
    )}
    old_registration = bytes_or_empty(out / loop.REGISTRATION)
    old_bytes = {name: bytes_or_empty(out / name) for name in (loop.FREEZES, loop.RESULTS)}
    old_freezes = loop.read_chain(out / loop.FREEZES, kind="freeze")
    old_grades = loop.read_chain(out / loop.RESULTS, kind="grading")
    old_target = old_freezes[-1]["target_round"] if old_freezes else None

    # Derive the only legal transition from the PRE-run ledger and independent
    # source trust, not from a hard-coded current draw or the new report.
    expected_grades, expected_freezes = len(old_grades), len(old_freezes)
    expected_target = old_target
    if old_target is None:
        require(latest < loop.START_TARGET, "missing first pre-draw freeze")
        if latest == loop.START_TARGET - 1 and trusted:
            expected_freezes += 1
            expected_target = loop.START_TARGET
    else:
        require(latest <= old_target, "missing result/freeze; no retrospective recovery")
        if latest == old_target and trusted:
            expected_grades += 1
            expected_freezes += 1
            expected_target = latest + 1

    report = loop.run(root, out, source_report, now=now)
    reg = loop.read_json(out / loop.REGISTRATION, required=True)
    require(reg["algorithm_manifest"] == loop.manifest(root), "registered algorithm changed")
    require(reg.get("production_autonomy") is False
            and reg.get("promotion_role") == "diagnostic_only", "registration grants authority")
    state, registry, freezes, grades = loop.validate_ledger(reg, out, x, clean)
    require(len(grades) == expected_grades and len(freezes) == expected_freezes,
            "unexpected grade or freeze count")
    require(state.get("current_target_round") == expected_target
            and report.get("current_prefrozen_target") == expected_target,
            "unexpected next frozen target")
    require(state.get("trusted_draws") == report.get("trusted_draws") == expected_grades,
            "trusted grade count mismatch")
    require(report.get("latest_seen_round") == latest
            and report.get("latest_source_trusted") is trusted,
            "report misstates latest source trust")
    require(state.get("promotion_role") == report.get("promotion_role") == "diagnostic_only"
            and report.get("production_promotion_eligible") is False
            and report.get("p_value_authorized") is False
            and report.get("independent_evidence_only_after_prefreeze") is True,
            "research-only authority violated")
    require(freezes[:len(old_freezes)] == old_freezes
            and grades[:len(old_grades)] == old_grades,
            "historical records changed")
    for name, previous in old_bytes.items():
        require(bytes_or_empty(out / name).startswith(previous), "historical ledger bytes changed")
    if old_registration:
        require((out / loop.REGISTRATION).read_bytes() == old_registration,
                "registration bytes changed")
    if expected_target is not None:
        require(expected_target == loop.START_TARGET + expected_grades
                and registry["target_round"] == expected_target,
                "target does not follow registered sequence")
    if expected_freezes > len(old_freezes):
        require(registry["base_round"] == latest
                and registry["base_data_sha256"] == loop.fingerprint_file(root / "loto7.csv"),
                "new freeze does not bind to current verified prefix")
    if expected_grades > len(old_grades):
        require(grades[-1]["target_round"] == latest
                and grades[-1]["frozen_record_sha256"] == old_freezes[-1]["record_sha256"],
                "new grade does not bind to previous freeze")
    require(all(p.read_bytes() == before for p, before in immutable_inputs.items()),
            "source or locked implementation changed")

    # An immediate retry may not append another grade or rewrite any evidence.
    before_retry = {name: bytes_or_empty(out / name) for name in (
        loop.REGISTRATION, loop.REGISTRY, loop.STATE, loop.FREEZES, loop.RESULTS
    )}
    require(loop.run(root, out, source_report, now=now) == report, "retry is not idempotent")
    require(all(bytes_or_empty(out / name) == before for name, before in before_retry.items()),
            "retry changed registered evidence")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--source-report", type=Path, required=True)
    args = parser.parse_args()
    report = verify_transition(args.repo_root, args.out_dir, args.source_report)
    print("Prospective dry-run:", report["status"],
          "trusted_draws=", report["trusted_draws"],
          "target=", report["current_prefrozen_target"])


if __name__ == "__main__":
    main()
