"""Stage 20: pick a policy using only the completed 120-draw block immediately before it."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path

from research import direct_pair_replay as previous
from research.seat_swap_forward import digest

SPEC = Path(__file__).with_name("block_choice_protocol.json")
SPEC_HASH = "55db11ea5e62e30159098db636c3a866c1a3824b27b76f810c6e048fc88ad948"
VERSION = "block-choice-v1"
START, END, FIRST, LAST = previous.START, previous.END, previous.FIRST, previous.LAST
BLOCK = 120
RATIOS, METRICS = previous.RATIOS, previous.METRICS
RULES = ("auto", "robust")
ARMS = tuple(f"{rule}_{q}" for q in RATIOS for rule in RULES)
PRIMARY, REFERENCE = "auto_c3s2", "w104_c3s2"
SCORE = ("main_ge5", "main_ge4", "any_prize", "changes")
TESTS = len(ARMS)*3*len(METRICS)
FIELDS = (*METRICS, "winning_tickets", "reference_yen")


def candidates(q):
    if q not in RATIOS:
        raise ValueError("unknown ratio")
    return ("w104_"+q, *(a for a in previous.POLICIES if a.endswith("_"+q)))


def references(q):
    return {"hold": "w104_"+q, "direct": "direct_gain_"+q, "current": "current"}


def protocol():
    raw = SPEC.read_bytes()
    if sha256(raw).hexdigest() != SPEC_HASH:
        raise ValueError("block choice protocol drift")
    previous.protocol()
    spec = json.loads(raw)
    for q in RATIOS:
        if tuple(f"{k}_{q}" for k in spec["candidates"]) != candidates(q):
            raise ValueError("candidate list drift")
    return spec


def history_check(rows):
    if len(rows) < END or digest(rows[:END]) != protocol()["history_digest"]:
        raise ValueError("historical source changed")


def load(folder):
    """Check the exact stage 19 snapshots before resolving any policy to a dated layout."""
    spec = protocol()

    def read(name):
        raw = (folder/name).read_bytes()
        if sha256(raw).hexdigest() != spec["input_sha256"][name]:
            raise ValueError(f"stage 19 input changed: {name}")
        return csv.DictReader(StringIO(raw.decode("utf-8-sig"), newline=""))

    layouts = {}
    for x in read("layouts.csv"):
        key = int(x["draw"]), x["arm"]
        layouts[key] = dict(draw=key[0], date=x["date"], selected=key[1], tickets=x["tickets"],
                            ticket_grades=x["ticket_grades"], **{k: int(x[k]) for k in FIELDS})
    history = {n: {a: layouts[n, a] for a in ("current", *(f"w104_{q}" for q in RATIOS))}
               for n in range(START, END+1)}
    for x in read("direct.csv"):
        n, a = int(x["draw"]), x["arm"]
        _, offer, hold, _, _ = previous.POLICIES[a]
        item = layouts[n, x["selected"]]
        if (a in history[n] or x["selected"] not in (hold, offer) or int(x["through"]) != n-1
                or item["date"] != x["date"] or any(int(x[k]) != item[k] for k in (*METRICS, "reference_yen"))
                or int(x["applied"]) != int(item["tickets"] != layouts[n, hold]["tickets"])):
            raise ValueError("bad stage 19 mapping")
        history[n][a] = item
    if any(len(row) != 1+sum(len(candidates(q)) for q in RATIOS) for row in history.values()):
        raise ValueError("missing policy results")
    return list(history.values())


def contributions(row, q):
    hold = row["w104_"+q]
    result = {}
    for a in candidates(q):
        x = row[a]
        values = tuple(x[k] for k in SCORE[:3])
        if not all(type(v) is int and v in (0, 1) for v in values) or not values[0] <= values[1] <= values[2]:
            raise ValueError("invalid outcome flag")
        result[a] = (*values, int(x["tickets"] != hold["tickets"]))
    return result


def totals(vectors, names):
    return {a: tuple(map(sum, zip(*(v[a] for v in vectors), strict=True))) for a in names}


def ranking(scores, names):
    def key(a):
        five, four, prize, changes = scores[a]
        return -five, -four, -prize, changes
    return sorted(names, key=key)  # stable ties follow the frozen list


def choose(training, q, target):
    """No data from target or later is accepted, including for sensitivity checks."""
    names = candidates(q)
    if target not in range(START+BLOCK, FIRST+1, BLOCK) or len(training) != BLOCK:
        raise ValueError("expected one complete preceding block")
    dates = range(target-BLOCK, target)
    if any(any(a not in r or r[a]["draw"] != n for a in names)
           for n, r in zip(dates, training, strict=True)):
        raise ValueError("training window mismatch")
    vectors = [contributions(r, q) for r in training]
    scores = totals(vectors, names)
    order = ranking(scores, names)
    winner = order[0]
    omissions = []
    for n, vector in zip(dates, vectors, strict=True):
        left = {a: tuple(v-w for v, w in zip(scores[a], vector[a], strict=True)) for a in names}
        other = ranking(left, names)[0]
        omissions.append(dict(omitted=n, winner=other, changed=int(winner != other)))
    unstable = [x["omitted"] for x in omissions if x["changed"]]
    return dict(ratio=q, train_start=target-BLOCK, train_end=target-1, start=target, end=target+BLOCK-1,
                auto=winner, robust=names[0] if unstable else winner, influential=unstable,
                ranking=[dict(method=a, rank=i, **dict(zip(SCORE, scores[a], strict=True)))
                         for i, a in enumerate(order, 1)], omissions=omissions)


def lock(training):
    return {q: choose(training, q, FIRST) for q in RATIOS}


def decision_rows(rows, choices):
    if len(rows) != BLOCK or set(choices) != set(RATIOS):
        raise ValueError("incomplete evaluation block")
    out = []
    for i, r in enumerate(rows):
        line = {}
        for q, plan in choices.items():
            n = plan["start"]+i
            if (plan["ratio"] != q or plan["train_end"] != plan["start"]-1
                    or plan["end"] != plan["start"]+BLOCK-1):
                raise ValueError("overlapping blocks")
            for a in (*candidates(q), "current"):
                if r[a]["draw"] != n or r[a]["date"] != r["current"]["date"]:
                    raise ValueError("evaluation window mismatch")
                line[a] = r[a]
            for rule in RULES:
                chosen = plan[rule]
                if chosen not in candidates(q):
                    raise ValueError("foreign choice")
                line[rule+"_"+q] = dict(r[chosen], method=chosen)
        out.append(line)
    return out


def summarize(seq):
    if not seq:
        raise ValueError("no scores")
    t = {k: sum(r[k] for r in seq) for k in FIELDS if k != "reference_yen"}
    cash = [r["reference_yen"] for r in seq]
    return dict(**t, n=len(seq), reference_yen=None if None in cash else sum(cash),
                rates={k: t[k]/len(seq) for k in METRICS},
                grades=Counter(g for x in seq for g in x["ticket_grades"].split("|")))


def compare_rows(rows, *, test=False):
    ids = [r["current"]["draw"] for r in rows]
    if not rows or ids != sorted(set(ids)) or any(x["draw"] != n for n, r in zip(ids, rows) for x in r.values()):
        raise ValueError("missing, duplicate or misaligned draws")
    if test and ids != list(range(START+BLOCK, END+1)):
        raise ValueError("tests require all evaluation draws")
    series = {a: [r[a] for r in rows] for a in rows[0]}
    results = {a: summarize(seq) for a, seq in series.items()}
    for q in RATIOS:
        for rule in RULES:
            arm = rule+"_"+q
            for label, ref in references(q).items():
                diff = previous.stats.compare(series[arm], series[ref], test=test)
                if test:
                    for k in METRICS:
                        diff[k]["adjusted"] = min(1., TESTS*diff[k]["paired_p"])
                results[arm]["vs_"+label] = diff
    return results


def replay(history):
    if len(history) != END-START+1:
        raise ValueError("incomplete historical inputs")
    plans, sections, pooled = [], {}, []
    for offset in range(BLOCK, len(history)+1, BLOCK):
        target = START+offset
        training = history[offset-BLOCK:offset]
        choices = {q: choose(training, q, target) for q in RATIOS}
        plans.extend(choices.values())
        if target == FIRST:
            break
        evaluated = decision_rows(history[offset:offset+BLOCK], choices)
        sections[str(target)] = compare_rows(evaluated)
        pooled.extend(evaluated)
    sections["all"] = compare_rows(pooled, test=True)
    return plans, sections, pooled


def records(plans, evaluated):
    ranks, omissions, decisions = [], [], []
    for p in plans:
        base = {k: p[k] for k in ("ratio", "train_start", "train_end", "start", "end", "auto", "robust")}
        for r in p["ranking"]:
            ranks.append(dict(**base, **r))
        for r in p["omissions"]:
            omissions.append(dict(**base, **r))
    for entry in evaluated:
        for a in ARMS:
            r = entry[a]
            q = a.split("_")[-1]
            hold = entry["w104_"+q]
            decisions.append(dict(draw=r["draw"], date=r["date"], arm=a, method=r["method"],
                                  selected=r["selected"], changed=int(r["tickets"] != hold["tickets"]),
                                  **{k: r[k] for k in FIELDS}, tickets=r["tickets"], ticket_grades=r["ticket_grades"]))
    return {"ranking.csv": ranks, "influence.csv": omissions, "selections.csv": decisions}


def save(folder, history):
    spec = protocol()
    plans, sections, evaluated = replay(history)
    report = dict(version=VERSION, protocol_sha256=SPEC_HASH, input_sha256=spec["input_sha256"],
                  history_digest=spec["history_digest"], primary=PRIMARY, reference=REFERENCE,
                  metrics=METRICS, comparisons=TESTS, plans=plans, sections=sections,
                  research_only=True, production_promotion=False)
    folder.mkdir(parents=True, exist_ok=False)
    for name, data in records(plans, evaluated).items():
        previous.old.timing.write_table(folder/name, data)
    (folder/"summary.json").write_text(json.dumps(report, ensure_ascii=False, separators=(",", ":"),
                                                 allow_nan=False)+"\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage19", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    history_check(previous.SOURCE()[0])
    report = save(args.out_dir, load(args.stage19))
    print(json.dumps(report["sections"]["all"][PRIMARY], ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
