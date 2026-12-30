"""Exact Loto 7 probabilities for five distinct tickets, including shared bonus hits."""
from collections import Counter
from dataclasses import dataclass
from functools import cache
from math import comb

# A bit indicates that a label belongs to the corresponding ticket.
BITS = (1, 2, 4, 8, 16)
COVERAGES = (35, 32, 30, 25, 20)
ARMS = (("base", 35),) + tuple((mode, n) for mode in ("pairs", "shared") for n in COVERAGES[1:])
CYCLE = (3, 12, 17, 6, 24)  # 12, 34, 51, 23, 45
EDGES = CYCLE + (5, 10, 20, 9, 18) + CYCLE
RETAINED = ((5, 2), (6, 1), (6, 2), (7, 0), (7, 1), (7, 2))
OUTCOMES = comb(37, 7)*comb(30, 2)


@cache
def repeats(arm):
    """Each mask is a different repeated number, never two copies on one ticket."""
    if arm not in ARMS:
        raise ValueError("unknown overlap design")
    mode, n = arm
    if mode == "pairs":
        return EDGES[:35-n]
    full, spare = divmod(35-n, 4)
    return (31,)*full + (((1 << (spare+1))-1,) if spare else ())


@cache
def roles(arm):
    """Membership of all 35 retained labels, including ones left unused."""
    shared = repeats(arm)
    single = tuple(bit for bit in BITS for _ in range(7-sum(bool(g & bit) for g in shared)))
    return tuple(sorted(shared + single + (0,)*(35-arm[1])))


@dataclass(frozen=True)
class Counts:
    winners: tuple[int, ...]  # exact number of tickets winning, from zero through five
    upper: tuple[int, ...]    # any ticket reaches 1st, 2nd or better, ..., 5th or better

    @property
    def total(self):
        return sum(self.winners)

    @property
    def any_win(self):
        return self.total-self.winners[0]

    @property
    def multiple(self):
        return sum(self.winners[2:])


def _bonus_histogram(groups, remaining, threes, bonus):
    """Count how many three-match tickets receive at least one bonus each."""
    if bonus == 0 or not threes:
        return {0: comb(sum(remaining), bonus)}
    # Several tickets can win from the same bonus. Combine masks with union.
    slots = Counter()
    for mask, n in zip(groups, remaining, strict=True):
        if n:
            slots[mask & threes] += n
    counts = Counter()
    for a, n in slots.items():
        if bonus == 1:
            counts[a.bit_count()] += n
        else:
            counts[a.bit_count()] += comb(n, 2)
            for b, k in slots.items():
                if b < a:
                    counts[(a | b).bit_count()] += n*k
    return counts


@cache
def conditional(arm, mains, bonus):
    """Exact counts given the 7+2 draws retained among the original 35 labels."""
    if (mains, bonus) not in RETAINED:
        raise ValueError("impossible retained counts")
    sizes = Counter(roles(arm))
    groups = tuple(sizes)
    remaining = list(sizes.values())
    members = [tuple(i for i, bit in enumerate(BITS) if g & bit) for g in groups]
    hits = [0]*5
    winners, upper = [0]*6, [0]*5
    ways = comb(35-mains, bonus)

    def grade(weight):
        best = max(hits)
        mass = weight*ways
        for j, threshold in ((0, 7), (2, 6), (3, 5), (4, 4)):
            if best >= threshold:
                upper[j] += mass
        if best == 7:
            upper[1] += mass
        elif best == 6:
            six = sum(bit for bit, h in zip(BITS, hits) if h == 6)
            outside = sum(n for g, n in zip(groups, remaining) if not g & six)
            upper[1] += weight*(ways-comb(outside, bonus))
        automatic = sum(h >= 4 for h in hits)
        threes = sum(bit for bit, h in zip(BITS, hits) if h == 3)
        for extra, freq in _bonus_histogram(groups, remaining, threes, bonus).items():
            winners[automatic+extra] += weight*freq

    def visit(i, need, available, weight):
        if not need:
            grade(weight)
            return
        size = remaining[i]
        for take in range(max(0, need-(available-size)), min(size, need)+1):
            remaining[i] = size-take
            for j in members[i]:
                hits[j] += take
            visit(i+1, need-take, available-size, weight*comb(size, take))
            for j in members[i]:
                hits[j] -= take
        remaining[i] = size

    visit(0, mains, 35, 1)
    result = Counts(tuple(winners), tuple(upper))
    if result.total != comb(35, mains)*ways:
        raise ArithmeticError("conditional count mismatch")
    return result


@cache
def exact(arm):
    """Sum over the two omitted labels. Every count is a Python integer."""
    winners, upper = [0]*6, [0]*5
    for m, b in RETAINED:
        sub = conditional(arm, m, b)
        weight = comb(2, 7-m)*comb(2-(7-m), 2-b)
        for i, n in enumerate(sub.winners):
            winners[i] += weight*n
        for i, n in enumerate(sub.upper):
            upper[i] += weight*n
    result = Counts(tuple(winners), tuple(upper))
    if result.total != OUTCOMES or result.upper[0] != 5*comb(30, 2):
        raise ArithmeticError("fair draw or jackpot count mismatch")
    return result
