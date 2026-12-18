"""Shared read-only identity checks for observation-only reports."""
from hashlib import sha256


def recovery_digest(out):
    """Include append, deletion and replacement of independent grade/freeze records."""
    h = sha256()
    for path in sorted(out.glob("science_recovery_v2_*.json")):
        h.update(path.name.encode("utf-8") + b"\0" + sha256(path.read_bytes()).digest())
    return h.hexdigest()


def observation_matches(root, record):
    auth = record.get("authority")
    scoped = isinstance(auth, dict) and auth.get("scope") == "observation_only"
    if not scoped and "observation_only" not in record:
        return True  # Standard research plans use their existing validation.
    hashes = record.get("input_evidence_sha256")
    if not scoped or record.get("observation_only") is not True or not isinstance(hashes, dict):
        return False
    out = root / "loto7_agent_output"
    paths = {"source": out / "source_validation.json",
             "bibliography": out / "research_verified_publications.json",
             "guard": out / "research_cycle_guard.json", "draw": root / "loto7.csv"}
    try:
        return (record.get("draw_history_sha256") == hashes.get("draw")
                and hashes.get("recovery") == recovery_digest(out)
                and all(hashes.get(k) == sha256(p.read_bytes()).hexdigest() for k,p in paths.items()))
    except OSError:
        return False
