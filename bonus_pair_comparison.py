"""Paired, prospective monitoring. Only the regular publisher may save new snapshots.

No fitting, purchases, retroactive freezes, statistical promotion or writes to
the Production ledger. Read the newest actual event, including any correction.
"""
from __future__ import annotations

import json
import re
from datetime import time
from pathlib import Path
from tempfile import NamedTemporaryFile

import audit_ledger as ledger
from production_pair_evidence import FIRST_TARGET, VERSION, verify_frozen
from production_publication_status import stamp, TRUST, round_no

END = FIRST_TARGET + 25
PROTOCOL = "bonus-pair-prospective-26-v1"
ARMS = {"bonus": "本番・案A", "previous": "従来方式", "base": "交換前"}


def _hash(value):
    return ledger.sha_text(json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False))


def _path(out, target):
    return out / "bonus_pair_oos" / f"freeze_{target:04d}.json"


def _portfolios(target, issued, state):
    baskets = verify_frozen(issued, state, target)
    when = stamp(state["published_at_jst"])
    if (not baskets or state["production_pair_fixed"]["version"] != VERSION
            or state["target_round"] != f"第{target}回" or state["published"] is not True):
        raise ValueError("invalid bonus-pair issuance")
    verify_issue_events(target, issued, when, state["data_sha256"])
    return baskets


def verify_issue_events(target, issued, when, prefix):
    if (when.weekday() != 4 or not time(13) <= when.time() < time(17)
            or not re.fullmatch(r"[0-9a-f]{64}", prefix)
            or len({row["prediction_id"] for row in issued}) != 5):
        raise ValueError("invalid bonus-pair issuance")
    for row in issued:
        key = f"{target}|{row['ticket']}|{row['predicted_numbers']}|{row['prediction_created_at_jst']}"
        if (row["prediction_id"] != ledger.sha_text(key)[:20]
                or stamp(row["prediction_created_at_jst"]) != when
                or row["target_round"] != f"第{target}回"
                or row["base_round"] != f"第{target-1}回"
                or row["target_draw_date_estimate"] != when.date().isoformat()
                or row["data_sha256"] != prefix):
            raise ValueError("mismatched bonus-pair ledger")


def record_new_issue(out, target, issued, publication):
    """Called only after a fresh successful five-row append, never on redisplay."""
    if not FIRST_TARGET <= target <= END:
        return
    baskets = _portfolios(target, issued, publication)
    fields = ("target_round", "published", "published_at_jst", "model_version",
              "data_sha256", "production_pair_fixed")
    data = {"protocol": PROTOCOL, "target": target,
            "publication": {k: publication[k] for k in fields},
            "ledger_sha256": _hash(issued), "portfolio_sha256": _hash(baskets)}
    path = _path(out, target)
    path.parent.mkdir(exist_ok=True)
    # Only expose a complete file. An existing freeze is never replaced.
    content = json.dumps(dict(data, record_sha256=_hash(data)), ensure_ascii=False,
                         indent=2, sort_keys=True, allow_nan=False) + "\n"
    with NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(content)
            stream.close()
            path.hardlink_to(tmp)
        finally:
            tmp.unlink(missing_ok=True)


def score(basket, main, bonus, actual):
    grades = [ledger.grade_ticket(ticket, main, bonus) for ticket in basket]
    maximum = max(h for h, _, _ in grades)
    awards = [ledger.money(actual.get(g+"当選金額")) for _, _, g in grades if g != "はずれ"]
    return {"won": int(bool(awards)), "ge4": int(maximum >= 4), "ge5": int(maximum >= 5),
            "reference_yen": None if None in awards else sum(awards)}


def verified_baskets(target, data, issued):
    """Require the original, pre-draw archive and its matching active ledger."""
    if not isinstance(data, dict):
        raise ValueError("invalid bonus-pair snapshot")
    digest = _hash({k: v for k, v in data.items() if k != "record_sha256"})
    if (data.get("record_sha256") != digest or data["protocol"] != PROTOCOL
            or data["target"] != target
            or _hash(issued) != data["ledger_sha256"]):
        raise ValueError("bonus-pair archive and ledger disagree")
    baskets = _portfolios(target, issued, data["publication"])
    if _hash(baskets) != data["portfolio_sha256"]:
        raise ValueError("portfolio mismatch")
    return baskets


def _grade(target, data, issued, actual):
    baskets = verified_baskets(target, data, issued)
    confirmed = confirmed_numbers(target, issued, actual)
    if confirmed is None:
        return None
    main, bonus = confirmed
    return {arm: score(baskets[arm], main, bonus, actual) for arm in ARMS}


def confirmed_numbers(target, issued, actual):
    """Check the latest actual event, independently of the 26-draw comparison."""
    if not actual or actual.get("source_status") != "ok" or actual.get("source_verification") != TRUST:
        return None
    main, bonus = (ledger.nums(actual[k]) for k in ("main_numbers", "bonus_numbers"))
    observed = stamp(actual["recorded_at_jst"])
    draw = actual["draw_date"]
    fields = ["round", "draw_date", "main_numbers", "bonus_numbers",
              *(f"{g}等当選金額" for g in range(1, 7)), "carryover"]
    if (actual["round"] != f"第{target}回" or draw != issued[0]["target_draw_date_estimate"]
            or observed < stamp(draw+"T18:30:00+09:00")
            or not re.fullmatch(r"[0-9a-f]{64}", actual["source_report_sha256"])
            or _hash({k: actual[k] for k in fields})[:20] != actual["result_id"]
            or len(main) != 7 or len(bonus) != 2 or len(set(main+bonus)) != 9
            or not all(1 <= num <= 37 for num in main+bonus)):
        raise ValueError("invalid bonus-pair actual result")
    return main, bonus


def summary(out: Path):
    active = ledger.active_prediction_rows(out/"predictions.csv", out/"prediction_corrections.csv")
    actuals = {round_no(r["round"]): r for r in ledger.read_csv(out/"actual_results.csv")}
    latest = max((n for n in actuals if n), default=0)
    report = out/"source_validation.json"
    if report.exists():
        last = json.loads(report.read_text(encoding="utf-8")).get("latest", {}).get("round")
        if type(last) is int:
            latest = max(latest, last)
    grades, pending, missing, blocked = {}, [], [], []
    for target in range(FIRST_TARGET, END+1):
        path = _path(out, target)
        issued = [r for r in active if round_no(r["target_round"]) == target]
        if not path.exists():
            if target <= latest or issued:
                missing.append(target)
            continue
        try:
            if not (out/"prediction_corrections.csv").is_file():
                raise ValueError("corrections ledger unavailable")
            data = json.loads(path.read_text(encoding="utf-8"))
            issued.sort(key=lambda r: int(r["ticket"]))
            result = _grade(target, data, issued, actuals.get(target))
            if result is None:
                pending.append(target)
            else:
                grades[target] = result
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError):
            blocked.append(target)
    return {"protocol": PROTOCOL, "pending": pending, "missing": missing,
            "blocked": blocked, "rounds": grades, **metrics(grades),
            "automatic_promotion": False, "actual_purchase_verified": False}


def metrics(grades):
    """Summarize matched draws only. The historical replay calls this separately."""
    n = len(grades)
    totals = {}
    for arm in ARMS:
        results = [g[arm] for g in grades.values()]
        amounts = [r["reference_yen"] for r in results]
        wins = sum(r["won"] for r in results)
        totals[arm] = {
            "won": wins, "rate": wins/n if n else None,
            "ge4": sum(r["ge4"] for r in results), "ge5": sum(r["ge5"] for r in results),
            "reference_roi": sum(amounts)/(1500*n) if n and None not in amounts else None,
        }
    changes = {}
    for arm in ("previous", "base"):
        delta = [g["bonus"]["won"]-g[arm]["won"] for g in grades.values()]
        changes[arm] = {"gain": delta.count(1), "loss": delta.count(-1)}
    return {"graded": n, "totals": totals, "paired": changes}


def status_lines(out):
    title = ["", "## 本番・案Aと比較用2方式（第709〜734回）", ""]
    try:
        state = summary(out)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError, IndexError):
        return title + ["台帳の読み取りに失敗したため集計を保留しています。"]
    n = state["graded"]
    lines = [f"照合済み **{n}/26回**。同じ抽せんで3方式がそろう回だけを集計します。"]
    for key, label in (("pending", "結果確認待ち"), ("missing", "事前記録なし"), ("blocked", "照合不一致")):
        if state[key]:
            lines.append(f"- {label}　" + "、".join(f"第{t}回" for t in state[key]))
    if n:
        lines += ["", "| 方式 | 当せん回数 | 当せん率 | 4個以上 | 5個以上 | 参考回収率 |",
                  "|---|---:|---:|---:|---:|---:|"]
        for arm, label in ARMS.items():
            r = state["totals"][arm]
            roi = "未確定" if r["reference_roi"] is None else f"{r['reference_roi']:.2%}"
            lines.append(f"| {label} | {r['won']} | {r['rate']:.2%} | {r['ge4']} | {r['ge5']} | {roi} |")
        lines.append("")
        for arm, delta in state["paired"].items():
            lines.append(f"- {ARMS[arm]}との比較　案Aのみ当せん {delta['gain']}回、相手のみ {delta['loss']}回")
    lines += ["", "各方式5口。参考回収率は公表配当での試算。実購入は確認していません。自動昇格は行いません。"]
    return title + lines


if __name__ == "__main__":
    print(json.dumps(summary(Path("loto7_agent_output")), ensure_ascii=False, indent=2))
