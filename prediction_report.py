"""Supplement the completed ledger audit with draw-level statistics.

Only prediction_results.txt is replaced. The registered R25 ledger code,
its append-only data and the prospective comparison stay independent.
"""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from typing import Dict, List, Optional, Tuple

from audit_ledger import (
    active_prediction_rows, fmt, grade_ticket, money, now_jst, nums, read_csv, rno,
)


def grade_summary(draws: List[List[str]], excluded: int) -> List[str]:
    """Summarize complete five-ticket draws. Each threshold counts a draw once."""
    def rate(count: int, total: int) -> str:
        return f"{count}/{total}（{count / total:.2%}）" if total else "対象なし"

    grades = [f"{i}等" for i in range(1, 7)]
    tickets = [grade for draw in draws for grade in draw]
    lines = [
        "【正式予測の当選率】5口すべて照合済みの回のみ集計",
        f"対象 {len(draws)}回・{len(tickets)}口 / 判定待ち・不完全 {excluded}回",
        "抽選回別（同じ回に複数口当選しても1回）",
    ]
    for threshold in (6, 5, 4):
        eligible = set(grades[:threshold])
        hits = sum(not eligible.isdisjoint(draw) for draw in draws)
        lines.append(f"{threshold}等以上 {rate(hits, len(draws))}")
    lines.append(f"全当選口の割合 {rate(sum(g in grades for g in tickets), len(tickets))}")
    lines.append("等級別（各等級のみ）")
    for grade in grades:
        count = sum(grade in draw for draw in draws)
        lines.append(f"{grade} 抽選回 {rate(count, len(draws))} / 口数 {rate(tickets.count(grade), len(tickets))}")
    return lines


def loss_detail(rows: List[Dict[str, str]]) -> Optional[Tuple[int, int, str]]:
    """Inspect five reconciled losing tickets in ticket order, counting shared numbers once."""
    if len(rows) != 5 or not rows[0].get("target_round"):
        return None
    main = nums(rows[0].get("actual_main_numbers", ""))
    bonus = nums(rows[0].get("actual_bonus_numbers", ""))
    if (len(main) != 7 or len(bonus) != 2 or len(set(main + bonus)) != 9
            or not all(1 <= n <= 37 for n in main + bonus)):
        return None

    pool = set()
    hits = []
    for row in rows:
        ticket = nums(row.get("predicted_numbers", ""))
        if (len(ticket) != 7 or len(set(ticket)) != 7 or not all(1 <= n <= 37 for n in ticket)
                or sorted(nums(row.get("actual_main_numbers", ""))) != sorted(main)
                or sorted(nums(row.get("actual_bonus_numbers", ""))) != sorted(bonus)):
            return None
        mh, bh, grade = grade_ticket(ticket, main, bonus)
        if (grade != "はずれ" or row.get("grade") != grade
                or (str(mh), str(bh)) != (row.get("main_hits"), row.get("bonus_hits"))):
            return None
        pool.update(ticket)
        hits.append(mh)

    missing = set(main) - pool
    covered = 7 - len(missing)
    best = max(hits)
    detail = (f"{rows[0]['target_round']} 本数字 {covered}/7・未採用 {fmt(missing) or 'なし'}"
              f"・各口 {'/'.join(map(str, hits))}・最多 {best}個")
    if best == 3:
        detail += "・本数字3個の口にボーナスなし" if pool.intersection(bonus) else "・ボーナス未採用"
    return covered, best, detail


def loss_summary(losses: List[List[Dict[str, str]]]) -> List[str]:
    details = [result for rows in losses if (result := loss_detail(rows)) is not None]
    spread = sum(covered >= 4 for covered, _, _ in details)
    all_seven = sum(covered == 7 for covered, _, _ in details)
    near = sum(best == 3 for _, best, _ in details)
    return [
        f"【全5口落選の内訳】分析 {len(details)}回・照合不整合 {len(losses)-len(details)}回",
        f"本数字が5口合計で4個以上、各口3個以下 {spread}回（うち全7個を含む回 {all_seven}回）",
        f"本数字が5口合計で3個以下 {len(details)-spread}回",
        f"最多3個一致で同じ口にボーナスなし {near}回（上記の内数）",
        "本数字は重複を除いて集計。各口は1〜5口目の本数字一致数。抽選後の分析です。",
        *(detail for _, _, detail in details),
    ]


def exclusion_choices(past):
    """Use only the preceding 104 draws, breaking ties by ascending number."""
    if len(past) != 104:
        raise ValueError("104 prior draws required")
    short = Counter(n for draw in past[-26:] for n in draw)
    long = Counter(n for draw in past for n in draw)
    last = {n: i for i, draw in enumerate(past) for n in draw}
    return {
        name: set(sorted(range(1, 38), key=score)[:2])
        for name, score in [
            ("直近26回の低頻度", lambda n: short[n]),
            ("直近104回の低頻度", lambda n: long[n]),
            ("未出期間が長い順", lambda n: last.get(n, -1)),
        ]
    }


def exclusion_summary(issued, history):
    """Compare published disjoint portfolios and retrospective rules on identical dates."""
    universe = set(range(1, 38))
    draws = {}
    for row in history:
        t = rno(row.get("回別", ""))
        numbers = nums(row.get("本数字", ""))
        if t is None or t in draws or len(numbers) != 7 or len(set(numbers) & universe) != 7:
            return ["【除外2数字の検証】抽選履歴の重複または不正のため集計保留"]
        draws[t] = set(numbers)

    def stats(label, values):
        return (f"{label} {values.count(0)}/{len(values)}（{values.count(0)/len(values):.2%}）"
                f"・本数字を1個除外 {values.count(1)}回・2個除外 {values.count(2)}回")

    actual = {}
    details = []
    for t, rows in sorted(issued.items(), reverse=True):
        tickets = [nums(r.get("predicted_numbers", "")) for r in rows]
        pool = set().union(*tickets)
        if len(tickets) != 5 or any(len(x) != 7 for x in tickets) or len(pool & universe) != 35:
            continue
        if t not in draws or any(sorted(nums(r.get("actual_main_numbers", ""))) != sorted(draws[t])
                                 for r in rows):
            return ["【除外2数字の検証】正式照合と抽選履歴の不一致のため集計保留"]
        pair = universe - pool
        missed = pair & draws[t]
        actual[t] = len(missed)
        details.append(f"第{t}回 除外 {fmt(pair)}・うち本数字 {fmt(missed) or 'なし'}")

    lines = ["【除外2数字の検証】成功は本数字を1個も除外しなかった回（当選率とは別指標）",
             f"無作為に2個選ぶ場合の成功率 {30*29/(37*36):.2%}（ボーナス対象外）",
             f"旧方式を含む正式5口で35数字を使用した回のみ。対象外 {len(issued)-len(actual)}回"]
    if actual:
        lines.append(stats("正式発行", list(actual.values())))

    scores = {}
    for t, main in sorted(draws.items()):
        past = [draws.get(i) for i in range(t - 104, t)]
        if None in past:
            continue
        for label, pair in exclusion_choices(past).items():
            scores.setdefault(label, {})[t] = len(pair & main)
    if scores:
        rounds = sorted(next(iter(scores.values())))
        common = sorted(actual.keys() & set(rounds))
        lines.append(f"過去検証 第{rounds[0]}〜{rounds[-1]}回（直前104回が揃う回のみ、同順位は小さい数字優先）")
        lines.extend(stats(label, list(values.values())) for label, values in scores.items())
        if common:
            lines.append("正式発行と同じ回だけで比較（研究用・本番への自動採用なし）")
            lines.append(stats("正式発行", [actual[t] for t in common]))
            for label, values in scores.items():
                better = sum(values[t] == 0 < actual[t] for t in common)
                worse = sum(actual[t] == 0 < values[t] for t in common)
                lines.append(stats(label, [values[t] for t in common])
                             + f"・研究のみ成功 {better}回・正式のみ成功 {worse}回")
    else:
        lines.append("過去検証に必要な連続104回分の履歴が不足")
    return lines + details


def render_results(
    preds:Path,actuals:Path,recon_rows:List[Dict[str,str]],corrections:Optional[Path]=None,
    history=None, *, loto_csv=None
)->str:
    ps=active_prediction_rows(preds,corrections)
    by_t={}
    rec_by={}
    complete_draws=[]
    issued={}
    losses=[]
    excluded=0
    for p in ps:
        by_t.setdefault(rno(p.get("target_round","")),[]).append(p)
    for r in recon_rows:
        key=(rno(r.get("target_round","")),r.get("ticket",""),r.get("prediction_id",""))
        rec_by[key]=r if key not in rec_by else None
    total_cost=0
    total_win=0
    unknown=False
    wins=0
    lines=["LOTO7 予測・当選照合 累積レポート",f"更新日時(JST): {now_jst()}","="*80,""]
    for t in sorted([x for x in by_t if x is not None],reverse=True):
        rr=sorted(by_t[t],key=lambda r:int(r.get("ticket") or 999))
        lines += [f"[第{t}回]",f"予測基準: {rr[0].get('base_round','')} / {rr[0].get('base_draw_date','')}","-"*80]
        grades=[]
        matched=[]
        result_ids=set()
        for p in rr:
            r=rec_by.get((t,p.get("ticket",""),p.get("prediction_id","")))
            if not r:
                lines.append(f"予測{p.get('ticket')}: {p.get('predicted_numbers')} | 判定待ち")
                continue
            matched.append(r)
            grades.append(r.get("grade",""))
            result_ids.add(r.get("result_id",""))
            total_cost+=300
            val=money(r.get("prize_amount",""))
            if val is None:
                unknown=True
            else:
                total_win+=val
            if r.get("grade")!="はずれ":
                wins+=1
            lines.append(
                f"予測{p.get('ticket')}: {p.get('predicted_numbers')} | "
                f"本{r.get('main_hits')} B{r.get('bonus_hits')} | {r.get('grade')} | {r.get('prize_amount')}"
            )
        if (len(rr)==len(grades)==5 and {p.get("ticket") for p in rr}==set("12345")
                and len(result_ids)==1 and "" not in result_ids
                and all(g=="はずれ" or re.fullmatch("[1-6]等",g) for g in grades)):
            complete_draws.append(grades)
            issued[t]=matched
            if grades == ["はずれ"] * 5:
                losses.append(matched)
        else:
            excluded+=1
        lines.append("")
    lines[4:4]=grade_summary(complete_draws,excluded)+[""]+loss_summary(losses)+[""]
    if history is not None:
        from production_exclusion import project, report_lines
        panel = project(preds.parent, loto_csv or preds.parent.parent / "loto7.csv")
        lines.extend(report_lines(panel) + [""])
        lines.extend(exclusion_summary(issued, history) + [""])
        from research.layout_swap_replay import official_report
        lines.extend(official_report(issued, history) + [""])
    roi=(total_win/total_cost*100) if total_cost else 0.0
    lines += [
        "="*80,f"照合済み購入額: {total_cost:,}円",f"確認済み当選額: {total_win:,}円",
        f"差引: {total_win-total_cost:,}円",
        f"回収率: {roi:.2f}%" if not unknown else f"回収率(確認済み分): {roi:.2f}%",
        f"当選口数: {wins}","",
        "※ predictions.csv / actual_results.csv はappend-only、prediction_corrections.csvは無効化イベント台帳です。"
    ]
    return "\n".join(lines)+"\n"


def refresh(loto_csv: Path, out: Path) -> None:
    """Consume the same completed reconciliation as audit_ledger.main."""
    preds = out / "predictions.csv"
    actuals = out / "actual_results.csv"
    recon = out / "reconciliation.csv"
    for source in (loto_csv, actuals, recon):
        if not source.is_file():
            raise FileNotFoundError(source)
    history = read_csv(loto_csv)
    if not history:
        raise ValueError("missing draw history")
    report = render_results(preds, actuals, read_csv(recon), out / "prediction_corrections.csv",
                            history=history, loto_csv=loto_csv)
    target = out / "prediction_results.txt"
    with NamedTemporaryFile(mode="w", dir=out, encoding="utf-8", delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(report)
            stream.close()
            tmp.replace(target)
        finally:
            tmp.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--loto-csv", type=Path, default=Path("loto7.csv"))
    parser.add_argument("--out-dir", type=Path, default=Path("loto7_agent_output"))
    args = parser.parse_args()
    refresh(args.loto_csv, args.out_dir)
