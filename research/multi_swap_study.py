"""Historical five-ticket study. No next draw, publication or production selection."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from itertools import combinations, combinations_with_replacement, islice
from math import comb, factorial, prod
from pathlib import Path

import numpy as np

from audit_ledger import nums, read_csv
from balanced_uniform_portfolio import validate_portfolio
from production_pair_evidence import FIRST_TARGET
from production_pair_ridge import PENALTY, WARMUP
from production_roi_cash35_v2 import training_arrays_from_canonical_rows
from research.bonus_pair_replay import prepared_layouts
from research.layout_swap_replay import WINDOW, outcome

START, LAST = WARMUP + 1, FIRST_TARGET - 1
MIN_TRAIN = 26
LABELS = ("案A", "1個ずつ・6等以上", "最大2個ずつ・6等以上", "最大2個ずつ・5等以上",
          "最大2個ずつ・4等以上", "リッジ・6等以上", "リッジ・5等以上", "リッジ・4等以上")
# 0 = no prize, 1 = grade 6, 2 = grade 5, 3 = grade 4 or higher.
FOCUS = 6  # Post-hoc research comparison, never the official selector.


def _moves():
    # Entry zero is the unchanged layout. First maximum breaks ties by size,
    # ticket indices and then by the numbers in each sorted ticket.
    yield 0, 1, (), ()
    for size in (1, 2):
        for i, j in combinations(range(5), 2):
            for left in combinations(range(7), size):
                for right in combinations(range(7), size):
                    yield i, j, left, right


MOVES = tuple(_moves())
SINGLE_END = 1 + comb(5, 2)*7*7
# Seat 35 is an empty sentinel for exchanges of fewer than two positions.
_I, _J, _A, _B, _C, _D = np.array([
    (i, j, *[7*i + x for x in a], *([35]*(2-len(a))),
     *[7*j + x for x in b], *([35]*(2-len(b))))
    for i, j, a, b in MOVES
], dtype=np.intp).T
_REST = np.array([[k for k in range(5) if k not in (i, j)] for i, j, _, _ in MOVES]).T


def apply_move(base, index):
    """Apply one simultaneous exchange. Every ticket retains seven distinct numbers."""
    i, j, a, b = MOVES[index]
    result = [sorted(ticket) for ticket in base]
    for x, y in zip(a, b, strict=True):
        result[i][x], result[j][y] = result[j][y], result[i][x]
    return [tuple(sorted(ticket)) for ticket in result]


def levels(base, main, bonus):
    """Thresholds reached by at least one ticket per layout and draw."""
    validate_portfolio(base)
    seats = np.array([sorted(t) for t in base], dtype=int).ravel()-1

    def after_swap(matrix):
        marks = np.zeros((36, len(matrix)), dtype=np.int16)
        marks[:35] = matrix[:, seats].T
        prior = marks[:35].reshape(5, 7, -1).sum(axis=1, dtype=np.int16)
        delta = marks[_C] + marks[_D] - marks[_A] - marks[_B]
        return prior, prior[_I] + delta, prior[_J] - delta

    def category(m, b):
        return ((m >= 4).astype(np.int8) * 2 + (m >= 5)
                + ((m == 3) & (b >= 1)))

    before, left, right = after_swap(main)
    extra, left_b, right_b = after_swap(bonus)
    initial = category(before, extra)
    best = np.maximum(category(left, left_b), category(right, right_b))
    for untouched in _REST:
        np.maximum(best, initial[untouched], out=best)
    return best


class RollingFit:
    """Three ridge regressions, centered within each draw with total weight one."""
    def __init__(self):
        self.gram = PENALTY * np.eye(6)
        self.rhs = np.zeros((6, 3))
        self.n = 0

    def choose(self, past):
        if past.shape != (len(MOVES), WINDOW):
            raise ValueError("each layout needs 104 preceding draws")
        counts = np.column_stack([
            (past[:, -window:] >= threshold).sum(axis=1, dtype=np.int64)
            for window in (MIN_TRAIN, WINDOW) for threshold in (1, 2, 3)
        ])
        # Use the actual historical bonus result when counting grade 6.
        direct = [int(counts[:SINGLE_END, 3].argmax()), *counts[:, 3:].argmax(axis=0).tolist()]
        std = counts.std(axis=0)
        x = (counts - counts.mean(axis=0)) / np.where(std > 0, std, 1.)
        fitted = restricted = [0, 0, 0]
        if self.n >= MIN_TRAIN:
            scores = x @ np.linalg.solve(self.gram, self.rhs)
            if not np.isfinite(scores).all():
                raise ValueError("invalid swap scores")
            scores = np.round(scores, 12)
            fitted = scores.argmax(axis=0).tolist()
            restricted = scores[:SINGLE_END].argmax(axis=0).tolist()
        return (0, *direct, *fitted), x, tuple(restricted)

    def learn(self, x, observed):
        if x.shape != (len(MOVES), 6) or observed.shape != (len(MOVES),):
            raise ValueError("incomplete paired observation")
        y = observed[:, None] >= (1, 2, 3)
        self.gram += x.T @ x / len(x)
        self.rhs += x.T @ (y - y.mean(axis=0)) / len(x)
        self.n += 1


@dataclass(frozen=True)
class Trial:
    draw: int
    pattern: tuple[int, ...]
    retained_bonus: int
    choices: tuple[int, ...]
    results: tuple[int, ...]
    training_gain: int
    restricted: tuple[int, ...]


def replay(history, *, seed_output=None):
    rows = list(islice(history, LAST))
    if len(rows) < START:
        raise ValueError("not enough pre-issuance history")
    main, bonus, _ = training_arrays_from_canonical_rows(rows)
    fit = RollingFit()
    trials = []
    for t, _, baskets in prepared_layouts(rows):
        if t != START + len(trials) or t > len(rows):
            raise ValueError("nonsequential draw")
        base = baskets["bonus"]
        i = t - 1
        prior = levels(base, main[i-WINDOW:i], bonus[i-WINDOW:i])
        choices, design, restricted = fit.choose(prior)
        # No outcome, dispersion pattern or retained count enters the decision.
        observed = levels(base, main[i:i+1], bonus[i:i+1])[:, 0]
        hit, extra = nums(rows[i]["本数字"]), nums(rows[i]["ボーナス数字"])
        for index in set(choices + restricted):
            rank, _ = outcome(apply_move(base, index), hit, extra)
            if observed[index] != min(3, 7-rank):
                raise ValueError("inconsistent grade for selected layout")
        pattern = tuple(sorted((len(set(ticket).intersection(hit)) for ticket in base), reverse=True))
        retained = len(set().union(*base).intersection(extra))
        gain = int(np.count_nonzero(prior[choices[2]]) - np.count_nonzero(prior[0]))
        trials.append(Trial(t, pattern, retained, choices, tuple(int(observed[k]) for k in choices),
                            gain, tuple(int(observed[k]) for k in restricted)))
        fit.learn(design, observed)
    if len(trials) != len(rows) - WARMUP:
        raise ValueError("incomplete historical comparison")
    if seed_output is not None:
        if len(rows) != LAST:
            raise ValueError("seed requires complete pre-issuance history")
        seed_output.update(n=fit.n, gram=fit.gram.tolist(), rhs=fit.rhs.tolist())
    return trials


def loss_probability(pattern, retained_bonus):
    """Exact probability of one sorted losing pattern, given 7 retained mains."""
    if (len(pattern) != 5 or sum(pattern) != 7 or min(pattern) < 0
            or retained_bonus not in (0, 1, 2)):
        raise ValueError("invalid full-coverage pattern")
    if max(pattern) >= 4:
        return 0.
    permutations = factorial(5) // prod(factorial(n) for n in Counter(pattern).values())
    mains = permutations * prod(comb(7, k) for k in pattern) / comb(35, 7)
    eligible = 28 - 4*pattern.count(3)
    return mains * comb(eligible, retained_bonus) / comb(28, retained_bonus)


def dispersion(trials):
    covered = [t for t in trials if sum(t.pattern) == 7]
    retained = Counter(t.retained_bonus for t in covered)
    missed = Counter(t.pattern for t in covered if not t.results[0])
    expected = {p: sum(n*loss_probability(p, b) for b, n in retained.items())
                for p in (tuple(reversed(v)) for v in combinations_with_replacement(range(4), 5))
                if sum(p) == 7}
    return missed, expected


def compare(trials, arm, threshold, baseline=0):
    pairs = [(t.results[arm] >= threshold, t.results[baseline] >= threshold) for t in trials]
    return sum(a for a, _ in pairs), pairs.count((True, False)), pairs.count((False, True))


def paired_p(gain, loss):
    """Two-sided exact sign diagnostic under equiprobable discordant outcomes."""
    n = gain + loss
    return min(1., 2 * sum(comb(n, j) for j in range(min(gain, loss)+1)) / 2**n)


def report(trials):
    if [r.draw for r in trials] != list(range(START, LAST+1)):
        raise ValueError("full fixed period required")
    n = len(trials)
    missed, expected = dispersion(trials)
    complete = [r for r in trials if sum(r.pattern) == 7]
    losses = [r for r in complete if not r.results[0]]
    wins, gained, lost = compare(trials, FOCUS, 1)
    baseline, _, _ = compare(trials, 0, 1)
    lines = [
        "# 本数字の分散と、2口の間で最大2個ずつ交換した結果", "",
        "2026年12月30日集計。第125〜708回（2015年9月4日〜2026年12月18日）の過去再現です。"
        "第709回以降の正式発行・将来検証は含めません。各回の案Aと同じ35数字を重複なく使い、"
        "5口のうち1口でも対象等級に届けば1回と数えます。", "",
        "## 本数字を7個とも含んでいたのに外れた理由", "",
        f"案Aが全ての本数字を含んだ{len(complete)}回のうち、全口落選は{len(losses)}回。"
        f"うち{sum(t.pattern[0]==2 for t in losses)}回は1口あたり最多2個一致、"
        f"{sum(t.pattern[0]==3 for t in losses)}回は3個一致の口にボーナスがありませんでした。"
        f"後者のうち{sum(t.pattern[0]==3 and t.retained_bonus>0 for t in losses)}回で、"
        "ボーナスは別の口に入っていました。", "",
        "| 5口の本数字一致数（多い順） | 案Aで落選 | 同じ35数字を無作為に配った場合の落選期待回数 |",
        "|---|---:|---:|",
    ]
    for p in sorted(expected, reverse=True):
        lines.append(f"| {'・'.join(map(str, p))} | {missed[p]} | {expected[p]:.2f} |")
    lines += [
        f"| 合計 | {len(losses)} | {sum(expected.values()):.2f} |", "",
        "無作為配置の計算は、選んだ35数字に含まれるボーナスの個数を各回で固定します。"
        "7個の本数字の置き方は35個の位置から7個を選ぶ全通りです。"
        "同じ一致数の並べ替えを重複なく数え、3個一致の口ごとに残り4か所へボーナスが入らない条件を加えます。"
        "この期待値は抽せん後の比較だけに使います。", "",
        "## 当たった回と、交換で失った回", "",
        "獲得は変更後だけ、喪失は案Aだけが6等以上に当たった回です。"
        "方式名の等級は学習や候補選択で重視した目標です。", "",
        "| 方式 | 6等以上 | 当せん率 | 獲得 | 喪失 | 5等以上 | 4等以上 | 実際に2個ずつ交換 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for i, name in enumerate(LABELS):
        w, g, l = compare(trials, i, 1)
        lines.append(f"| {name} | {w} | {w/n:.2%} | {g} | {l} | {compare(trials, i, 2)[0]} "
                     f"| {compare(trials, i, 3)[0]} | {sum(t.choices[i] >= SINGLE_END for t in trials)} |")
    lines += [
        "", f"6等以上の回数が最多だった「{LABELS[FOCUS]}」は案A比で{wins-baseline:+d}回"
        f"（{100*(wins-baseline)/n:+.2f}ポイント）でした。"
        f"本数字を7個含んで外れた{len(losses)}回のうち、この方式で当たったのは"
        f"{sum(t.results[FOCUS]>0 for t in losses)}回です。"
        f"全期間で5等以上の差は{compare(trials, FOCUS, 2)[0]-compare(trials, 0, 2)[0]:+d}回でした。", "",
        f"当落が異なる{gained+lost}回について、どちらだけが当たるかが等確率という仮定での"
        f"両側の正確二項検定は p = {paired_p(gained,lost):.3f}。"
        "複数の方式を同じ履歴で試してから注目した差で、多重比較の補正前です。"
        "将来の改善を示す証拠には使いません。自動採用はありません。", "",
        "## 2個ずつ交換できること自体の効果", "",
        "事後の追加比較です。学習した係数と各候補の評価値をそのまま使い、"
        "選択可能な候補を1個ずつの交換までに制限して比較しました。"
        "各欄の回数は6等以上、5等以上、4等以上の順です。", "",
        "| 学習目標 | 最大1個ずつ | 最大2個ずつ | 6等以上の獲得・喪失（最大1個ずつ比） |",
        "|---|---:|---:|---:|",
    ]
    for j in range(3):
        pairs = [(t.restricted[j], t.results[5+j]) for t in trials]
        totals = [" / ".join(str(sum(p[i] >= k for p in pairs)) for k in (1, 2, 3)) for i in (0, 1)]
        lines.append(f"| {LABELS[5+j]} | {totals[0]} | {totals[1]} | "
                     f"{sum(a==0<b for a,b in pairs)}・{sum(b==0<a for a,b in pairs)} |")
    lines += [
        "", "## 期間別の6等以上の回数", "",
        "| 方式 | 第125〜416回 | 第417〜708回 | 直近104回（第605〜708回） |",
        "|---|---:|---:|---:|",
    ]
    for i, name in enumerate(LABELS):
        counts = [compare(part, i, 1)[0] for part in (trials[:n//2], trials[n//2:], trials[-104:])]
        lines.append(f"| {name} | {counts[0]} | {counts[1]} | {counts[2]} |")
    lines += [
        "", "直近104回は後半の一部です。手法を途中で選び直さず、同じ時系列の集計を分けています。", "",
        "## 検証の再現", "",
        "- [本番と同じ手順](bonus_pair_replay.py)で各回の案Aを再現します。"
        "2口を選んで1個ずつ交換する490通り、2個ずつ交換する4,410通りと元の5口を比較します。"
        "同点は無変更、交換数の少ない順、口番号順、数字の昇順です。",
        f"- 回数を直接最大化する方式は直前{WINDOW}回で目標を満たした回数を比較します。"
        f"最大2個ずつ・6等以上の学習期間内の差は平均{sum(t.training_gain for t in trials)/n:+.2f}回でした。"
        "表の当せん率は選択後の次の1回ずつで算出しています。",
        "- リッジ回帰は直前26回と104回の各等級以上の回数、計6項目を各回の候補間で標準化します。"
        "目的変数は各等級以上に当たったかを候補間で中心化した値です。"
        f"正則化係数は{PENALTY:g}、各回の重みは全候補で合計1です。"
        "第125〜150回は案Aで採点しながら学習し、第151回から直前までの係数で選びます。"
        "各回の選択を確定した後に限って、その回の結果を次回用に学習します。",
        "- [抽せん履歴](../loto7.csv)と[公式の当せん条件](https://www.takarakuji-official.jp/brand/suji/lineup-loto7/)を使用。"
        "リポジトリ直下で `python -m research.multi_swap_study` を実行すると、この集計表を再生成できます。",
    ]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    print(report(replay(read_csv(Path("loto7.csv")))), end="")
