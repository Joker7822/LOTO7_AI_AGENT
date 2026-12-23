"""Commit ranking and allocation digests locally. Score only verified draws and official baselines."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from audit_ledger import active_prediction_rows
from research import overlap_forward as previous
from research import rank_tie_audit as model

prior = previous.prior
FILES = ("research/rank_tie_audit.py","research/rank_tie_forward.py")


def protocol():
    files = {path:hashlib.sha256(Path(path).read_bytes()).hexdigest() for path in FILES}
    return dict(version=model.VERSION,primary=model.PRIMARY,reference="current",
                objectives=["mean_rank","any_prize"],first=model.FIRST,last=model.LAST,code=files,
                research_only=True,issued=False,production_promotion=False)


def selections(prefix,earlier):
    target = len(prefix)+1
    if target!=earlier["target"]:
        raise ValueError("different target")
    orders,trace,layouts = model.forecast(prefix)
    fixed = [previous.model.VERSION,target,"fixed",previous.model.PATTERNS["fixed"],layouts["current"][0]]
    if prior.digest(fixed)!=earlier["hashes"]["fixed"]:
        raise ValueError("five-ticket baseline changed")
    ranks = {name:prior.digest([model.VERSION,target,name,"rank",order])
             for name,order in orders.items()}
    tickets = {name:prior.digest([model.VERSION,target,name,"layout",group,retry])
               for name,(group,retry) in layouts.items()}
    proof = dict(rank_hashes=ranks,ticket_hashes=tickets,trace_digest=prior.digest(trace),
                 prefix_digest=prior.digest(prefix),earlier_digest=prior.digest(earlier))
    return orders,layouts,proof


def commit(folder,earlier_path=None):
    source = Path("loto7_agent_output/source_validation.json")
    raw = source.read_bytes()
    rows,sha = model.source_study.source()
    target = len(rows)+1
    path = folder/f"rank_tie_{target}.json"
    if path.exists():
        raise FileExistsError(path)
    snapshot = json.loads(raw)
    schedule = snapshot["sources"]["official_schedule"]
    day = datetime.fromisoformat(schedule["date"]).date()
    if (schedule["round"]!=target or day<=datetime.fromisoformat(rows[-1]["抽せん日"]).date()
            or snapshot["verification_provenance"]["draw_csv_sha256"]!=sha):
        raise ValueError("invalid next draw or data hash")
    prior.before_cutoff(target,day,datetime.now(prior.JST))
    config = protocol()
    if earlier_path is None:
        with TemporaryDirectory() as temp:
            earlier = json.loads(previous.commit(Path(temp)).read_text(encoding="utf-8"))
    else:
        earlier = json.loads(earlier_path.read_text(encoding="utf-8"))
    origin = earlier["earlier"]["earlier"]["earlier"]["earlier"]
    if (earlier["scheduled"]!=schedule["date"] or earlier["target"]!=target
            or origin["source_sha256"]!=sha or origin["prefix_sha256"]!=prior.digest(rows)
            or previous.grade(earlier,rows,[])["status"]!="WAIT_FOR_RESULT"):
        raise ValueError("previous study differs")
    _,_,proof = selections(rows,earlier)
    if (source.read_bytes()!=raw or model.source_study.source()[1]!=sha or config!=protocol()
            or earlier["code"]!=previous.protocol()["code"]
            or not previous.earlier_code_matches(earlier["earlier"])):
        raise ValueError("source or program changed")
    now = datetime.now(prior.JST)
    prior.before_cutoff(target,day,now)
    if (now<datetime.fromisoformat(earlier["recorded_at_jst"])
            or now<datetime.fromisoformat(snapshot["checked_at_jst"])):
        raise ValueError("invalid timestamps")
    record = dict(**config,**proof,target=target,scheduled=day.isoformat(),
                  recorded_at_jst=now.isoformat(),earlier=earlier)
    folder.mkdir(parents=True,exist_ok=True)
    with path.open("x",encoding="utf-8") as f:
        json.dump(record,f,ensure_ascii=False,indent=2,allow_nan=False)
    return path


def grade(record,rows,issued):
    target,earlier = record["target"],record["earlier"]
    stamp = datetime.fromisoformat(record["recorded_at_jst"])
    prior.before_cutoff(target,datetime.fromisoformat(record["scheduled"]).date(),stamp)
    if (any(type(v)!=type(record.get(k)) or record[k]!=v for k,v in protocol().items())
            or not model.FIRST<=target<=model.LAST or target!=earlier["target"]
            or earlier["scheduled"]!=record["scheduled"] or len(rows)<target-1
            or stamp<datetime.fromisoformat(earlier["recorded_at_jst"])
            or prior.digest(earlier)!=record.get("earlier_digest")):
        raise ValueError("invalid research record")
    prefix = rows[:target-1]
    if prior.digest(prefix)!=record.get("prefix_digest"):
        raise ValueError("draw history changed")
    baseline = previous.grade(earlier,rows,issued)
    orders,layouts,proof = selections(prefix,earlier)
    if any(record.get(k)!=v for k,v in proof.items()):
        raise ValueError("ranking or ticket hash mismatch")
    if not baseline["scored"]:
        return baseline
    actual = rows[target-1]
    main = set(map(int,actual["本数字"].split()))
    y = np.array([int(n in main) for n in range(1,38)])
    ranks = {name:model.rank_stats(order,y) for name,order in orders.items()}
    results = {name:dict(retry=retry,**model.evaluate(group,actual)) for name,(group,retry) in layouts.items()}
    if any(results["current"][k]!=baseline["results"]["fixed"][k] for k in
           ("any_prize","main_ge4","main_ge5","ticket_grades","reference_yen")):
        raise ValueError("baseline result changed")
    return dict(target=target,status="SCORED",scored=True,ranks=ranks,tickets=results)


def progress(records,rows,issued):
    targets = [r["target"] for r in records]
    if not targets or len(set(targets))!=len(targets):
        raise ValueError("missing or duplicate registrations")
    results = [grade(r,rows,issued) for r in sorted(records,key=lambda v:v["target"])]
    done = [r for r in results if r["scored"]]
    totals = None
    if done:
        ranks,tickets = {},{}
        for name in model.ARMS:
            items = [r["ranks"][name] for r in done]
            ranks[name] = {k:sum(r[k] for r in items) for k in items[0]}
            ranks[name]["mean_rank"] = ranks[name]["rank_sum"]/(model.K*len(done))
        for name in model.TICKET_ARMS:
            items = [r["tickets"][name] for r in done]
            diffs = [r["tickets"][name]["any_prize"]-r["tickets"]["current"]["any_prize"] for r in done]
            cash = [r["reference_yen"] for r in items]
            tickets[name] = {k:sum(r[k] for r in items) for k in
                             ("any_prize","main_ge3","main_ge4","main_ge5","winning_tickets","retry")}
            tickets[name].update(rate=tickets[name]["any_prize"]/len(done),
                                 gained=diffs.count(1),lost=diffs.count(-1),
                                 reference_yen=None if None in cash else sum(cash))
        totals = dict(ranks=ranks,tickets=tickets)
    planned = range(model.FIRST,model.LAST+1)
    return dict(planned=len(planned),primary=model.PRIMARY,registered=len(records),scored=len(done),
                complete=len(done)==len(planned),pending=[r["target"] for r in results if not r["scored"]],
                missed=[n for n in planned if n<=len(rows) and n not in targets],
                unregistered_future=[n for n in planned if n>len(rows) and n not in targets],
                research_only=True,production_promotion=False,totals=totals,results=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=("commit","grade"))
    parser.add_argument("--folder",required=True,type=Path)
    parser.add_argument("--previous-record",type=Path)
    args = parser.parse_args()
    if args.mode=="commit":
        print(commit(args.folder,args.previous_record))
        return
    rows,sha = model.source_study.source()
    out = Path("loto7_agent_output")
    issued = active_prediction_rows(out/"predictions.csv",out/"prediction_corrections.csv")
    records = []
    for path in sorted(args.folder.glob("rank_tie_*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        if path.name!=f"rank_tie_{record['target']}.json":
            raise ValueError("record name differs")
        records.append(record)
    state = progress(records,rows,issued)
    if model.source_study.source()[1]!=sha:
        raise ValueError("source changed")
    print(json.dumps(state,ensure_ascii=False,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
