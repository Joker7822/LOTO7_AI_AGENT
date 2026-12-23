"""Research records only: compare 21 allocations without publishing prospective numbers."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from audit_ledger import active_prediction_rows
from research import role_mix_forward as previous
from research import role_budget as model

prior = previous.prior
FILES = ("research/role_budget.py","research/role_budget_forward.py")


def protocol():
    files = {path:hashlib.sha256(Path(path).read_bytes()).hexdigest() for path in FILES}
    return dict(version=model.VERSION,primary=model.PRIMARY,reference="fixed",
                first=model.FIRST,last=model.LAST,code=files,
                research_only=True,issued=False,production_promotion=False)


def selections(prefix,earlier):
    target = len(prefix)+1
    if target != earlier["target"]:
        raise ValueError("different target")
    options,choice,_ = model.forecast(prefix)
    for name in model.CONTROLS:
        tickets,_,moves,_ = options[name]
        if prior.digest([model.prior.VERSION,target,name,tickets,moves]) != earlier["hashes"][name]:
            raise ValueError("control mismatch")
    hashes = {name:prior.digest([model.VERSION,target,name,choice,*value])
              for name,value in options.items()}
    return options,dict(selected=choice,hashes=hashes,earlier_digest=prior.digest(earlier))


def commit(folder,earlier_path=None):
    source = Path("loto7_agent_output/source_validation.json")
    raw = source.read_bytes()
    rows,sha = model.prior.old.source()
    target = len(rows)+1
    path = folder/f"budget_{target}.json"
    if path.exists():
        raise FileExistsError(path)
    snapshot = json.loads(raw)
    schedule = snapshot["sources"]["official_schedule"]
    day = datetime.fromisoformat(schedule["date"]).date()
    if (schedule["round"]!=target or day<=datetime.fromisoformat(rows[-1]["抽せん日"]).date()
            or snapshot["verification_provenance"]["draw_csv_sha256"]!=sha):
        raise ValueError("unexpected next draw")
    prior.before_cutoff(target,day,datetime.now(prior.JST))
    config = protocol()
    if earlier_path is None:
        with TemporaryDirectory() as temp:
            earlier = json.loads(previous.commit(Path(temp)).read_text(encoding="utf-8"))
    else:
        earlier = json.loads(earlier_path.read_text(encoding="utf-8"))
    if (earlier["scheduled"]!=schedule["date"] or earlier["target"]!=target
            or earlier["earlier"]["earlier"]["source_sha256"]!=sha
            or previous.grade(earlier,rows,[])["status"]!="WAIT_FOR_RESULT"):
        raise ValueError("previous study differs")
    _, proof = selections(rows,earlier)
    if (source.read_bytes()!=raw or model.prior.old.source()[1]!=sha or config!=protocol()
            or previous.identity()!=earlier["code"] or previous.previous.identity()!=earlier["earlier"]["code"]
            or prior.code_identity()!=earlier["earlier"]["earlier"]["code_sha256"]):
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
    target, earlier = record["target"],record["earlier"]
    stamp = datetime.fromisoformat(record["recorded_at_jst"])
    prior.before_cutoff(target,datetime.fromisoformat(record["scheduled"]).date(),stamp)
    if (any(type(v)!=type(record.get(k)) or record[k]!=v for k,v in protocol().items())
            or not model.FIRST<=target<=model.LAST or target!=earlier["target"]
            or earlier["scheduled"]!=record["scheduled"] or len(rows)<target-1
            or stamp<datetime.fromisoformat(earlier["recorded_at_jst"])
            or prior.digest(earlier)!=record.get("earlier_digest")):
        raise ValueError("invalid research record")
    baseline = previous.grade(earlier,rows,issued)
    options,proof = selections(rows[:target-1],earlier)
    if any(record.get(k)!=v for k,v in proof.items()):
        raise ValueError("allocation or hash mismatch")
    if not baseline["scored"]:
        return baseline
    scores = {name:model.grade(group,rows[target-1]) for name,(group,*_) in options.items()}
    for name in model.CONTROLS:
        if any(scores[name][k]!=v for k,v in baseline["results"][name].items()):
            raise ValueError("historical reference score differs")
    return dict(target=target,status="SCORED",scored=True,selected=record["selected"],results=scores)


def progress(records,rows,issued):
    targets = [r["target"] for r in records]
    if not targets or len(set(targets))!=len(targets):
        raise ValueError("missing or duplicate registrations")
    results = [grade(r,rows,issued) for r in sorted(records,key=lambda v:v["target"])]
    done = [r for r in results if r["scored"]]
    totals = None
    if done:
        totals = {}
        for name in model.ARMS:
            pairs = [(r["results"][name],r["results"]["fixed"]) for r in done]
            totals[name] = {k:sum(x[k] for x,_ in pairs)
                            for k in (*model.METRICS,"reference_yen","capped_yen")}
            totals[name].update(gained=sum(x["any_prize"]>y["any_prize"] for x,y in pairs),
                                lost=sum(x["any_prize"]<y["any_prize"] for x,y in pairs))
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
    rows,sha = model.prior.old.source()
    out = Path("loto7_agent_output")
    issued = active_prediction_rows(out/"predictions.csv",out/"prediction_corrections.csv")
    records = []
    for path in sorted(args.folder.glob("budget_*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        if path.name!=f"budget_{record['target']}.json":
            raise ValueError("record name differs")
        records.append(record)
    state = progress(records,rows,issued)
    if model.prior.old.source()[1]!=sha:
        raise ValueError("source changed")
    print(json.dumps(state,ensure_ascii=False,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
