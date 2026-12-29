"""Retrospective 35-number layout study. Does not issue or select production tickets."""
import argparse
from collections import Counter
from itertools import combinations, islice
from math import comb, fsum
from pathlib import Path
from random import Random

from audit_ledger import grade_ticket, nums, read_csv, rno
from balanced_uniform_portfolio import validate_portfolio
from pair_layout_probability import fair_win_rate, random_layout_rate
from production_disjoint35_policy import ROI_COOCCURRENCE_VERSION
from production_pair_evidence import FIRST_TARGET, VERSION as PAIR_VERSION
from production_subset32 import VERSION as RANK_VERSION

WINDOW = 104
LABELS = ("元の配置", "3数字", "4数字", "5等以上特化")


def optimize(tickets, past, size):
    """Find the best strictly improving cross-ticket swap; ties keep the first."""
    if size not in (3, 4) or len(past) != WINDOW:
        raise ValueError("expected triples or quartets and 104 prior draws")
    base = tuple(tuple(sorted(ticket)) for ticket in tickets)
    if (len(base) != 5 or any(len(ticket) != 7 for ticket in base)
            or len(set().union(*base) & set(range(1, 38))) != 35):
        raise ValueError("expected 35 distinct numbers")
    counts = Counter(group for draw in past for group in combinations(sorted(draw), size))

    def score(ticket):
        return sum(counts.get(group, 0) for group in combinations(ticket, size))

    initial = list(map(score, base))
    best, gain = base, 0
    for i, j in combinations(range(5), 2):
        a, b = set(base[i]), set(base[j])
        for x in base[i]:
            for y in base[j]:
                left = tuple(sorted(a - {x} | {y}))
                right = tuple(sorted(b - {y} | {x}))
                delta = score(left) + score(right) - initial[i] - initial[j]
                if delta > gain:
                    candidate = list(base)
                    candidate[i], candidate[j] = left, right
                    best, gain = tuple(candidate), delta
    return best


def optimize_fifth(tickets, past):
    """Maximize training draws with >=4 matches on one ticket, using at most one swap."""
    base = tuple(tuple(sorted(ticket)) for ticket in tickets)
    universe = set(range(1, 38))
    if (len(base) != 5 or any(len(t) != 7 for t in base)
            or len(set().union(*base) & universe) != 35):
        raise ValueError("expected five disjoint tickets")
    if len(past) != WINDOW or any(len(d) != 7 or len(set(d) & universe) != 7 for d in past):
        raise ValueError("invalid training draws")

    # Each bit denotes one training draw. Only scores of 3 and 4 can cross
    # the threshold. Two disjoint tickets cannot both match four of seven.
    present = [0] * 38
    three, four = [0] * 5, [0] * 5
    for k, draw in enumerate(past):
        bit = 1 << k
        for n in draw:
            present[n] |= bit
        for i, ticket in enumerate(base):
            hits = len(set(ticket).intersection(draw))
            if hits == 3:
                three[i] |= bit
            elif hits == 4:
                four[i] |= bit

    best, gain = base, 0
    for i, j in combinations(range(5), 2):
        for x in base[i]:
            for y in base[j]:
                only_x = present[x] & ~present[y]
                only_y = present[y] & ~present[x]
                delta = ((three[i] & only_y).bit_count() + (three[j] & only_x).bit_count()
                         - (four[i] & only_x).bit_count() - (four[j] & only_y).bit_count())
                if delta > gain:
                    candidate = list(base)
                    candidate[i] = tuple(sorted(set(base[i]) - {x} | {y}))
                    candidate[j] = tuple(sorted(set(base[j]) - {y} | {x}))
                    best, gain = tuple(candidate), delta
    return best


def outcome(layout, main, bonus):
    tickets = [grade_ticket(ticket, main, bonus) for ticket in layout]
    rank = min(7 if g == "はずれ" else int(g[0]) for _, _, g in tickets)
    return rank, max(m for m, _, _ in tickets)


def _draws(history):
    draws = {}
    for row in history:
        t = rno(row.get("回別"))
        main, bonus = nums(row.get("本数字")), nums(row.get("ボーナス数字"))
        if (not t or t in draws or len(main) != 7 or len(bonus) != 2
                or len(set(main + bonus) & set(range(1, 38))) != 9):
            raise ValueError("invalid draw history")
        draws[t] = main, bonus
    return draws


def _compare(base, past, main, bonus):
    """All arms start from exactly the same final five tickets."""
    labels = set().union(*base)
    layouts = (base, optimize(base, past, 3), optimize(base, past, 4), optimize_fifth(base, past))
    for layout in layouts:
        validate_portfolio(layout)
        if set().union(*layout) != labels:
            raise ValueError("placement changed the selected numbers")
    return [outcome(layout, main, bonus) for layout in layouts]


def historical_study(history, *, random_control=False):
    """Replay plan A before its first live draw. No generated seats enter issued results."""
    from production_pair_ridge import WARMUP
    from research.bonus_pair_replay import replay as paired_replay

    rows = list(islice(history, FIRST_TARGET-1))
    draws = _draws(rows)
    if len(rows) <= WARMUP or list(draws) != list(range(1, len(rows)+1)):
        raise ValueError("need contiguous completed history starting at draw 1")

    def starts():
        if random_control:
            for t in range(WARMUP+1, len(rows)+1):
                numbers = Random(t).sample(range(1, 38), 35)
                yield t, [numbers[i:i+7] for i in range(0, 35, 7)], None
        else:
            # The publisher applies its pair exchange AFTER v4. Reuse that
            # exact prefix replay, including retries and the final exchange.
            for t, portfolios, grades in paired_replay(rows):
                yield t, portfolios["bonus"], grades["bonus"]

    results, rates = {}, {}
    for t, base, expected in starts():
        if t != WARMUP + 1 + len(results) or t not in draws:
            raise ValueError("non-sequential historical layout")
        main, bonus = draws[t]
        past = [draws[j][0] for j in range(t-WINDOW, t)]
        results[t] = _compare(base, past, main, bonus)
        rank, hits = results[t][0]
        if expected is not None and (rank <= 6, hits >= 4, hits >= 5) != (
                expected["won"], expected["ge4"], expected["ge5"]):
            raise ValueError("plan A grading mismatch")
        # Outcome-conditioned diagnostic. Never provided to the selector.
        pool = set().union(*base)
        rates[t] = random_layout_rate(len(pool.intersection(main)), len(pool.intersection(bonus)))
    if len(results) != len(rows) - WARMUP:
        raise ValueError("incomplete historical layout replay")
    return results, rates


def replay(history, issued=None):
    """Issued records stay separate, even when the ledger is empty."""
    if issued is None:
        return historical_study(history)[0]
    draws = _draws(history)
    results = {}
    for t, rows in sorted(issued.items()):
        if t not in draws or any(i not in draws for i in range(t-WINDOW, t)):
            continue
        main, bonus = draws[t]
        base = [nums(r.get("predicted_numbers")) for r in rows]
        if (len(base) != 5 or any(len(ticket) != 7 for ticket in base)
                or len(set().union(*base) & set(range(1, 38))) != 35):
            continue
        for ticket, row in zip(base, rows):
            if (sorted(nums(row.get("actual_main_numbers"))) != sorted(main)
                    or sorted(nums(row.get("actual_bonus_numbers"))) != sorted(bonus)
                    or grade_ticket(ticket, main, bonus)[2] != row.get("grade")):
                raise ValueError("reconciliation mismatch")
        past = [draws[i][0] for i in range(t-WINDOW, t)]
        results[t] = _compare(base, past, main, bonus)
    return results


def plan_a_results(issued, results):
    """Keep legacy 35-number layouts in the comparison, outside the current selector."""
    suffix = f"+{PAIR_VERSION}+{ROI_COOCCURRENCE_VERSION}"
    current = {}
    for t, row in results.items():
        versions = {r.get("model_version") or "" for r in issued[t]}
        if t < FIRST_TARGET or len(versions) != 1:
            continue
        model = versions.pop()
        if model.startswith(f"{RANK_VERSION}-m") and model.endswith(suffix):
            current[t] = row
    return current


def summarize(results):
    if not results:
        return ["比較可能な回なし"]
    lines = [f"第{min(results)}〜{max(results)}回のうち{len(results)}回（各回の最高等級で比較）"]
    for i, label in enumerate(LABELS):
        ranks = [row[i][0] for row in results.values()]
        rates = [f"{k}等以上 {sum(r <= k for r in ranks)}/{len(ranks)}" for k in (6, 5, 4)]
        better = sum(row[i][0] < row[0][0] for row in results.values())
        worse = sum(row[i][0] > row[0][0] for row in results.values())
        change = f"・元より上昇 {better}回、低下 {worse}回、同じ {len(ranks)-better-worse}回" if i else ""
        lines.append(label + " " + "・".join(rates) + change)
    gained = sum(row[-1][0] <= 5 < row[0][0] for row in results.values())
    lost = sum(row[0][0] <= 5 < row[-1][0] for row in results.values())
    lines.append(f"5等以上の比較　特化のみ {gained}回・元のみ {lost}回・差 {(gained-lost)/len(results)*100:+.2f}ポイント")
    return lines


# Research only. Recompute from the preceding paired observations after corrections.
MIN_PRIOR = 26
WINDOWS = (26, 52, 104)
EVIDENCE_THRESHOLD = 20 * (len(LABELS) - 1)


def _supported(c):
    """Uniform beta mixture vs even odds on discordant any-prize draws.

    E = 2**(g+l) / ((g+l+1) * C(g+l,g)). Require a positive direction and
    compare integers. This is a research filter, not a production promotion.
    """
    g, lost = c["gain6"], c["loss6"]
    n = g + lost
    return (g > lost and all(c[f"gain{k}"] >= c[f"loss{k}"] for k in (5, 4))
            and 2**n >= EVIDENCE_THRESHOLD * (n+1) * comb(n, g))


def layout_policy(results):
    """Choose from the preceding scores only, never the current draw."""
    counts = {i: Counter() for i in range(1, len(LABELS))}
    choices, prior = {}, []

    def stable(i):
        for size in WINDOWS:
            if len(prior) >= size:
                recent = prior[-size:]
                if any(sum((r[i][0] <= k) - (r[0][0] <= k) for r in recent) < 0
                       for k in (6, 5)):
                    return False
        return True

    def choose():
        if len(prior) < MIN_PRIOR:
            return 0
        eligible = [i for i, c in counts.items() if _supported(c) and stable(i)]
        return max(eligible, default=0, key=lambda i: (
            counts[i]["gain6"] - counts[i]["loss6"],
            counts[i]["gain5"] - counts[i]["loss5"], -i))

    for t in sorted(results):
        choices[t] = choose()
        row = results[t]
        if len(row) != len(LABELS) or any(not 1 <= rank <= 7 for rank, _ in row):
            raise ValueError("missing or invalid paired grades")
        for i, c in counts.items():
            for k in (6, 5, 4):
                if row[i][0] <= k < row[0][0]:
                    c[f"gain{k}"] += 1
                elif row[0][0] <= k < row[i][0]:
                    c[f"loss{k}"] += 1
        prior.append(row)
    return choices, choose(), counts


def policy_report(results):
    if not results:
        return ["配置研究の判断保留（対象なし）"]
    choices, candidate, counts = layout_policy(results)
    lines = [f"研究用の自動選択　対象 {len(results)}回（本番反映なし）",
             f"最低{MIN_PRIOR}回。6等以上が純増し、獲得・喪失から計算したe値が{EVIDENCE_THRESHOLD}以上。"
             "累計の5等以上・4等以上と、揃った直近26・52・104回ごとの6等以上・5等以上が減らないこと。"]
    for i, c in counts.items():
        lines.append(LABELS[i] + "　" + "、".join(
            f"{k}等以上の獲得 {c[f'gain{k}']}回・喪失 {c[f'loss{k}']}回" for k in (6, 5, 4)))
    switched = sum(i != 0 for i in choices.values())
    lines.append(f"過去の判断を再現　元の配置から切替 {switched}/{len(results)}回")
    regressions = []
    for k in (6, 5, 4):
        wins = sum(results[t][i][0] <= k for t, i in choices.items())
        base = sum(row[0][0] <= k for row in results.values())
        if wins < base:
            regressions.append(f"{k}等以上")
        lines.append(f"全対象回の{k}等以上　自動選択 {wins}回・元の配置 {base}回")
    if regressions:
        lines.append("次の重点検証　自動選択の見直し（" + "・".join(regressions) + "が元の配置を下回るため）")
    elif len(results) < MIN_PRIOR:
        lines.append(f"元の配置を維持。比較があと{MIN_PRIOR-len(results)}回必要です。")
    elif candidate:
        lines.append(f"研究候補　{LABELS[candidate]}の改善が続くか追跡")
    else:
        lines.append("元の配置を維持。切替条件を満たす方式はありません。")
    return lines


def official_report(issued, history):
    try:
        results = replay(history, issued)
    except ValueError:
        return ["【配置の研究】抽選履歴または照合の不整合により集計保留"]
    lines = ["【配置の研究】正式5口が35数字で直前104回が揃う回のみ。研究結果の自動採用なし。",
             "同じ35数字で最大1組を交換。3・4数字は同時出現数、5等以上特化は同じ口で本数字4個以上が一致した回数を最大化。",
             *summarize(results), "元の配置／3数字／4数字／5等以上特化の順（括弧内は最多の本数字一致数）"]
    for t, scores in sorted(results.items(), reverse=True):
        grades = [("落選" if rank == 7 else f"{rank}等") + f"（{hits}個）" for rank, hits in scores]
        lines.append(f"第{t}回 " + "／".join(grades))
    lines.append("自動選択は案Aの正式発行分だけで集計します。")
    lines.extend(policy_report(plan_a_results(issued, results)))
    return lines


def historical_report(history, *, random_control=False):
    results, rates = historical_study(history, random_control=random_control)
    baseline = len(results) * fair_win_rate()
    retained = fsum(rates.values())
    observed = sum(row[0][0] <= 6 for row in results.values())
    origin = ("回号を乱数の種として37数字から35数字を選ぶ補助比較" if random_control else
              "案Aの除外2数字を反映した最終5口から始める比較")
    return [f"# 35数字の配置比較（{origin}）", "",
            "過去の各回の直前までのデータを使用。正式発行や将来の検証とは別集計。", "",
            *("- " + line for line in summarize(results)), "",
            "## 6等以上の当せん回数を数字選択と配置に分けて確認", "",
            f"- 一様抽せんでの理論期待値 {baseline:.2f}回",
            f"- 同じ35数字を無作為に配置した場合の期待値 {retained:.2f}回（数字選択の差 {retained-baseline:+.2f}回）",
            f"- 元の配置の当せん {observed}回（配置の差 {observed-retained:+.2f}回）",
            "- 抽せん後に残った本数字とボーナスの個数から計算した参考値。自動選択には使用しません。", "",
            "## 直前までの成績で選択した結果", "",
            *("- " + line for line in policy_report(results)), "",
            "## 比較方法", "",
            "各方式は同じ5口から始め、直前104回の本数字を使います。口をまたぐ数字交換490通りのうち、"
            "評価が最も上がる交換を最大1回行います。同点は口番号と数字の昇順。"
            "3数字・4数字は同じ口の組の過去の出現数、5等以上特化は本数字4個以上が同じ口に集まった回数を評価します。", "",
            "6等以上は1口でも当たれば1回と数えます。獲得は比較方式だけが、喪失は元の配置だけが条件を満たした回数です。", "",
            "獲得を g、喪失を l、n = g + l として、e値は 2^n / ((n + 1) × C(n, g))。"
            "差が出た回の勝率を0〜1で一様に平均した尤度を、勝率が50%の場合の尤度で割った値です。"
            "",
            f"単独比較の目安を20とし、{len(LABELS)-1}方式を比較するため{EVIDENCE_THRESHOLD}を使います。"
            "条件を満たす方式の中で6等以上、次に5等以上の純増を優先し、同点は掲載順。"
            "この過去比較では将来の優位性を認定しません。", "",
            "再計算は `python -m research.layout_swap_replay`。同じ期間の無作為対照は `--random-control` を付けます。"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--random-control", action="store_true",
                        help="Use draw-seeded random portfolios only as a separate control.")
    args = parser.parse_args()
    print("\n".join(historical_report(read_csv(Path("loto7.csv")), random_control=args.random_control)))
