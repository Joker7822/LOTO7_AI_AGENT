"""Historical Loto 7 coverage comparison. No next draw or writes to production."""
from __future__ import annotations

import argparse
import csv
from collections import Counter
from dataclasses import dataclass
from itertools import islice
from math import fsum
from pathlib import Path
import sys

from audit_ledger import grade_ticket, nums, read_csv
from balanced_uniform_portfolio import validate_portfolio
from production_roi_cash35_v2 import training_arrays_from_canonical_rows
from research.bonus_pair_replay import prepared_layouts
from research.overlap_probability import ARMS, BITS, OUTCOMES, conditional, exact, repeats, roles
from roi_first_governance import ROUND_COST_YEN as COST

START, LAST = 125, 708
LABELS = {"base": "案A", "pairs": "2口ずつ共有", "shared": "少数に集中"}


def make_layout(base, ranking, arm):
    """Keep the first n ranked labels from Plan A and share the highest ranked ones."""
    validate_portfolio(base)
    if sorted(ranking) != list(range(1, 38)):
        raise ValueError("expected a complete ranking")
    groups = list(repeats(arm))
    owner = {x: i for i, ticket in enumerate(base) for x in ticket}
    selected = [x for x in ranking if x in owner][:arm[1]]
    result = [[] for _ in BITS]
    shared = len(groups)
    for x in selected[:shared]:
        # Prefer a shared role containing the original seat. No search using results.
        index = next((k for k, g in enumerate(groups) if g & BITS[owner[x]]), 0)
        group = groups.pop(index)
        for i, bit in enumerate(BITS):
            if group & bit:
                result[i].append(x)
    displaced = []
    for x in selected[shared:]:
        seat = result[owner[x]]
        (seat if len(seat) < 7 else displaced).append(x)
    for x in displaced:
        next(ticket for ticket in result if len(ticket) < 7).append(x)

    layout = tuple(tuple(sorted(ticket)) for ticket in result)
    masks = tuple(sorted(sum(bit for bit, t in zip(BITS, layout) if x in t) for x in owner))
    if (masks != roles(arm) or len(set(layout)) != 5 or any(len(set(t)) != 7 for t in layout)
            or set().union(*layout) != set(selected)):
        raise ValueError("layout does not match its probability model")
    return layout


@dataclass(frozen=True)
class Result:
    grades: tuple[int, ...]
    payout: int

    @property
    def best(self):
        return min(self.grades, default=7)


@dataclass(frozen=True)
class Round:
    draw: int
    day: str
    retained: tuple[int, int]
    results: tuple[Result, ...]


def score(layout, main, bonus, payouts):
    grades = []
    total = 0
    for ticket in layout:
        grade = grade_ticket(ticket, main, bonus)[2]
        if grade != "はずれ":
            g = int(grade[0])
            amount = payouts[7-g]
            if not amount > 0 or int(amount) != amount:
                raise ValueError("missing public amount for a winning ticket")
            grades.append(g)
            total += int(amount)
    return Result(tuple(grades), total)


def replay(history):
    rows = list(islice(history, LAST))
    if len(rows) < START:
        raise ValueError("insufficient historical draws")
    _, _, payouts = training_arrays_from_canonical_rows(rows)
    trials = []
    for draw, ranking, baskets in prepared_layouts(rows):
        if draw != START+len(trials) or draw > len(rows):
            raise ValueError("nonsequential replay")
        base = baskets["bonus"]
        layouts = [make_layout(base, ranking, arm) for arm in ARMS]
        if layouts[0] != tuple(tuple(sorted(t)) for t in base):
            raise ValueError("Plan A baseline changed")
        # No current outcome or prize enters the selection of these nine portfolios.
        actual = rows[draw-1]
        main, bonus = nums(actual["本数字"]), nums(actual["ボーナス数字"])
        pool = set().union(*base)
        retained = len(pool.intersection(main)), len(pool.intersection(bonus))
        results = tuple(score(layout, main, bonus, payouts[draw-1]) for layout in layouts)
        trials.append(Round(draw, actual["抽せん日"], retained, results))
    if len(trials) != len(rows)-START+1:
        raise ValueError("incomplete replay")
    return trials


def _check(trials):
    if ([t.draw for t in trials] != list(range(START, LAST+1))
            or any(len(t.results) != len(ARMS) for t in trials)):
        raise ValueError("full paired history required")


def export_csv(trials, stream):
    _check(trials)
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["回別", "抽せん日", "方式", "使用数字数", "案Aに含む本数字数", "案Aに含むボーナス数",
                     "当せん口数", "当せん等級", "比較費用", "参考払戻額", "参考収支"])
    for t in trials:
        for (mode, n), r in zip(ARMS, t.results, strict=True):
            writer.writerow([t.draw, t.day, LABELS[mode], n, *t.retained, len(r.grades),
                             "・".join(f"{g}等" for g in r.grades), COST, r.payout, r.payout-COST])


def fair_table():
    lines = [
        "## 公平な抽せんでの理論確率", "",
        "「1口以上」「2口以上」は6等以上に届く口数です。等級別の列はその等級以上に1口でも当たる確率です。", "",
        "| 方式 | 使用数字数 | 1口以上 | 2口以上 | 5等以上 | 4等以上 | 3等以上 |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for arm in ARMS:
        a = exact(arm)
        p = (a.any_win, a.multiple, a.upper[4], a.upper[3], a.upper[2])
        lines.append(f"| {LABELS[arm[0]]} | {arm[1]} | " + " | ".join(f"{x/OUTCOMES:.5%}" for x in p) + " |")
    a = exact(ARMS[0])
    lines += [
        "", f"1配置あたりの本数字・ボーナス数字の組合せは{OUTCOMES:,}通りです。"
        f"9配置とも1等は{a.upper[0]/OUTCOMES:.8%}、2等以上は{a.upper[1]/OUTCOMES:.8%}、"
        f"1回あたりの当せん口数の期待値は{sum(i*k for i,k in enumerate(a.winners))/OUTCOMES:.6f}口でした。",
    ]
    return "\n".join(lines)


def tables(trials):
    _check(trials)
    n, cost = len(trials), len(trials)*COST
    cases = Counter(t.retained for t in trials)
    arms = [[t.results[j] for t in trials] for j in range(len(ARMS))]
    lines = [
        fair_table(), "", "## 過去の当せん回数と参考払戻額", "",
        f"第{START}〜{LAST}回（{trials[0].day}〜{trials[-1].day}）の{n}回を再現しました。"
        f"各方式の比較費用は1回{COST:,}円、合計{cost:,}円です。"
        "すべての当せん口の公表額を合計し、比較費用で割った値を回収率としています。", "",
        "| 方式 | 使用数字数 | 1口以上 | 2口以上 | 5等以上 | 4等以上 | 延べ当せん口数 | 参考払戻額 | 回収率 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for (mode, size), data in zip(ARMS, arms, strict=True):
        total = sum(r.payout for r in data)
        lines.append(f"| {LABELS[mode]} | {size} | {sum(r.best<=6 for r in data)} | "
                     f"{sum(len(r.grades)>=2 for r in data)} | {sum(r.best<=5 for r in data)} | "
                     f"{sum(r.best<=4 for r in data)} | {sum(len(r.grades) for r in data)} | "
                     f"{total:,}円 | {total/cost:.2%} |")
    lines += [
        "", "## 案Aとの比較と直近の成績", "",
        "新規は変更後だけが当たった回数、喪失は案Aだけが当たった回数です。"
        "黒字は払戻額が5口分の費用を超えた回です。直近104回は第605〜708回を指します。", "",
        "| 方式 | 使用数字数 | 新規 | 喪失 | 案Aとの払戻差 | 黒字回数 | 参考収支 | 直近104回の当せん | 直近の参考払戻額 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for (mode, size), data in zip(ARMS, arms, strict=True):
        gained = sum(r.best<=6<b.best for r, b in zip(data, arms[0]))
        lost = sum(b.best<=6<r.best for r, b in zip(data, arms[0]))
        delta = sum(r.payout-b.payout for r, b in zip(data, arms[0]))
        lines.append(f"| {LABELS[mode]} | {size} | {gained} | {lost} | {delta:+,}円 | "
                     f"{sum(r.payout>COST for r in data)} | {sum(r.payout for r in data)-cost:+,}円 | "
                     f"{sum(r.best<=6 for r in data[-104:])} | {sum(r.payout for r in data[-104:]):,}円 |")
    lines += [
        "", "## 案Aの35数字を各回で無作為に割り振った場合", "",
        "各回の案Aに含まれる本数字とボーナス数字の個数を固定し、35数字を共有・単独・未使用の位置に"
        "等確率で割り振った場合の期待回数を計算しました。抽せん後の比較用で、配置の選択に使っていません。"
        "「再現」との差には、数字の順位や配置手順に加えて偶然の変動も含まれます。", "",
        "| 方式 | 使用数字数 | 1口以上・期待 | 1口以上・再現 | 2口以上・期待 | 2口以上・再現 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for arm, data in zip(ARMS, arms, strict=True):
        terms = [(freq, conditional(arm, *key)) for key, freq in cases.items()]
        wins = fsum(freq*c.any_win/c.total for freq, c in terms)
        multiple = fsum(freq*c.multiple/c.total for freq, c in terms)
        lines.append(f"| {LABELS[arm[0]]} | {arm[1]} | {wins:.2f} | {sum(r.best<=6 for r in data)} "
                     f"| {multiple:.2f} | {sum(len(r.grades)>=2 for r in data)} |")
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--csv", action="store_true", help="per-draw historical results")
    modes.add_argument("--theory", action="store_true", help="exact probabilities without a replay")
    modes.add_argument("--verify", action="store_true", help="check the published historical tables")
    args = parser.parse_args()
    if args.theory:
        print(fair_table())
    else:
        trials = replay(read_csv(Path("loto7.csv")))
        if args.csv:
            export_csv(trials, sys.stdout)
        elif args.verify:
            content = Path(__file__).with_suffix(".md").read_text(encoding="utf-8")
            if f"<!-- tables:start -->\n{tables(trials)}\n<!-- tables:end -->" not in content:
                raise SystemExit("published overlap tables differ from replay")
            print("Verified all nine layouts and 584 draws")
        else:
            print(tables(trials))
