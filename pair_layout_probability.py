"""Exact conditional probability of any Loto 7 grade for five disjoint tickets.

Only six retained (main, bonus) counts are feasible. The result is used
to score completed training draws, never as a next-draw probability claim.
"""
from collections import Counter
from functools import cache
import math


@cache
def random_layout_rate(mains, bonuses):
    """Exact any-prize rate for random placement of retained mains/bonuses in 35 seats."""
    if not (5 <= mains <= 7 and 0 <= bonuses <= 2 and mains+bonuses >= 7):
        raise ValueError("impossible retained counts")
    no_win = Counter({(0, 0): 1})
    for _ in range(5):
        nxt = Counter()
        for (m, b), count in no_win.items():
            # Four hits always win. Three hits win with at least one bonus.
            for h in range(min(3, mains-m)+1):
                for k in range((0 if h == 3 else bonuses-b)+1):
                    nxt[m+h, b+k] += count * math.comb(7, h) * math.comb(7-h, k)
        no_win = nxt
    total = math.comb(35, mains)*math.comb(35-mains, bonuses)
    return (total-no_win[mains, bonuses])/total


def fair_win_rate():
    """Average over the two omitted positions under independent uniform draws."""
    return math.fsum(
        math.comb(7, m)*math.comb(2, b)*math.comb(28, 2-m-b)/math.comb(37, 2)
        * random_layout_rate(7-m, 2-b)
        for m in range(3) for b in range(3-m))
