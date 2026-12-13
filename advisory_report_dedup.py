"""Retain byte-identical advisory pairs when a fresh evaluation is equivalent.

Never skips the evaluation or changes scientific/production ledgers.
The old pair remains an honest record of its original check time. A heartbeat
forces publication at most six hours after that saved check on the next run.
"""
from __future__ import annotations

import argparse
import json
import os
import re
from datetime import datetime, timedelta
from pathlib import Path

MAX_AGE = timedelta(hours=6)
SPECS = {
    "council": ("agent_role_council_summary.json", "agent_role_council_report.md", "checked_at_jst"),
    "watch": ("watch_auto_improvement_report.json", "watch_auto_improvement_report.md", "checked_at_utc"),
}


def stamp(value):
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("timezone required")
    return dt


def semantic(report, kind):
    _, _, timestamp = SPECS[kind]
    result = dict(report)
    result.pop(timestamp)
    if kind == "watch":
        # The raw council hash binds the actual timestamped review. Do not
        # ignore it unless the complete timestamp-free council hash is present.
        if not re.fullmatch(r"[0-9a-f]{64}", result.get("council_semantic_sha256", "")):
            raise ValueError("missing semantic council evidence")
        if not re.fullmatch(r"[0-9a-f]{64}", result.get("council_report_sha256", "")):
            raise ValueError("missing raw council evidence hash")
        stamp(result["council_checked_at_jst"])
        result.pop("council_checked_at_jst")
        result.pop("council_report_sha256")
    return result


def retain(previous, fresh, kind):
    try:
        timestamp = SPECS[kind][2]
        age = stamp(fresh[timestamp])-stamp(previous[timestamp])
        return timedelta(0) <= age < MAX_AGE and semantic(previous,kind)==semantic(fresh,kind)
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
        return False


def publish(kind, fresh_dir, output_dir, render):
    json_name, md_name, timestamp = SPECS[kind]
    fresh_json=(fresh_dir/json_name).read_bytes()
    fresh_md=(fresh_dir/md_name).read_bytes()
    fresh=json.loads(fresh_json)
    if not isinstance(fresh,dict):
        raise ValueError("fresh report must be an object")
    stamp(fresh[timestamp])
    semantic(fresh,kind)
    if fresh_md != render(fresh).encode("utf-8"):
        raise ValueError("fresh advisory markdown disagrees with JSON")
    try:
        previous=json.loads((output_dir/json_name).read_bytes())
        old_md=(output_dir/md_name).read_bytes()
        same=retain(previous,fresh,kind) and old_md==render(previous).encode("utf-8")
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        same=False
    if not same:
        output_dir.mkdir(parents=True,exist_ok=True)
        (output_dir/json_name).write_bytes(fresh_json)
        (output_dir/md_name).write_bytes(fresh_md)
    return {"status":"UNCHANGED_EVIDENCE_RETAINED" if same else "REFRESHED_REPORT",
            "kind":kind,"actual_check_time":fresh[timestamp],
            "saved_report_time":previous[timestamp] if same else fresh[timestamp],
            "overall":fresh.get("overall",fresh.get("status"))}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--kind",choices=tuple(SPECS),required=True)
    parser.add_argument("--fresh-dir",type=Path,required=True)
    parser.add_argument("--output-dir",type=Path,required=True)
    args=parser.parse_args()
    if args.fresh_dir.resolve()==args.output_dir.resolve():
        raise ValueError("fresh evaluation must be in a separate directory")
    if args.kind=="council":
        from agent_role_council import render_report as render
    else:
        from watch_auto_improvement import markdown as render
    result=publish(args.kind,args.fresh_dir,args.output_dir,render)
    print(json.dumps(result,ensure_ascii=False,sort_keys=True))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as file:
            file.write("\nAdvisory persistence: **"+result["status"]+"**\n\n")
            file.write("- Fresh check: "+result["actual_check_time"]+"\n")
            file.write("- Saved check: "+result["saved_report_time"]+"\n")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
