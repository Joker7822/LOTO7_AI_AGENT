"""Local commitments for the 36 five-ticket comparisons. No future numbers are published."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from audit_ledger import active_prediction_rows
from research import rank_tie_forward as previous
from research import rank_allocation as model

prior = previous.prior
FILES = ("research/rank_allocation.py","research/rank_allocation_forward.py")


def protocol():
    files = {path:hashlib.sha256(Path(path).read_bytes()).hexdigest() for path in FILES}
    return dict(version=model.VERSION,primary=model.PRIMARY,reference=model.REFERENCE,
                objectives=list(model.METRICS),first=model.FIRST,last=model.LAST,code=files,
                research_only=True,issued=False,production_promotion=False)


def selections(prefix,earlier):
    target = len(prefix)+1
    if target!=earlier["target"]:
        raise ValueError("different target")
    orders,options = model.forecast(prefix)
    for rank,old in model.RANK_KEYS.items():
        original = options[f"{rank}_fixed_v4"]
        layout = [previous.model.VERSION,target,old,"layout",original["tickets"],original["retry"]]
        order = [previous.model.VERSION,target,old,"rank",orders[old]]
        if (prior.digest(layout)!=earlier["ticket_hashes"][old]
                or prior.digest(order)!=earlier["rank_hashes"][old]):
            raise ValueError("stage 8 rankings or reference layouts differ")
    hashes = {k:prior.digest([model.VERSION,target,k,options[k]]) for k in model.ARMS}
    return options,dict(hashes=hashes,prefix_digest=prior.digest(prefix),earlier_digest=prior.digest(earlier))


def commit(folder,earlier_path=None):
    source = Path("loto7_agent_output/source_validation.json")
    raw = source.read_bytes()
    rows,sha = model.previous.source_study.source()
    target = len(rows)+1
    path = folder/f"allocation_{target}.json"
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
    origin = earlier
    for _ in range(5):
        origin = origin["earlier"]
    if (earlier["scheduled"]!=schedule["date"] or earlier["target"]!=target
            or origin["source_sha256"]!=sha or origin["prefix_sha256"]!=prior.digest(rows)
            or previous.grade(earlier,rows,[])["status"]!="WAIT_FOR_RESULT"):
        raise ValueError("previous study differs")
    _,proof = selections(rows,earlier)
    if (source.read_bytes()!=raw or model.previous.source_study.source()[1]!=sha or config!=protocol()
            or earlier["code"]!=previous.protocol()["code"]
            or earlier["earlier"]["code"]!=previous.previous.protocol()["code"]
            or not previous.previous.earlier_code_matches(earlier["earlier"]["earlier"])):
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
    options,proof = selections(prefix,earlier)
    if any(record.get(k)!=v for k,v in proof.items()):
        raise ValueError("ranking or ticket hash mismatch")
    if not baseline["scored"]:
        return baseline
    actual = rows[target-1]
    results = {k:model.score(k,options[k],actual) for k in model.ARMS}
    for rank,old in model.RANK_KEYS.items():
        reference = results[f"{rank}_fixed_v4"]
        if any(reference[k]!=baseline["tickets"][old][k] for k in
               ("any_prize","main_ge4","main_ge5","ticket_grades","reference_yen","excluded_pair")):
            raise ValueError("reference result differs")
    return dict(target=target,status="SCORED",scored=True,results=results)


def progress(records,rows,issued):
    targets = [r["target"] for r in records]
    if not targets or len(set(targets))!=len(targets):
        raise ValueError("missing or duplicate registrations")
    results = [grade(r,rows,issued) for r in sorted(records,key=lambda v:v["target"])]
    done = [r for r in results if r["scored"]]
    totals = None
    if done:
        ref = [r["results"][model.REFERENCE] for r in done]
        totals = {k:model.totals([r["results"][k] for r in done],ref) for k in model.ARMS}
    planned = range(model.FIRST,model.LAST+1)
    return dict(planned=len(planned),primary=model.PRIMARY,registered=len(records),scored=len(done),
                reference=model.REFERENCE,complete=len(done)==len(planned),pending=[r["target"] for r in results if not r["scored"]],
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
    rows,sha = model.previous.source_study.source()
    out = Path("loto7_agent_output")
    issued = active_prediction_rows(out/"predictions.csv",out/"prediction_corrections.csv")
    records = []
    for path in sorted(args.folder.glob("allocation_*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        if path.name!=f"allocation_{record['target']}.json":
            raise ValueError("record name differs")
        records.append(record)
    state = progress(records,rows,issued)
    if model.previous.source_study.source()[1]!=sha:
        raise ValueError("source changed")
    print(json.dumps(state,ensure_ascii=False,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
