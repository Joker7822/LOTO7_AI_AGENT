"""Stage 21. Vary only the 120-draw switch calendar; score the same 241 draws."""
import argparse
import csv
from hashlib import sha256
from io import StringIO
import json
from math import comb
from pathlib import Path
from statistics import median

from research import block_choice_replay as prior

VERSION = "block-offset-v1"
SPEC = Path(__file__).with_name("block_offset_protocol.json")
SPEC_HASH = "918c6cc7feb1aa798565eab1e5f6920558529991f03279438a9638ed9e49db82"
BLOCK, START, END, NEXT = prior.BLOCK, prior.START, prior.END, prior.FIRST
FIRST = START+BLOCK
COMMON = FIRST+BLOCK-1
DRAWS = range(COMMON, END+1)
OFFSETS = range(BLOCK)
ARMS, RATIOS, RULES = prior.ARMS, prior.RATIOS, prior.RULES
REFS = ("hold", "direct", "current")
CASH = "reference_yen"
METRICS = (*prior.METRICS, CASH)
TESTS = len(OFFSETS)*len(ARMS)*len(REFS)*len(prior.METRICS)


def protocol():
    raw = SPEC.read_bytes()
    if sha256(raw).hexdigest() != SPEC_HASH:
        raise ValueError("offset protocol drift")
    spec = json.loads(raw)
    prior.protocol()
    if prior.SPEC_HASH != spec["parent_protocol_sha256"]:
        raise ValueError("stage 20 protocol drift")
    return spec


def anchor(offset, draw):
    """Last switch on or before draw, including the first prospective draw."""
    if type(offset) is not int or offset not in OFFSETS or type(draw) is not int or not COMMON <= draw <= NEXT:
        raise ValueError("outside common calendar")
    return draw-(draw-FIRST-offset) % BLOCK


def choose(training, q, start):
    """Apply the stage 20 ranking and stability check at an arbitrary anchor."""
    names = prior.candidates(q)
    if type(start) is not int or not FIRST <= start <= NEXT or len(training) != BLOCK:
        raise ValueError("invalid training block")
    dates = range(start-BLOCK, start)
    if any(any(a not in r or r[a]["draw"] != n for a in names)
           for r, n in zip(training, dates, strict=True)):
        raise ValueError("misaligned training inputs")
    vectors = [prior.contributions(r, q) for r in training]
    totals = prior.totals(vectors, names)
    order = prior.ranking(totals, names)
    winner = order[0]
    omissions = []
    for n, v in zip(dates, vectors, strict=True):
        reduced = {a: tuple(x-y for x, y in zip(totals[a], v[a], strict=True)) for a in names}
        alternative = prior.ranking(reduced, names)[0]
        omissions.append(dict(omitted=n, winner=alternative, changed=int(alternative != winner)))
    changed = [x["omitted"] for x in omissions if x["changed"]]
    result = dict(ratio=q, train_start=start-BLOCK, train_end=start-1, start=start, end=start+BLOCK-1,
                  auto=winner, robust=names[0] if changed else winner, influential=changed,
                  ranking=[dict(method=a, rank=i, **dict(zip(prior.SCORE, totals[a], strict=True)))
                           for i, a in enumerate(order, 1)], omissions=omissions)
    if (start-FIRST) % BLOCK == 0 and result != prior.choose(training, q, start):
        raise ValueError("stage 20 selection drift")
    return result


def plans_for(history, starts):
    if len(history) != END-START+1:
        raise ValueError("incomplete history")
    return {(n, q): choose(history[n-START-BLOCK:n-START], q, n) for n in starts for q in RATIOS}


def applied(plan, rule, draw):
    if (rule not in RULES or not plan["start"] <= draw <= plan["end"]
            or plan["train_end"] != plan["start"]-1 or plan["train_start"] != plan["start"]-BLOCK
            or plan["end"] != plan["start"]+BLOCK-1 or plan[rule] not in prior.candidates(plan["ratio"])):
        raise ValueError("invalid schedule or method")
    return plan[rule]


def verify_zero(history, plans):
    """Recreate even the 119 earlier, unscored decisions of the reference calendar."""
    selected = []
    for start in range(FIRST, NEXT, BLOCK):
        segment = history[start-START:start-START+BLOCK]
        selected.extend(prior.decision_rows(segment, {q: plans[start,q] for q in RATIOS}))
    data = prior.records([], selected)["selections.csv"]
    out = StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=list(data[0]))
    writer.writeheader()
    writer.writerows(data)
    if sha256(out.getvalue().encode("utf-8-sig")).hexdigest() != protocol()["parent_selections_sha256"]:
        raise ValueError("offset zero does not reproduce stage 20")


def paired(left, right, metric):
    if metric not in METRICS or len(left) != len(DRAWS) or len(right) != len(DRAWS):
        raise ValueError("wrong metric or interval")
    delta = []
    for n, a, b in zip(DRAWS, left, right, strict=True):
        if a["draw"] != n or b["draw"] != n or a["date"] != b["date"]:
            raise ValueError("misaligned comparison")
        x, y = a[metric], b[metric]
        if any(type(z) is not int or z < 0 or (metric != CASH and z > 1) for z in (x, y)):
            raise ValueError("invalid paired observation")
        delta.append(x-y)
    inc = [n for n,v in zip(DRAWS, delta) if v > 0]
    dec = [n for n,v in zip(DRAWS, delta) if v < 0]
    p = adjusted = None
    if metric != CASH:
        k = len(inc)+len(dec)
        p = min(1., 2*sum(comb(k, i) for i in range(min(len(inc), len(dec))+1))/(1 << k))
        adjusted = min(1., TESTS*p)
    return dict(total=sum(r[metric] for r in left), reference=sum(r[metric] for r in right),
                delta=sum(delta), first=sum(delta[:BLOCK]), last=sum(delta[BLOCK:]),
                without_best=sum(delta)-max(0, max(delta)), gained=len(inc), lost=len(dec),
                gain_draws=" ".join(map(str, inc)), loss_draws=" ".join(map(str, dec)),
                paired_p=p, adjusted=adjusted)


def distribution(series):
    if [r["offset"] for r in series] != list(OFFSETS) or len({r["reference"] for r in series}) != 1:
        raise ValueError("incomplete offsets or moving reference")
    d = [r["delta"] for r in series]
    return dict(reference=series[0]["reference"], zero=d[0], minimum=min(d), median=median(d), maximum=max(d),
                positive=sum(x>0 for x in d), tied=d.count(0), negative=sum(x<0 for x in d),
                both_positive=sum(min(r["first"], r["last"])>0 for r in series),
                positive_without_best=sum(r["without_best"]>0 for r in series))


def schedules(history, plans, q, rule):
    """Select only the dated layout returned by the frozen candidate."""
    series = []
    for j in OFFSETS:
        seq = []
        for n in DRAWS:
            start = anchor(j, n)
            plan = plans[start,q]
            if plan["ratio"] != q or plan["start"] != start:
                raise ValueError("wrong anchor")
            method = applied(plan, rule, n)
            item = history[n-START][method]
            if item["draw"] != n:
                raise ValueError("outcome index mismatch")
            seq.append(dict(item, start=start, method=method))
        series.append(seq)
    return series


def replay(history):
    spec = protocol()
    plans = plans_for(history, range(FIRST, NEXT))
    verify_zero(history, plans)
    windows, omissions, ranks = [], [], []
    for (start, q), p in plans.items():
        ident = dict(offset=(start-FIRST) % BLOCK, ratio=q, start=start)
        windows.append(dict(**ident, end=p["end"], train_start=p["train_start"], train_end=p["train_end"],
                            scored_start=max(start, COMMON), scored_end=min(p["end"], END),
                            auto=p["auto"], robust=p["robust"], flips=len(p["influential"])))
        omissions.extend(dict(**ident, **x) for x in p["omissions"])
        ranks.extend(dict(**ident, **x) for x in p["ranking"])
    refs, details, contrasts, by_draw = {}, [], [], []
    for arm in ARMS:
        rule, q = arm.split("_")
        seqs = schedules(history, plans, q, rule)
        for j, seq in enumerate(seqs):
            details.extend(dict(offset=j, arm=arm, **{k: x[k] for k in
                                ("draw", "start", "method", "selected", *METRICS)}) for x in seq)
        refs[arm] = {}
        for label, baseline in prior.references(q).items():
            right = [history[n-START][baseline] for n in DRAWS]
            refs[arm][label] = {}
            differences = [sum(a["tickets"] != b["tickets"] for a, b in zip(seq, right, strict=True))
                           for seq in seqs]
            for key in METRICS:
                header = dict(arm=arm, baseline=label, metric=key)
                paired_rows = [dict(**header, offset=j, different=differences[j], **paired(seq, right, key))
                               for j, seq in enumerate(seqs)]
                contrasts.extend(paired_rows)
                refs[arm][label][key] = distribution(paired_rows)
                for i, y in enumerate(right):
                    delta = [seq[i][key]-y[key] for seq in seqs]
                    by_draw.append(dict(**header, draw=y["draw"], gained=sum(d>0 for d in delta),
                                        lost=sum(d<0 for d in delta), tied=delta.count(0),
                                        layouts=len({seq[i]["tickets"] for seq in seqs})))
    report = dict(version=VERSION, protocol_sha256=SPEC_HASH, primary=spec["primary"], secondary=spec["secondary"],
                  dates=[history[n-START]["current"]["date"] for n in (COMMON, END)],
                  interval=spec["common"], n=len(DRAWS), offsets=len(OFFSETS), tests=TESTS,
                  contrasts=refs, research_only=True, production_promotion=False)
    return report, {"calendar.csv": windows, "ranking.csv": ranks, "influence.csv": omissions,
                    "selections.csv": details, "paired.csv": contrasts, "draws.csv": by_draw}


def save(folder, history):
    report, tables = replay(history)
    folder.mkdir(parents=True, exist_ok=False)
    for name, rows in tables.items():
        prior.previous.old.timing.write_table(folder/name, rows)
    (folder/"summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)+"\n",
                                       encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage19", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    prior.history_check(prior.previous.SOURCE()[0])
    report = save(args.out_dir, prior.load(args.stage19))
    print(json.dumps(report["contrasts"]["auto_c3s2"]["hold"], ensure_ascii=False))


if __name__ == "__main__":
    main()
