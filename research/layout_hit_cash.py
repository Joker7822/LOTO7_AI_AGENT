"""Walk-forward study of five-ticket wins and public payouts, through draw 708 only."""
from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from itertools import islice
from pathlib import Path
import sys

import numpy as np

from audit_ledger import grade_ticket, money, nums, read_csv
from balanced_uniform_portfolio import validate_portfolio
from production_roi_cash35_v2 import training_arrays_from_canonical_rows
from research import multi_swap_study as swaps
from research.roi_cash_agent_v2 import CashAgentConfig, _public_cash
from roi_first_governance import ROUND_COST_YEN as COST
from roi_operational_risk import _cashflow_diagnostics, _paired_block_resampling

START, LAST = 125, 708
CAP = CashAgentConfig().payout_cap_yen  # Applied per five-ticket draw for learning only.
LABELS = ("案A", "5等以上・最大1個", "5等以上・最大2個", "当落のみ・最大1個",
          "払戻のみ・最大1個", "当落と払戻・最大1個", "当落と払戻・最大2個")
# Sort the original five tickets once. Each row is a complete rearrangement of 35 seats.
_TEMPLATE = np.arange(35).reshape(5, 7).tolist()
SEATS = np.asarray([swaps.apply_move(_TEMPLATE, i) for i in range(len(swaps.MOVES))],
                   dtype=np.intp).reshape(-1, 7)


def layout_cash(base, main, bonus, payouts):
    """Sum all five awards. Unknown amounts for an attained grade block the study."""
    validate_portfolio(base)
    if main.shape != (37,) or bonus.shape != (37,) or payouts.shape != (7,):
        raise ValueError("expected one complete draw")
    labels = (np.sort(base, axis=1).ravel()-1)[SEATS]
    h, b = (v[labels].sum(axis=1)[:, None] for v in (main, bonus))
    values = _public_cash(h, b, payouts[None, :], np.inf)
    if not np.isfinite(values).all() or not np.equal(values, np.floor(values)).all():
        raise ValueError("unavailable or invalid public award for an attained grade")
    return values.astype(np.int64).reshape(-1, 5).sum(axis=1)


def cash_update(x, amounts):
    # Center within a draw so every draw has total weight one, regardless of the pool size.
    target = np.minimum(amounts, CAP) / COST
    return x.T @ (target - target.mean()) / len(x)


class HitCashFit:
    def __init__(self):
        self.grade = swaps.RollingFit()
        self.cash_rhs = np.zeros(6)

    def choose(self, past):
        full, x, single = self.grade.choose(past)
        if self.grade.n < swaps.MIN_TRAIN:
            return (0,)*len(LABELS), x
        # Same design, regularization and training observations as the 5th-prize controls.
        # One unit of hit credit and one recovered five-ticket cost have identical weight.
        weights = np.linalg.solve(self.grade.gram, self.cash_rhs)
        cash = x @ weights
        hit = x @ np.linalg.solve(self.grade.gram, self.grade.rhs[:, 0])
        if not np.isfinite(cash).all() or not np.isfinite(hit).all():
            raise ValueError("invalid learned scores")
        joint = np.round((hit + cash) / 2, 12)
        end = swaps.SINGLE_END
        return (0, single[1], full[swaps.FOCUS], single[0],
                int(np.round(cash[:end], 12).argmax()), int(joint[:end].argmax()),
                int(joint.argmax())), x

    def learn(self, x, levels, amounts):
        if (amounts.shape != (len(swaps.MOVES),) or levels.shape != amounts.shape
                or not np.isfinite(amounts).all() or (amounts < 0).any()
                or not np.array_equal(amounts > 0, levels > 0)):
            raise ValueError("inconsistent grade and payout")
        self.grade.learn(x, levels)
        self.cash_rhs += cash_update(x, amounts)


@dataclass(frozen=True)
class Trial:
    draw: int
    day: str
    choices: tuple[int, ...]
    amounts: tuple[int, ...]
    awards: tuple[tuple[tuple[str, int], ...], ...]  # (grade, yen) for each winning ticket.


def _check_tickets(layout, actual, amount):
    main, bonus = nums(actual["本数字"]), nums(actual["ボーナス数字"])
    grades = [grade_ticket(t, main, bonus)[2] for t in layout]
    awards = [money(actual[g+"当選金額"]) for g in grades if g != "はずれ"]
    if None in awards or sum(awards) != amount:
        raise ValueError("individual ticket payout disagrees with layout total")
    return tuple(zip((g for g in grades if g != "はずれ"), awards, strict=True))


def replay(history):
    rows = list(islice(history, LAST))
    if len(rows) < START:
        raise ValueError("not enough historical data")
    main, bonus, cash = training_arrays_from_canonical_rows(rows)
    fit = HitCashFit()
    trials = []
    for t, _, layouts in swaps.prepared_layouts(rows):
        if t != START + len(trials) or t > len(rows):
            raise ValueError("out-of-order draw")
        i, base = t-1, layouts["bonus"]
        prior = slice(i-swaps.WINDOW, i)
        choices, x = fit.choose(swaps.levels(base, main[prior], bonus[prior]))
        # Draw t, including all its payouts, is first observed after the decision.
        observed = swaps.levels(base, main[i:i+1], bonus[i:i+1])[:, 0]
        amounts = layout_cash(base, main[i], bonus[i], cash[i])
        wins = {k: _check_tickets(swaps.apply_move(base, k), rows[i], int(amounts[k]))
                for k in set(choices)}
        trials.append(Trial(t, rows[i]["抽せん日"], choices, tuple(int(amounts[k]) for k in choices),
                            tuple(wins[k] for k in choices)))
        fit.learn(x, observed, amounts)
    if len(trials) != len(rows)-START+1:
        raise ValueError("missing draws")
    return trials


def paired(base, other):
    """Pair the same draw in both arms, including when both win different prizes."""
    if len(base) != len(other) or not base:
        raise ValueError("paired payouts required")
    pairs = list(zip(base, other))
    diff = [b-a for a, b in pairs]
    return {
        "gained": sum(a == 0 < b for a, b in pairs),
        "lost": sum(b == 0 < a for a, b in pairs),
        "new_yen": sum(b for a, b in pairs if not a),
        "lost_yen": sum(a for a, b in pairs if not b),
        "both_yen": sum(b-a for a, b in pairs if a and b),
        "delta": sum(diff),
        "best_index": diff.index(max(diff)), "worst_index": diff.index(min(diff)),
        "without_best": sum(diff)-max(diff), "without_worst": sum(diff)-min(diff),
    }


def _complete(trials):
    if ([t.draw for t in trials] != list(range(START, LAST+1))
            or any(len(t.amounts) != len(LABELS) for t in trials)):
        raise ValueError("full fixed period and all comparisons required")


def export_csv(trials, stream):
    _complete(trials)
    out = csv.writer(stream, lineterminator="\n")
    out.writerow(["回別", "抽せん日", "方式", "配置ID", "比較費用", "当せん口数", "等級", "参考払戻額", "参考収支"])
    for t in trials:
        for j, label in enumerate(LABELS):
            grades = [g for g, _ in t.awards[j]]
            out.writerow([t.draw, t.day, label, t.choices[j], COST, len(grades),
                          "・".join(grades), t.amounts[j], t.amounts[j]-COST])


def report(trials):
    _complete(trials)
    n, cost = len(trials), len(trials)*COST
    values = [[t.amounts[j] for t in trials] for j in range(len(LABELS))]
    base = values[0]
    comparisons = [paired(base, amounts) for amounts in values]
    lines = [
        "# 5口の当せん回数と払戻額の比較", "",
        f"2026年12月30日集計。第{START}〜{LAST}回（{trials[0].day}〜{trials[-1].day}）の{n}回を再現しました。"
        f"全方式とも毎回、案Aと同じ35数字を重複なく5口に配り、比較費用を1回{COST:,}円、計{cost:,}円とします。"
        "第709回以降の結果は一切含めません。", "",
        "1口以上当たればその回を1回と数え、払戻額は当たった全口を合計します。"
        "回収率は参考払戻額を比較費用で割った値です。"
        "[各回の公表額](../loto7.csv)をそのまま当てはめた仮想集計です。実際の購入や受取は確認していません。"
        "[公式の説明](https://www.takarakuji-official.jp/brand/suji/lineup-loto7/)では払戻額は発売額と当せん口数で変わります。", "",
        "## 同じ費用での比較", "",
        "「5等以上」は学習目標です。全方式の当せん回数には6等も含めます。"
        "「最大1個」「最大2個」は、選んだ2口の間でそれぞれ交換できる数字の上限です。", "",
        "| 方式 | 当せん回数 | 当せん率 | 当せん口数 | 黒字回数 | 参考払戻額 | 回収率 | 参考収支 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for j, amounts in enumerate(values):
        hits = sum(a > 0 for a in amounts)
        tickets = sum(len(t.awards[j]) for t in trials)
        lines.append(f"| {LABELS[j]} | {hits} | {hits/n:.2%} | {tickets} | {sum(a>COST for a in amounts)} "
                     f"| {sum(amounts):,}円 | {sum(amounts)/cost:.2%} | {sum(amounts)-cost:+,}円 |")
    one, joint = values[1], values[5]
    lines += [
        "", f"5等以上・最大1個では、当せんした{sum(a>0 for a in one)}回のうち"
        f"{sum(a>COST for a in one)}回が黒字、{one.count(COST)}回が収支ゼロ、"
        f"{sum(0<a<COST for a in one)}回は当たっても赤字でした。", "",
        f"当落と払戻・最大1個は案A比で当せん回数が{sum(a>0 for a in joint)-sum(a>0 for a in base):+d}回、"
        f"参考払戻額が{sum(joint)-sum(base):+,}円でした。"
        "この過去比較から将来の改善は確認できません。本番と第710〜734回の事前登録は維持します。", "",
        "## 払戻差の内訳", "",
        "案Aとの差を、新たに当たった回、案Aだけが当たった回、両方が当たった回に分けました。", "",
        "| 方式 | 新規当せん | 当せん喪失 | 新規の払戻 | 失った払戻 | 両方当せん時の差 | 合計差 |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for j, c in enumerate(comparisons[1:], 1):
        lines.append(f"| {LABELS[j]} | {c['gained']} | {c['lost']} | {c['new_yen']:+,}円 "
                     f"| {-c['lost_yen']:+,}円 | {c['both_yen']:+,}円 | {c['delta']:+,}円 |")
    lines += [
        "", "### 等級別の当せん口数と参考払戻額", "",
        "| 方式 | 6等 | 5等 | 4等 | 3等以上 |", "|---|---:|---:|---:|---:|",
    ]
    for j, name in enumerate(LABELS):
        awards = [a for t in trials for a in t.awards[j]]
        cells = []
        for group in (("6等",), ("5等",), ("4等",), ("3等", "2等", "1等")):
            paid = [amount for grade, amount in awards if grade in group]
            cells.append(f"{len(paid)}口・{sum(paid):,}円")
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    def fourth_prize_yen(j):
        return sum(amount for t in trials for grade, amount in t.awards[j] if grade == "4等")

    fourth_diff = fourth_prize_yen(5) - fourth_prize_yen(0)
    lines += [
        "", f"当落と払戻・最大1個は案Aに比べ、4等の払戻額が{fourth_diff:+,}円、"
        f"それ以外の等級の合計は{comparisons[5]['delta']-fourth_diff:+,}円でした。", "",
        "## 特定の1回にどれだけ左右されるか", "",
        "最大払戻を除く回収率は各方式の最高額1回をゼロにし、比較費用は全期間分のままです。"
        "差額の検証では、案Aとの差が最も大きい回か最も小さい回を両方式から同時に除きます。", "",
        "| 方式 | 最大払戻 | 最大払戻を除く回収率 | 最大のプラス差を除く差額 | 最大のマイナス差を除く差額 | 回収率差の再標本化範囲 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for j, amounts in enumerate(values):
        risk = _cashflow_diagnostics(amounts)
        row = (f"| {LABELS[j]} | {max(amounts):,}円 | {risk['roi_without_largest_draw_payout']:.2%} |")
        if not j:
            lines.append(row + " — | — | — |")
            continue
        c = comparisons[j]
        lo, hi = _paired_block_resampling(amounts, base)["central_95_percent_resampling_interval"]["roi_delta"]
        lines.append(row + f" {c['without_best']:+,}円 | {c['without_worst']:+,}円 | "
                     f"{100*lo:+.2f}〜{100*hi:+.2f}ポイント |")
    best, worst = comparisons[1]["best_index"], comparisons[5]["worst_index"]
    lines += [
        "", f"5等以上・最大1個の最大のプラス差は第{trials[best].draw}回（{trials[best].day}）の"
        f"{one[best]-base[best]:+,}円でした。"
        f"当落と払戻・最大1個の最大のマイナス差は第{trials[worst].draw}回（{trials[worst].day}）の"
        f"{joint[worst]-base[worst]:+,}円でした。", "",
        "[既存の再標本化手順](../roi_operational_risk.py)で両方式に同じ連続4回のまとまりを使い、"
        "末尾と先頭をつないで2,048回の再抽出を行いました。表は回収率差の中央95%です。"
        "同じ履歴で複数方式を検討した影響や再学習の不確実性は含まず、将来の予測区間には使えません。", "",
        "## 時期別の当せん回数と参考払戻額", "",
        "直近104回は後半に含まれます。全方式で同じ回を集計しました。", "",
        "| 方式 | 第125〜416回 | 第417〜708回 | 直近104回（第605〜708回） |", "|---|---:|---:|---:|",
    ]
    for j, amounts in enumerate(values):
        cells = [f"{sum(a>0 for a in part)}回・{sum(part):,}円"
                 for part in (amounts[:n//2], amounts[n//2:], amounts[-104:])]
        lines.append(f"| {LABELS[j]} | " + " | ".join(cells) + " |")
    lines += [
        "", f"5等以上・最大1個の案Aに対する払戻差は、前半が{sum(one[:n//2])-sum(base[:n//2]):+,}円、"
        f"後半が{sum(one[n//2:])-sum(base[n//2:]):+,}円、直近104回が{sum(one[-104:])-sum(base[-104:]):+,}円でした。", "",
        "## 学習と再現方法", "",
        "- [前回の配置研究](multi_swap_study.md)と共通の4,901通りを学習に使います。"
        "無変更も候補に含め、最大1個の場合は選択肢だけを491通りに制限します。",
        "- 各回の直前26回と104回で6等以上、5等以上、4等以上に届いた回数を候補間で標準化します。"
        "過去の各回に重み1を与え、候補間で中心化した目的変数をリッジ回帰で学習します。"
        "第125〜150回は案Aを維持し、第151回から直前までの係数で選択します。",
        f"- 当落は1口でも当たれば1、外れれば0です。払戻は5口合計を学習時に限って{CAP:,}円で打ち切り、"
        f"{COST:,}円で割ります。上限は[既存の払戻モデル](roi_cash_agent_v2.py)の設定値を採用しました。"
        "併用方式は両スコアの単純平均です。配分の最適化はしていません。",
        "- 配置を決めてから当該回の数字と払戻額を採点し、次の回の学習に加えます。"
        "各候補が当たった等級の公表額を確認し、不明な場合は集計を停止します。"
        "選択した各口は[台帳の等級判定](../audit_ledger.py)でも照合します。",
        "- リポジトリ直下で `python -m research.layout_hit_cash` を実行するとこの表を、"
        "`python -m research.layout_hit_cash --csv` で各回の明細を標準出力に生成します。"
        "[再現コード](layout_hit_cash.py)は本番と将来検証の台帳を更新しません。",
    ]
    return "\n".join(lines)+"\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", action="store_true", help="emit one row per draw and model")
    args = parser.parse_args()
    results = replay(read_csv(Path("loto7.csv")))
    if args.csv:
        export_csv(results, sys.stdout)
    else:
        print(report(results), end="")
