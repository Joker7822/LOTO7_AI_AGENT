"""Stage 22: compare scheduled re-selection with keeping the same initial policy."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from statistics import median

from research import block_choice_replay as base
from research import block_offset_replay as prior
from research.direct_pair_replay import SOURCE
from research.switch_replay import write_table

SPEC = Path(__file__).with_name("block_freeze_protocol.json")
SPEC_HASH = "b840d4dc8bea1c058aaa1e63a45c1fbf6219309e5d627df2de6136a4773a4d45"
VERSION = "block-freeze-v1"
BLOCK, FIRST, START, END = prior.BLOCK, prior.FIRST, prior.START, prior.END
DRAWS, OFFSETS, ARMS, METRICS = prior.DRAWS, prior.OFFSETS, prior.ARMS, prior.METRICS
TESTS = len(ARMS)*len(OFFSETS)*len(base.METRICS)


def protocol():
    raw = SPEC.read_bytes()
    if sha256(raw).hexdigest() != SPEC_HASH:
        raise ValueError("freeze protocol drift")
    spec = json.loads(raw)
    prior.protocol()
    if prior.SPEC_HASH != spec["parent_protocol_sha256"]:
        raise ValueError("parent protocol drift")
    return spec


def table_hash(rows):
    stream = StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    return sha256(stream.getvalue().encode("utf-8-sig")).hexdigest()


def locked_calendar(history):
    """Check the exact original decisions, including the dated portfolio IDs."""
    spec = protocol()
    _, tables = prior.replay(history)
    for key in ("calendar", "selections"):
        if table_hash(tables[key+".csv"]) != spec["parent_"+key+"_sha256"]:
            raise ValueError("stage 21 "+key+" drift")
    return {(r["start"], r["ratio"]): r for r in tables["calendar.csv"]}


def path(calendar, arm, offset):
    if arm not in ARMS or type(offset) is not int or offset not in OFFSETS:
        raise ValueError("invalid policy or offset")
    rule, q = arm.split("_")
    steps = []
    for start in range(FIRST+offset, END+1, BLOCK):
        plan = calendar[start,q]
        if (plan["start"] != start or plan["ratio"] != q or plan["train_start"] != start-BLOCK
                or plan["train_end"] != start-1 or plan[rule] not in base.candidates(q)):
            raise ValueError("invalid initial or later method")
        steps.append(plan[rule])
    a, b, c = steps
    return dict(arm=arm, offset=offset, start=FIRST+offset, first=a, second=b, third=c,
                switches=int(a != b)+int(b != c), eligible=END-(FIRST+offset+BLOCK)+1)


def evaluate(history, plan):
    """Resolve each policy using that day's inputs, even in the frozen arm."""
    j, arm, start = plan["offset"], plan["arm"], plan["start"]
    if arm not in ARMS or type(j) is not int or j not in OFFSETS:
        raise ValueError("invalid policy or offset")
    q = arm.split("_")[1]
    names = plan["first"], plan["second"], plan["third"]
    if (start != FIRST+j or len(history) != END-START+1
            or any(k not in base.candidates(q) for k in names)):
        raise ValueError("inconsistent input or path")
    frozen, once, rolling, detail = [], [], [], []
    for n in DRAWS:
        step = (prior.anchor(j,n)-start)//BLOCK
        methods = names[0], names[min(step,1)], names[step]
        day = history[n-START]
        a, b, c = (day[k] for k in methods)
        if any(r["draw"] != n or r["date"] != day["current"]["date"] for r in (a,b,c)):
            raise ValueError("misaligned dated ticket")
        for key in METRICS:
            if (any(type(v) is not int or v < 0 or (key != prior.CASH and v > 1)
                    for v in (a[key], b[key], c[key]))
                    or (a["tickets"] == b["tickets"] and a[key] != b[key])
                    or (b["tickets"] == c["tickets"] and b[key] != c[key])
                    or (a["tickets"] == c["tickets"] and a[key] != c[key])):
                raise ValueError("inconsistent daily outcomes")
            if (b[key]-a[key])+(c[key]-b[key]) != c[key]-a[key]:
                raise ValueError("daily effect mismatch")
        frozen.append(a)
        once.append(b)
        rolling.append(c)
        detail.append(dict(arm=arm, offset=j, draw=n, step=step, frozen=methods[0], once=methods[1],
                           rolling=methods[2], frozen_id=a["selected"], once_id=b["selected"],
                           rolling_id=c["selected"], different=int(a["tickets"] != c["tickets"])))
    return frozen, once, rolling, detail


def compare(plan, seqs, key, controls):
    frozen, once, rolling, rows = seqs
    if len(once) != len(DRAWS) or any(x["draw"] != n for x, n in zip(once, DRAWS, strict=True)):
        raise ValueError("invalid one-change schedule")
    r = prior.paired(rolling, frozen, key)
    if r["paired_p"] is not None:
        r["adjusted"] = min(1., r["paired_p"]*TESTS)
    middle = sum(x[key] for x in once)
    first, second = middle-r["reference"], r["total"]-middle
    if first+second != r["delta"] or r["first"]+r["last"] != r["delta"]:
        raise ValueError("effect mismatch")
    info = dict(arm=plan["arm"], offset=plan["offset"], metric=key, initial=plan["first"],
                eligible=plan["eligible"], switches=plan["switches"],
                method_days=sum(x["frozen"] != x["rolling"] for x in rows),
                different=sum(x["different"] for x in rows), once=middle, effect1=first, effect2=second)
    for tag in ("current","hold"):
        v = controls[tag][key]
        info[tag] = v
        info["initial_vs_"+tag] = r["reference"]-v
        info["rolling_vs_"+tag] = r["total"]-v
        if info["initial_vs_"+tag]+r["delta"] != info["rolling_vs_"+tag]:
            raise ValueError("control effect mismatch")
    return dict(**info, **r)


def spread(values):
    d = list(values)
    return dict(minimum=min(d), median=median(d), maximum=max(d), positive=sum(v>0 for v in d),
                tied=d.count(0), negative=sum(v<0 for v in d))


def summary(series):
    if ([r["offset"] for r in series] != list(OFFSETS)
            or len({(r["arm"],r["metric"],r["current"],r["hold"]) for r in series}) != 1):
        raise ValueError("incomplete or mixed comparisons")
    # Unlike the production controls, each frozen baseline belongs to its own offset.
    cols = ("reference","once","total","delta","first","last","effect1","effect2","without_best",
            "initial_vs_hold","rolling_vs_hold","initial_vs_current","rolling_vs_current")
    result = {name:spread(r[name] for r in series) for name in cols}
    return dict(**result, zero=series[0]["delta"], current=series[0]["current"], hold=series[0]["hold"],
                both_positive=sum(min(r["first"],r["last"])>0 for r in series),
                cancellation=sum(r["gained"]>0 and r["lost"]>0 and not r["delta"] for r in series))


def replay(history):
    spec = protocol()
    calendar = locked_calendar(history)
    paths, choices, paired, draws = [], [], [], []
    reports = {}
    for arm in ARMS:
        q = arm.split("_")[1]
        controls = {tag:{m:sum(history[n-START][name][m] for n in DRAWS) for m in METRICS}
                    for tag, name in (("current","current"),("hold","w104_"+q))}
        schedule = [path(calendar,arm,j) for j in OFFSETS]
        series = [evaluate(history,plan) for plan in schedule]
        for plan, (_, _, _, rows) in zip(schedule, series, strict=True):
            plan["method_days"] = sum(x["frozen"] != x["rolling"] for x in rows)
            plan["different"] = sum(x["different"] for x in rows)
            if not 0 <= plan["different"] <= plan["method_days"] <= plan["eligible"]:
                raise ValueError("exposure counts")
            choices.extend(rows)
        paths.extend(schedule)
        metrics = {}
        for key in METRICS:
            tests = [compare(p,s,key,controls) for p, s in zip(schedule, series, strict=True)]
            paired.extend(tests)
            metrics[key] = summary(tests)
            for i, n in enumerate(DRAWS):
                changes = [c[i][key]-a[i][key] for a, _, c, _ in series]
                draws.append(dict(arm=arm,metric=key,draw=n,date=history[n-START]["current"]["date"],
                                  gained=sum(v>0 for v in changes),lost=sum(v<0 for v in changes),
                                  tied=changes.count(0),different=sum(x[3][i]["different"] for x in series)))
        reports[arm] = dict(initial=Counter(p["first"] for p in schedule),
                            switches=[sum(p["switches"]==s for p in schedule) for s in range(3)],
                            no_change=sum(p["different"]==0 for p in schedule),
                            method_days=spread(p["method_days"] for p in schedule),
                            different=spread(p["different"] for p in schedule), metrics=metrics)
    pvals = [r["paired_p"] for r in paired if r["paired_p"] is not None]
    if len(pvals) != TESTS or len(choices) != len(ARMS)*len(DRAWS)*len(OFFSETS):
        raise ValueError("incomplete evaluation")
    report = dict(version=VERSION, protocol_sha256=SPEC_HASH, primary=spec["primary"], secondary=spec["secondary"],
                  interval=spec["common"], dates=[history[n-START]["current"]["date"] for n in spec["common"]],
                  n=len(DRAWS), offsets=len(OFFSETS), tests=TESTS, min_p=min(pvals),
                  min_adjusted=min(1.,TESTS*min(pvals)), reports=reports, research_only=True, production_promotion=False)
    return report, {"paths.csv": paths, "choices.csv": choices, "paired.csv": paired, "draws.csv": draws}


def save(folder, history):
    report, tables = replay(history)
    folder.mkdir(parents=True, exist_ok=False)
    for name, rows in tables.items():
        write_table(folder/name, rows)
    (folder/"summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)+"\n",
                                       encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage19", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    base.history_check(SOURCE()[0])
    report = save(args.out_dir, base.load(args.stage19))
    arm, key = report["primary"]
    print(json.dumps(report["reports"][arm]["metrics"][key], ensure_ascii=False))


if __name__ == "__main__":
    main()
