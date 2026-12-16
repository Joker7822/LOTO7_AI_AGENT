"""Independent, research-only 26-target R25/R100 protocol; no retrospective freeze."""
import argparse
import hashlib
import json
from datetime import datetime, time
from pathlib import Path

from first_prize_research import checked_source, sha_object, load_json, numbers, JST
from loto7_evolving_agent import walk_forward_evolve, final_score
from loto7_v2_runner import ModelConfig
from production_roi_cash35_v2 import training_arrays_from_canonical_rows
from production_roi_cooccurrence35_v4 import candidate_from_canonical_rows
from research.adaptive_rank_cash_mix import weighted_rank
from research.ranking_selection_diagnostics import frequency_ranking
from audit_ledger import grade_ticket
from roi_operational_risk import _cashflow_diagnostics, _paired_block_resampling

VERSION = "r25-prospective-v1"
FIRST, COUNT = 708, 26
LAST = FIRST + COUNT - 1
ARMS = ("R100", "R25")
CONFIG = dict(name="baseline", eta=3.0, decay=.995, expert_uniform_mix=.15,
              final_uniform_mix=.2, overlap_penalty=.65)
FILES = ("research/r25_prospective.py", "loto7_evolving_agent.py", "loto7_v2_runner.py",
         "production_roi_cash35_v2.py", "production_roi_cooccurrence35_v4.py",
         "research/roi_cash_agent_v2.py", "research/roi_cash_robust_v3.py",
         "research/roi_cash_cooccurrence_v4.py", "research/adaptive_rank_cash_mix.py",
         "research/ranking_selection_diagnostics.py", "balanced_uniform_portfolio.py",
         "combination_agent35_core.py", "first_prize_research.py", "audit_ledger.py",
         "production_disjoint35_policy.py", "roi_operational_risk.py",
         "roi_first_governance.py", "requirements-online-research.lock")


def blob_id(path):
    raw = path.read_bytes()
    return hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()


def registration(repo):
    obj = load_json(repo/"research/r25_oos/registration.json")
    if (obj.get("version"), obj.get("first_target"), obj.get("last_target"),
            obj.get("champion_config")) != (VERSION, FIRST, LAST, CONFIG):
        raise ValueError("registration mismatch")
    if obj.get("file_git_blobs") != {name: blob_id(repo/name) for name in FILES}:
        raise ValueError("registered algorithm dependency changed")
    return obj


def portfolios(history):
    h, _, _ = training_arrays_from_canonical_rows(history)
    config = ModelConfig(**CONFIG)
    bt = walk_forward_evolve(h, min_train=100, eta=config.eta, decay=config.decay,
                             expert_uniform_mix=config.expert_uniform_mix)
    q = final_score(h, bt, uniform_mix=config.final_uniform_mix)
    rank = sorted(range(1,38), key=lambda n: (-float(q[n-1]), n))
    mix = weighted_rank(rank, frequency_ranking(h), 25)
    result = {}
    for arm, order in zip(ARMS, (rank,mix)):
        tickets, _ = candidate_from_canonical_rows(history, order)
        tickets = [list(t) for t in tickets]
        if len(tickets)!=5 or any(len(t)!=7 for t in tickets) or sorted(n for t in tickets for n in t)!=sorted(order[:35]):
            raise ValueError("invalid research portfolio")
        result[arm] = tickets
    return result


def write_new(path, obj):
    with path.open("x", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
        f.write("\n")


def sealed(obj):
    return {**obj, "record_sha256": sha_object(obj)}


def check_record(obj):
    if obj.get("record_sha256") != sha_object({k:v for k,v in obj.items() if k!="record_sha256"}):
        raise ValueError("research record hash mismatch")


def validate_archive(folder, reg):
    freezes, grades = {}, {}
    for kind, result in (("freeze", freezes), ("grade", grades)):
        for path in folder.glob(f"{kind}_*.json"):
            obj = load_json(path)
            check_record(obj)
            target = obj.get("target")
            if (type(target) is not int or not FIRST<=target<=LAST
                or path.name != f"{kind}_{target}.json" or obj.get("registration_sha256") != sha_object(reg)
                or obj.get("version") != VERSION):
                raise ValueError("invalid research archive identity")
            result[target] = obj
    for target, obj in freezes.items():
        stamp = datetime.fromisoformat(obj["frozen_at_jst"])
        if (stamp.tzinfo is None or stamp.astimezone(JST).date().isoformat()!=obj["date"]
                or stamp.astimezone(JST).weekday()!=4 or not time(13)<=stamp.astimezone(JST).time()<time(17)
                or obj["training_rows"]!=target-1):
            raise ValueError("invalid freeze chronology")
    for target, obj in grades.items():
        if target not in freezes or obj["freeze_sha256"] != freezes[target]["record_sha256"]:
            raise ValueError("grade without matching freeze")
        for arm in ARMS:
            value = obj["payouts"][arm]
            if value is not None and (type(value) is not int or value<0):
                raise ValueError("invalid grade payout")
    return freezes, grades


def freeze(history, source, digest, folder, reg, now):
    local = now.astimezone(JST)
    target = len(history)+1
    if not FIRST<=target<=LAST:
        return "outside_fixed_cohort"
    schedule = source.get("sources",{}).get("official_schedule",{})
    if (local.weekday()!=4 or not time(13)<=local.time()<time(16,59)
            or schedule.get("round")!=target or schedule.get("date")!=local.date().isoformat()):
        return "outside_verified_predraw_window"
    path = folder/f"freeze_{target}.json"
    if path.exists():
        return "already_frozen"
    tickets = portfolios(history)
    write_new(path, sealed({"version":VERSION, "target":target, "date":schedule["date"],
        "registration_sha256":sha_object(reg), "training_rows":len(history),
        "prefix_sha256":sha_object(history), "csv_sha256":digest,
        "frozen_at_jst":local.isoformat(), "portfolio_sha256":sha_object(tickets)}))
    return "frozen_commitment"


def grade(history, folder, reg, freezes, grades):
    target = len(history)
    if target not in freezes or target in grades:
        return "no_current_ungraded_freeze"
    frozen = freezes[target]
    if frozen["date"]!=history[-1]["抽せん日"] or frozen["prefix_sha256"]!=sha_object(history[:-1]):
        raise ValueError("historical prefix or draw date changed after freeze")
    tickets = portfolios(history[:-1])
    if sha_object(tickets)!=frozen["portfolio_sha256"]:
        raise ValueError("committed research portfolio mismatch")
    row = history[-1]
    main, bonus = numbers(row["本数字"],7), numbers(row["ボーナス数字"],2)
    payouts = {}
    for arm in ARMS:
        values = []
        for ticket in tickets[arm]:
            _, _, label = grade_ticket(ticket,main,bonus)
            raw = str(row.get(label+"当選金額","")).replace(",","").replace("円","").strip()
            values.append(0 if label=="はずれ" else int(raw) if raw.isdecimal() else None)
        payouts[arm] = sum(values) if all(v is not None for v in values) else None
    write_new(folder/f"grade_{target}.json", sealed({"version":VERSION,"target":target,
        "registration_sha256":sha_object(reg), "freeze_sha256":frozen["record_sha256"],
        "actual_main":main, "actual_bonus":bonus, "tickets":tickets,
        "payouts":payouts, "verified_result_sha256":sha_object(row)}))
    return "graded_current_target"


def summary(freezes, grades):
    complete = all(target in grades and all( grades[target]["payouts"][a] is not None for a in ARMS)
                   for target in range(FIRST,LAST+1))
    result = {"first_target":FIRST,"last_target":LAST,"frozen":len(freezes),
              "graded":len(grades),"complete_cohort":complete,
              "authorizes_promotion":False,"actual_purchase_verified":False}
    if complete:
        cash={a:[grades[t]["payouts"][a] for t in range(FIRST,LAST+1)] for a in ARMS}
        result["final"]={"arms":{a:{"payout_yen":sum(v),"roi":sum(v)/(1500*COUNT),
                                   **_cashflow_diagnostics(v)} for a,v in cash.items()},
                         "paired_resampling":_paired_block_resampling(cash["R25"],cash["R100"])}
    return result


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--repo",type=Path,default=Path("."))
    p.add_argument("--mode",choices=("verify","freeze","grade"),required=True)
    a=p.parse_args()
    repo=a.repo
    folder=repo/"research/r25_oos"
    reg=registration(repo)
    freezes,grades=validate_archive(folder,reg)
    if a.mode!="verify":
        history,source,digest=checked_source(repo/"loto7.csv",repo/"loto7_agent_output/source_validation.json")
        if a.mode=="freeze":
            status=freeze(history,source,digest,folder,reg,datetime.now(JST))
        else:
            status=grade(history,folder,reg,freezes,grades)
        print(status)
        freezes,grades=validate_archive(folder,reg)
    print(json.dumps(summary(freezes,grades),allow_nan=False))


if __name__=="__main__":
    main()
