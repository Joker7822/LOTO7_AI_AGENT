"""Retrospective only. Compare two-number omissions using the very same v4 seats."""
from __future__ import annotations

from dataclasses import dataclass
from itertools import islice
from pathlib import Path

import numpy as np

from audit_ledger import nums, read_csv
from bonus_pair_comparison import score
from prediction_report import exclusion_choices
from production_pair_evidence import FIRST_TARGET
import production_pair_ridge as ridge
from production_roi_cash35_v2 import training_arrays_from_canonical_rows
from research.bonus_pair_replay import prepared_layouts

PAIRS = tuple((int(a)+1, int(b)+1) for a, b in zip(ridge.LEFT, ridge.RIGHT, strict=True))
UNIVERSE = frozenset(range(1, 38))
START = ridge.WARMUP + 1
LAST = FIRST_TARGET - 1
SEED_DRAWS = ridge.WARMUP - ridge.LOOKBACK
PLAN = "案A"
DIRECT = "固定5口の当せんを学習"
PREVIOUS = "従来の除外モデル"
BASE = "交換前の5口"


@dataclass(frozen=True)
class Outcome:
    pair: tuple[int, int]
    avoided: bool
    won: int
    fifth: int
    fourth: int


@dataclass(frozen=True)
class Trial:
    draw: int
    results: dict[str, Outcome]
    winning_pairs: int


def omitted(tickets):
    return tuple(sorted(UNIVERSE.difference(*tickets)))


class DirectRidge:
    """Same features and penalty as Plan A, learning the realized fixed-seat win."""
    def __init__(self):
        self.n = 0
        self.gram = ridge.PENALTY * np.eye(len(ridge.FEATURES))
        self.rhs = np.zeros(len(ridge.FEATURES))

    def choose(self, design, fallback):
        if self.n < SEED_DRAWS:
            return fallback
        scores = np.round(design @ np.linalg.solve(self.gram, self.rhs), 12)
        if not np.isfinite(scores).all():
            raise ValueError("invalid exclusion scores")
        # Favor the unchanged Plan A on a tie, then lexicographic order.
        best = int(scores.argmax())
        return fallback if scores[PAIRS.index(fallback)] == scores[best] else PAIRS[best]

    def observe(self, design, labels):
        # All 666 outcomes belong to ONE draw. Within-draw centering removes
        # the common win rate. A draw with constant labels has no directional vote.
        y = np.asarray(labels, dtype=float)
        if (y.shape != (len(PAIRS),) or design.shape != (len(PAIRS), len(ridge.FEATURES))
                or not np.isin(y, [0, 1]).all()):
            raise ValueError("incomplete fixed-seat evaluation")
        self.gram += design.T @ design / len(y)
        self.rhs += design.T @ (y - y.mean()) / len(y)
        self.n += 1


def evaluate(order, baskets, choices, actual):
    """Only called after the current draw's choices have been made."""
    hits = nums(actual["本数字"])
    extras = nums(actual["ボーナス数字"])
    selected = set(choices.values())
    graded, labels = {}, []
    baseline = {}
    for tickets in baskets.values():
        pair = omitted(tickets)
        if pair not in selected:
            raise ValueError("missing paired control")
        seats = list(map(tuple, tickets))
        if baseline.setdefault(pair, seats) != seats:
            raise ValueError("same pair has different seats")
    for pair in PAIRS:
        seats = ridge.fixed_tickets(order, pair, baskets["base"])[0]
        if pair in baseline and baseline[pair] != seats:
            raise ValueError("reconstructed seats disagree with paired replay")
        result = score(seats, hits, extras, actual)
        labels.append(result["won"])
        if pair in selected:
            graded[pair] = Outcome(pair, set(pair).isdisjoint(hits), result["won"],
                                   result["ge4"], result["ge5"])
    if set(graded) != selected:
        raise ValueError("missing selected exclusion")
    return {name: graded[pair] for name, pair in choices.items()}, labels


def replay(history):
    """Use only the completed pre-issuance window, even on newer CSVs."""
    rows = list(islice(history, LAST))
    if len(rows) < START:
        raise ValueError("insufficient completed history")
    main, bonus, _ = training_arrays_from_canonical_rows(rows)
    draws = [set(nums(row["本数字"])) for row in rows]
    model, trials = DirectRidge(), []
    for t, order, baskets in prepared_layouts(rows):
        if t != START + len(trials) or t > len(rows):
            raise ValueError("nonsequential fixed-seat replay")
        i = t - 1
        design = ridge.features(main[:i], bonus[:i])
        current = omitted(baskets["bonus"])
        controls = exclusion_choices(draws[i-ridge.LOOKBACK:i])
        choices = {PLAN: current, DIRECT: model.choose(design, current),
                   PREVIOUS: omitted(baskets["previous"]), BASE: omitted(baskets["base"]),
                   **{name: tuple(sorted(pair)) for name, pair in controls.items()}}
        results, labels = evaluate(order, baskets, choices, rows[i])
        trials.append(Trial(t, results, sum(labels)))
        model.observe(design, labels)
    if len(trials) != len(rows) - ridge.WARMUP:
        raise ValueError("incomplete historical comparison")
    return trials


def compare(trials, name):
    rows = [t.results[name] for t in trials]
    plan = [t.results[PLAN] for t in trials]
    paired = list(zip(rows, plan, strict=True))
    return dict(avoided=sum(r.avoided for r in rows), wins=sum(r.won for r in rows),
                fifth=sum(r.fifth for r in rows), fourth=sum(r.fourth for r in rows),
                gains=sum(r.won > b.won for r, b in paired),
                losses=sum(r.won < b.won for r, b in paired),
                changed=sum(r.pair != b.pair for r, b in paired))


def report(trials):
    """Render only the complete pre-issuance interval. No selected numbers are published."""
    if [r.draw for r in trials] != list(range(START, LAST+1)):
        raise ValueError("report requires the full pre-issuance history")
    n = len(trials)
    half = n // 2
    m = len(PAIRS)
    original = compare(trials, PLAN)
    losses = n - original["wins"]
    never = sum(t.winning_pairs == 0 for t in trials)
    always = sum(t.winning_pairs == m for t in trials)
    complete = sum(t.results[PLAN].avoided and not t.results[PLAN].won for t in trials)
    expected = sum(t.winning_pairs for t in trials) / m
    if any(not r.results[PLAN].won <= r.winning_pairs <= m-1+r.results[PLAN].won
           for r in trials):
        raise ValueError("inconsistent number of winning pairs")
    lines = [
        "# 除外する2数字の選び方で、5口の当落はどこまで変わるか", "",
        f"第{START}〜{LAST}回（2015年9月4日〜2026年12月18日）の{n}回を再現。"
        "各回の直前までの情報で選び、5口のうち1口でも6等以上が当たればその回を1回と数えます。"
        "第709回以降の正式発行分は集計に含めていません。", "",
        "## 案Aとの比較", "",
        "「本数字を全て残した回」は選んだ35数字に本数字7個が含まれた回です。"
        "獲得は比較方式だけ、喪失は案Aだけが6等以上に当せんした回を示します。", "",
        "| 方式 | 本数字を全て残した回 | 6等以上 | 5等以上 | 4等以上 | 獲得 | 喪失 | 6等以上の差 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name in trials[0].results:
        r = compare(trials, name)
        diff = r["gains"] - r["losses"]
        lines.append(f"| {name} | {r['avoided']} | {r['wins']} | {r['fifth']} | {r['fourth']} "
                     f"| {r['gains']} | {r['losses']} | {diff:+d} |")
    lines += [
        "", "## 除外する2数字だけを変えた場合の限界", "",
        "交換前の各回の5口を固定し、本番の手順で37数字から2数字を除外しました。"
        f"1回につき{m}通り、延べ{m*n:,}通りを全て採点しました。", "",
        f"- 全候補が落選したのは{never}回。案Aの落選{losses}回のうち{never/losses:.1%}です。",
        f"- 全候補が6等以上に当せんしたのは{always}回。",
        f"- 候補で当落が分かれたのは{n-never-always}回。うち案Aは{original['wins']-always}回当せん、"
        f"{losses-never}回落選しました。",
        f"- 案Aが本数字7個を全て残しても、5口全てが落選したのは{complete}回です。",
        f"- 毎回の{m}候補を等確率で選んだ場合、この抽せん履歴と配置に対する当せん回数の期待値は"
        f"{expected:.2f}回です。", "",
        "全候補の照合は抽せん後の分析です。当たる候補があった回に、抽せん前にその候補を選べたとは限りません。"
        "配置の作り直しや別の交換順を使う場合には、この上限は適用されません。", "",
        "## 期間別の6等以上の回数", "",
        f"| 方式 | 前半 第{START}〜{trials[half-1].draw}回 | 後半 第{trials[half].draw}〜{LAST}回 "
        f"| 直近104回 第{LAST-103}〜{LAST}回 | 案Aと除外ペアが違った回（全期間） |",
        "|---|---:|---:|---:|---:|",
    ]
    for name in trials[0].results:
        wins = [compare(part, name)["wins"] for part in (trials[:half], trials[half:], trials[-104:])]
        lines.append(f"| {name} | {wins[0]} | {wins[1]} | {wins[2]} | {compare(trials, name)['changed']} |")
    lines += [
        "", "直近104回は後半の一部です。過去に複数の手法を比較した期間を使っており、"
        "将来の優位性や本番採用を認定する検証には使いません。", "",
        "## 再現方法", "",
        "- [本番の交換手順](../production_pair_ridge.py)に従い、除外する数字と入れ替えが必要な場所だけを変更します。"
        "案A、従来方式、交換前の配置は[既存の再現処理](bonus_pair_replay.py)と照合します。",
        "- 案Aは、残した本数字とボーナスを無作為に配置した場合の当せん確率を学習します。"
        "従来方式は本数字を除外しなかったかを学習します。",
        "- 新しい研究方式は、固定した5口で各候補が当せんしたかを目的変数にしました。"
        "案Aと同じ6特徴量と正則化係数10を使い、各回の666候補の結果からその回の平均との差を学習します。"
        "1回の重みの合計は1です。666候補を独立した666回の抽せんとしては扱いません。",
        f"- 第{START}〜{START+SEED_DRAWS-1}回は案Aを使って学習を開始し、第{START+SEED_DRAWS}回から"
        "直前までの全学習分で推定します。同点は案Aのペア、次に数字の小さい順です。"
        "各回の選択を確定した後で当該回を採点し、次回の学習に加えます。",
        "- 低頻度と未出期間は[同じ集計ルール](../prediction_report.py)を使います。"
        "未出期間は直前104回までを調べ、同順位は小さい数字を優先します。",
        "- [抽せん履歴](../loto7.csv)を使い、リポジトリ直下で "
        "`python -m research.fixed_pair_study` を実行すると、この表を再生成できます。", "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    print(report(replay(read_csv(Path("loto7.csv")))), end="")
