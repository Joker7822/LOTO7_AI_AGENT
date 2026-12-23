#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import argparse
import csv
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import audit_ledger as ledger
import production_ticket_geometry35 as geometry35
import loto7_v2_runner as v2
import loto7_v4_runner as v4
from loto7_evolving_agent import fingerprint_file, make_history, read_csv_flexible

REPORT_VERSION = "weekly-production-publisher-v3-ledger-canonical"


def read_tickets(path: Path) -> List[str]:
    if not path.exists():
        return []
    out: List[str] = []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            numbers = str(row.get("numbers", "")).strip()
            if numbers:
                out.append(numbers)
    return out


def render_latest_prediction(state: Dict[str, object], tickets: List[str], generated_at: str) -> str:
    lines = [
        "LOTO7 最新予測",
        "=" * 56,
        f"対象回: {state.get('target_round', '')}",
        f"予測基準: {state.get('latest_round', '')} / {state.get('latest_draw_date', '')}",
        f"予測作成(JST): {generated_at}",
        f"モデル: {state.get('model_version', '')}",
        "",
    ]
    for i, numbers in enumerate(tickets, 1):
        lines.append(f"{i}. {numbers}")
    return "\n".join(lines) + "\n"


def current_production_outputs_are_current(
    out_dir: Path,
    data_sha: str,
    champion_version: str,
    expected_latest_round: Optional[int] = None,
    expected_target_round: Optional[int] = None,
) -> bool:
    state = v4.load_json(out_dir / "agent_state.json", {})
    tickets = read_tickets(out_dir / "candidate_tickets.csv")
    ok = bool(
        state.get("model_version") == champion_version
        and state.get("data_sha256") == data_sha
        and len(tickets) == 5
    )
    if expected_latest_round is not None:
        ok = ok and v4.parse_round(state.get("latest_round")) == expected_latest_round
    if expected_target_round is not None:
        ok = ok and v4.parse_round(state.get("target_round")) == expected_target_round
    return bool(ok)


def current_production_is_frozen_and_current(
    out_dir: Path, data_sha: str, champion_version: str
) -> bool:
    return current_production_outputs_are_current(out_dir, data_sha, champion_version)


def _frozen_target_rows(out_dir: Path, target_round: int) -> List[Dict[str,str]]:
    preds = out_dir / "predictions.csv"
    corrections = out_dir / "prediction_corrections.csv"
    rows = [
        r for r in ledger.active_prediction_rows(preds, corrections)
        if ledger.rno(r.get("target_round", "")) == target_round
    ]
    rows.sort(key=lambda r: int(r.get("ticket") or 999))
    if rows and len(rows) != 5:
        raise RuntimeError(
            f"frozen Production target 第{target_round}回 has {len(rows)} active tickets; expected 5"
        )
    if rows and target_round >= geometry35.MIN_TARGET_ROUND:
        geometry35.validate_issued_rows(rows, target_round)
    return rows


def publish(
    csv_path: Path = Path("loto7.csv"),
    out_dir: Path = Path("loto7_agent_output"),
    champion_file: Path = Path("loto7_agent_output/model_champion.json"),
    research_state: Path = Path("loto7_agent_output/v4_research_state.json"),
    min_train: int = 100,
    republish_only: bool = False,
) -> Dict[str, object]:
    out_dir.mkdir(parents=True, exist_ok=True)
    df = read_csv_flexible(csv_path)
    x, clean = make_history(df)
    loto_rows = ledger.read_csv(csv_path)
    data_sha = fingerprint_file(csv_path)
    champion = v2.load_champion(champion_file)
    research = v4.load_json(research_state, {})
    generation = int(research.get("generation", 0))
    checked_at = v4.now_jst()

    latest_round_text = str(clean["回別"].iloc[-1]) if "回別" in clean.columns else ""
    latest_round = v4.parse_round(latest_round_text) or int(len(clean))
    target_round = latest_round + 1

    preds = out_dir / "predictions.csv"
    corrections = out_dir / "prediction_corrections.csv"
    ledger.append_prediction_invalidations(loto_rows, preds, corrections, data_sha)

    frozen = _frozen_target_rows(out_dir, target_round)
    if frozen:
        # Republishing is a display operation, not a new issuance. Never
        # overwrite the canonical state or invent a publication timestamp.
        original = v4.load_json(out_dir / "weekly_production_prediction_state.json", {})
        policy = (
            geometry35.issued_policy(frozen, target_round)
            if target_round >= geometry35.MIN_TARGET_ROUND
            else "champion_original"
        )
        recorded = (
            original.get("published") is True
            and original.get("target_round") == f"第{target_round}回"
            and original.get("model_version") == frozen[0].get("model_version")
            and original.get("ticket_policy") == policy
            and bool(original.get("published_at_jst"))
            and all(row.get("data_sha256") == original.get("data_sha256") for row in frozen)
        )
        from production_pair_evidence import verify_frozen
        verify_frozen(frozen, original if recorded else {}, target_round)
        (out_dir / "latest_prediction.txt").write_text(
            ledger.render_latest(preds, corrections, latest_round),
            encoding="utf-8",
        )
        result = {
            "report_version": REPORT_VERSION,
            "checked_at_jst": checked_at,
            "published_at_jst": original["published_at_jst"] if recorded else None,
            "published": recorded,
            "reason": "republished_frozen_ledger_prediction",
            "data_sha256": original.get("data_sha256") if recorded else None,
            "model_version": frozen[0].get("model_version", ""),
            "target_round": f"第{target_round}回",
            "schedule_policy": "Friday 13:00-17:00 JST (exclusive cutoff)",
            "production_promotion_method": (
                "explicit_operator_policy_switch_without_proven_future_roi"
                if frozen[0].get("model_version", "").endswith(
                    ("+" + geometry35.ROI_CASH_VERSION, "+" + geometry35.ROI_COOCCURRENCE_VERSION)
                ) else "future_oos_only"
            ),
            "ticket_policy": policy,
        }
        return result

    if republish_only:
        (out_dir / "latest_prediction.txt").write_text(
            ledger.render_latest(preds, corrections, latest_round),
            encoding="utf-8",
        )
        result = {
            "report_version": REPORT_VERSION,
            "checked_at_jst": checked_at,
            "published": False,
            "reason": "no_frozen_prediction_to_republish",
            "data_sha256": data_sha,
            "model_version": champion.version(),
            "target_round": f"第{target_round}回",
            "schedule_policy": "Friday 13:00-17:00 JST (exclusive cutoff)",
            "production_promotion_method": "future_oos_only",
        }
        # An unissued next round must not erase the last formal issuance.
        return result

    # Frozen predictions are handled above; the new ranked layout starts
    # only with unfrozen targets 705+. Research promotion gates are untouched.
    if target_round >= geometry35.MIN_TARGET_ROUND:
        if target_round >= geometry35.RANKED_MIN_TARGET_ROUND:
            # load_champion falls back silently on invalid/missing data.
            # For ranked Production the approved model identity must be explicit.
            raw_champion = v4.load_json(champion_file, {})
            if (raw_champion.get("model_version") != champion.version()
                    or v4.cfg_from_obj(raw_champion.get("config")) != champion):
                raise RuntimeError("ranked Production requires a valid approved Champion file")
        geometry35.production_window_guard(datetime.fromisoformat(v4.now_jst()))
        state = geometry35.prepare_new_production_outputs(
            csv_path=csv_path,
            out_dir=out_dir,
            champion_version=champion.version(),
            data_sha=data_sha,
            latest_round=latest_round,
            target_round=target_round,
            latest_draw_date=clean["抽せん日"].iloc[-1].date().isoformat(),
            git_sha=os.environ.get("GITHUB_SHA", "local"),
            source_path=out_dir / "source_validation.json",
            history=x,
            champion_config=champion,
            min_train=min_train,
        )
    else:
        geometry35.production_window_guard(datetime.fromisoformat(v4.now_jst()))
        reused_current_outputs = current_production_outputs_are_current(
            out_dir,
            data_sha,
            champion.version(),
            expected_latest_round=latest_round,
            expected_target_round=target_round,
        )
        if reused_current_outputs:
            state = v4.load_json(out_dir / "agent_state.json", {})
        else:
            production = v4.ensure_production_outputs(
                x,
                clean,
                champion,
                out_dir,
                min_train,
                data_sha,
                os.environ.get("GITHUB_SHA", "local"),
                generation,
                force=False,
                promotion=None,
            )
            state = production.get("state") if isinstance(production.get("state"), dict) else {}

    if state.get("data_sha256") != data_sha:
        raise RuntimeError("refusing weekly Production freeze: agent_state data SHA is stale")
    if v4.parse_round(state.get("latest_round")) != latest_round:
        raise RuntimeError("refusing weekly Production freeze: agent_state latest round is stale")
    if v4.parse_round(state.get("target_round")) != target_round:
        raise RuntimeError("refusing weekly Production freeze: agent_state target round mismatch")

    ticket_rows = ledger.read_csv(out_dir / "candidate_tickets.csv")
    if target_round >= geometry35.MIN_TARGET_ROUND:
        # Belt-and-suspenders: no editable candidate file can change the
        # audited geometry between model preparation and the canonical append.
        from balanced_uniform_portfolio import validate_portfolio
        if [int(r.get("ticket", 0)) for r in ticket_rows] != [1, 2, 3, 4, 5]:
            raise RuntimeError("disjoint35 candidate ticket indices must be 1..5")
        validate_portfolio([
            tuple(int(n) for n in r.get("numbers", "").split())
            for r in ticket_rows
        ])
    from production_pair_fixed35 import FIRST_TARGET, freeze_new
    if target_round >= FIRST_TARGET:
        state, checked_at, added = freeze_new(
            csv_path, out_dir, loto_rows, ticket_rows, state, data_sha)
    else:
        # Recheck after training, immediately before the canonical append.
        checked_at = v4.now_jst()
        geometry35.production_window_guard(datetime.fromisoformat(checked_at))
        added = ledger.append_current_predictions(
            loto_rows, ticket_rows, preds, state, current_data_sha=data_sha,
            corrections=corrections, created_at=checked_at)
    if added != 5:
        raise RuntimeError(f"expected to freeze 5 new Production tickets, froze {added}")

    frozen = _frozen_target_rows(out_dir, target_round)
    if len(frozen) != 5:
        raise RuntimeError("Production ledger freeze did not produce exactly 5 active tickets")

    (out_dir / "latest_prediction.txt").write_text(
        ledger.render_latest(preds, corrections, latest_round),
        encoding="utf-8",
    )
    result = {
        "report_version": REPORT_VERSION,
        "checked_at_jst": checked_at,
        "published_at_jst": checked_at,
        "published": True,
        "reason": "frozen_to_canonical_prediction_ledger",
        "data_sha256": data_sha,
        "model_version": frozen[0].get("model_version", champion.version()),
        "target_round": f"第{target_round}回",
        "schedule_policy": "Friday 13:00-17:00 JST (exclusive cutoff)",
        "production_promotion_method": state.get(
            "production_promotion_method", "future_oos_only"
        ),
        "ticket_policy": (
            str(state.get("production_ticket_policy_version"))
            if target_round >= geometry35.MIN_TARGET_ROUND else "champion_original"
        ),
    }
    if "production_subset32" in state:
        result["production_subset32"] = state["production_subset32"]
    if "production_pair_fixed" in state:
        from production_pair_evidence import verify_frozen
        result["production_pair_fixed"] = state["production_pair_fixed"]
        verify_frozen(frozen, result, target_round)
    v4.write_json(out_dir / "weekly_production_prediction_state.json", result)
    if "production_pair_fixed" in state:
        # Sidecar failures must never trigger a second publication or overwrite evidence.
        try:
            from bonus_pair_comparison import record_new_issue
            record_new_issue(out_dir, target_round, frozen, result)
        except (ImportError, OSError, ValueError, KeyError, TypeError) as exc:
            print(f"::warning::Paired monitoring unavailable for {target_round}: {exc}")
    return result


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Publish Production Friday 13:00 JST to before 17:00 JST"
    )
    ap.add_argument("--csv", type=Path, default=Path("loto7.csv"))
    ap.add_argument("--out-dir", type=Path, default=Path("loto7_agent_output"))
    ap.add_argument(
        "--champion-file",
        type=Path,
        default=Path("loto7_agent_output/model_champion.json"),
    )
    ap.add_argument(
        "--research-state",
        type=Path,
        default=Path("loto7_agent_output/v4_research_state.json"),
    )
    ap.add_argument("--min-train", type=int, default=100)
    ap.add_argument(
        "--republish-only",
        action="store_true",
        help="Re-publish an already-frozen Production target; never create a new forecast.",
    )
    args = ap.parse_args()
    result = publish(
        args.csv,
        args.out_dir,
        args.champion_file,
        args.research_state,
        args.min_train,
        republish_only=args.republish_only,
    )
    print(f"[WEEKLY-PRODUCTION] {json.dumps(result, ensure_ascii=False, sort_keys=True)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
