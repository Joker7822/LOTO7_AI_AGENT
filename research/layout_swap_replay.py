"""Retrospective 35-number layout study. Does not issue or select production tickets."""
from collections import Counter
from itertools import combinations
from pathlib import Path
from random import Random

from audit_ledger import grade_ticket, nums, read_csv, rno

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


def replay(history, issued=None):
    draws = {}
    for row in history:
        t = rno(row.get("回別"))
        main, bonus = nums(row.get("本数字")), nums(row.get("ボーナス数字"))
        if (not t or t in draws or len(main) != 7 or len(bonus) != 2
                or len(set(main + bonus) & set(range(1, 38))) != 9):
            raise ValueError("invalid draw history")
        draws[t] = main, bonus

    results = {}
    for t in sorted(draws if issued is None else issued):
        if t not in draws or any(i not in draws for i in range(t-WINDOW, t)):
            continue
        main, bonus = draws[t]
        if issued is None:
            numbers = Random(t).sample(range(1, 38), 35)
            base = [numbers[i:i+7] for i in range(0, 35, 7)]
        else:
            rows = issued[t]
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
        layouts = [base, optimize(base, past, 3), optimize(base, past, 4), optimize_fifth(base, past)]
        results[t] = [outcome(layout, main, bonus) for layout in layouts]
    return results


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


# Research selection only. Rebuild from the ledger so reruns and corrections
# do not double count a draw or leave stale decisions in a second journal.
MIN_PRIOR = 26


def layout_policy(results):
    """Select before observing each draw. Keep paired threshold gains and losses."""
    counts = {i: Counter() for i in range(1, len(LABELS))}
    choices = {}

    def choose():
        eligible = [i for i, c in counts.items()
                    if c["gain5"] > c["loss5"] and c["gain6"] >= c["loss6"]]
        if len(choices) < MIN_PRIOR or not eligible:
            return 0
        return max(eligible, key=lambda i: (
            counts[i]["gain5"] - counts[i]["loss5"],
            counts[i]["gain6"] - counts[i]["loss6"], -i))

    for t in sorted(results):
        choices[t] = choose()
        row = results[t]
        for i, c in counts.items():
            for k in (5, 6):
                if row[i][0] <= k < row[0][0]:
                    c[f"gain{k}"] += 1
                elif row[0][0] <= k < row[i][0]:
                    c[f"loss{k}"] += 1
    return choices, choose(), counts


def policy_report(results):
    if not results:
        return ["配置研究の判断保留（対象なし）"]
    choices, candidate, counts = layout_policy(results)
    lines = ["配置研究の自動選択（本番反映なし）",
             f"直前までの比較が{MIN_PRIOR}回以上で、5等以上が純増し6等以上が減らない方式を優先。"
             "差は5等以上、6等以上の順で比較し、同点は掲載順。"]
    for i, c in counts.items():
        lines.append(f"{LABELS[i]}　5等以上の獲得 {c['gain5']}回・喪失 {c['loss5']}回、"
                     f"6等以上の獲得 {c['gain6']}回・喪失 {c['loss6']}回")
    active = [t for t, i in choices.items() if i]
    lines.append(f"過去の判断を再現　元の配置から切替 {len(active)}/{len(results)}回")
    regressions = []
    if active:
        for k in (5, 6):
            wins = sum(results[t][choices[t]][0] <= k for t in active)
            base = sum(results[t][0][0] <= k for t in active)
            if wins < base:
                regressions.append(f"{k}等以上")
            lines.append(f"切替回の{k}等以上　自動選択 {wins}回・元の配置 {base}回")
    if regressions:
        lines.append("次の重点検証　自動選択の見直し（" + "・".join(regressions) + "が元の配置を下回るため）")
        return lines
    if len(results) < MIN_PRIOR:
        lines.append(f"選択保留　比較があと{MIN_PRIOR-len(results)}回必要")
    elif candidate:
        lines.append(f"次の重点検証　{LABELS[candidate]}の改善が続くか追跡")
    else:
        lines.append("選択保留　両条件を満たす方式なし")
    if not candidate:
        lost = max(c["loss5"] for c in counts.values())
        if lost:
            lines.append("次の重点検証　5等以上を失った交換の分析（"
                         + "・".join(LABELS[i] for i, c in counts.items() if c["loss5"] == lost) + "）")
        elif any(c["loss6"] for c in counts.values()):
            lines.append("次の重点検証　6等以上を失った交換の分析")
        else:
            lines.append("次の重点検証　各方式の比較を継続")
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
    lines.extend(policy_report(results))
    return lines


if __name__ == "__main__":
    print("# 35数字の配置比較（過去検証）\n")
    print("再実行はリポジトリ直下で `python -m research.layout_swap_replay`。\n")
    print("各回の回号を乱数シードとして37数字から35数字を重複なく選び、順に7個ずつ配置。"
          "正式発行とは別の比較実験です。各方式は同じ初期配置から開始します。\n")
    print("直前104回の本数字から3個組または4個組の出現数を集計。異なる口の数字交換490通りを調べ、"
          "5口内の出現数合計が最も増える交換を1回実施。同点は口番号・数字の昇順で先頭を選び、"
          "増加しなければ元の配置を維持。結果は探索的な比較で、将来の改善を保証しません。\n")
    print("5等以上特化は同じ490通りと交換なしを比較し、直前104回で本数字4個以上が同じ口に"
          "集まる回数を最大化します。1回の抽選は最大1点で、ボーナス数字は学習に使いません。\n")
    results = replay(read_csv(Path("loto7.csv")))
    for line in summarize(results) + policy_report(results):
        print("- " + line)
