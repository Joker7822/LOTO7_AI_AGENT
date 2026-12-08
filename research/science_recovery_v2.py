"""Independent research-only recovery; never modifies legacy ledgers."""
import hashlib
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
import accuracy_extension_agent as candidate
import continuous_learning_agent as ledger
from joint_set_v2_signal_oos_guard import validate_trusted_source

JST = timezone(timedelta(hours=9))
FIRST = 707
def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()

def prepare(root, now):
    x, _, latest = ledger.validated_draws(root / "loto7.csv")
    source = root / "loto7_agent_output/source_validation.json"
    check = validate_trusted_source(root / "loto7.csv", source)
    schedule = json.loads(source.read_text())["sources"]["official_schedule"]
    target = latest + 1
    if not check["trusted"] or check["round"] != latest or target < FIRST or schedule["round"] != target:
        raise ValueError("untrusted or missing next schedule")
    deadline = datetime.fromisoformat(schedule["date"] + "T00:00:00+09:00")
    if now.tzinfo is None or now >= deadline:
        raise ValueError("freeze deadline passed")
    _, _, prediction = candidate.walk(x, last_n=1)
    record = {"version": "science-recovery-v2", "target_round": target,
              "frozen_at_jst": now.astimezone(JST).isoformat(),
              "deadline": deadline.isoformat(), "prediction": prediction,
              "algorithm": candidate.manifest(root),
              "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
              "history_sha256": hashlib.sha256((root / "loto7.csv").read_bytes()).hexdigest(),
              "alpha": 0.05, "threshold": 20, "initial_e": 1,
              "research_only": True, "production_promotion": False}
    record["sha256"] = digest(record)
    return record

if __name__ == "__main__":
    print(json.dumps(prepare(Path("."), datetime.now(JST)), indent=2, allow_nan=False))
