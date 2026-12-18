"""Observation-only priorities during the original #701 safety hold."""
import json
from datetime import datetime
from pathlib import Path

from research_cycle_provenance_recovery import check
from research.accuracy_extension_recovery import audit
from research_autonomy_orchestrator import QUEUE, REPORT, VERSION, JST, digest, task

BLOCK = "BLOCKED_MISSING_PREFROZEN_701"
DENIED = ("automated_model_training", "research_budget_override", "retroactive_future_freeze",
          "registered_oos_modification", "production_or_champion_update", "workflows_dispatched")


def build(proof, forward, publication, hashes, now):
    latest = proof["latest_resolved_round"]
    mode = proof["research_mode"]
    if (proof["status"] != BLOCK or proof["source_trusted"] is not True
            or proof["draw_csv_sha256"] != proof["guard_data_sha256"]
            or proof["new_optimizer_trials_authorized"] is not False
            or mode not in {"SEARCH", "VALIDATION_ONLY", "WAIT_FOR_NEW_DATA"}
            or forward["legacy_status"] != BLOCK or forward["latest"] != latest):
        raise ValueError("unverified source or legacy boundary")
    status = forward["status"]
    target = forward["pending_target"]
    if (status not in {"WAITING_FOR_RESULT", "READY_TO_GRADE"}
            or type(target) is not int or target != latest + int(status == "WAITING_FOR_RESULT")):
        raise ValueError("independent target mismatch")
    if any(publication.get(k) is not False for k in
           ("automatic_adoption", "production_changed", "future_registry_changed")):
        raise ValueError("unsafe bibliography")
    tasks = [
        task("KEEP_701_BLOCK", "block", "prospective_integrity", "oos_custodian",
             "旧検証の安全停止を維持", "第701回の事前凍結記録がありません。",
             "過去の採点・再凍結は禁止。独立検証と分けて管理します。", "legacy_status"),
        task("OBSERVE_FORWARD", "watch" if status == "READY_TO_GRADE" else "info",
             "prospective_integrity", "oos_custodian", f"独立検証・第{target}回",
             "事前凍結済み・結果待ち" if status == "WAITING_FOR_RESULT" else "独立検証の採点待ち",
             "専用処理の結果を確認します。予測優位性は未確立です。", "independent_audit"),
        task("OBSERVE_DOIS", "info", "bibliography", "literature_verifier",
             "文献の書誌情報を巡回照合", "監査記録の更新後は以前の一致判定を継承しません。",
             "CrossrefとOpenAlexで書誌情報を照合します。手法の採用は保留します。", "bibliography"),
    ]
    return dict(version=VERSION, observation_only=True, latest_source_round=latest,
                latest_audit_at_jst=now.isoformat(timespec="seconds"), source_two_verified=True,
                research_mode=mode, draw_history_sha256=proof["draw_csv_sha256"],
                input_evidence_sha256=hashes, tasks=tasks, top_priority=tasks[0]["code"],
                counts={p: sum(t["priority"] == p for t in tasks) for p in ("block","watch","info")},
                authority={"scope":"observation_only", **dict.fromkeys(DENIED, False)})


def run(root):
    out = root / "loto7_agent_output"
    files = {"source":out/"source_validation.json", "bibliography":out/"research_verified_publications.json",
             "guard":out/"research_cycle_guard.json", "draw":root/"loto7.csv"}
    def fingerprints():
        return {k:digest(p.read_bytes()) for k,p in files.items()}
    hashes = fingerprints()
    proof = check(root)
    if proof["status"] != BLOCK:
        raise ValueError("legacy boundary changed")
    forward, _ = audit(root)
    q = build(proof, forward, json.loads(files["bibliography"].read_bytes()), hashes, datetime.now(JST))
    if hashes != fingerprints() or hashes["draw"] != q["draw_history_sha256"]:
        raise ValueError("observation evidence changed")
    (out / QUEUE).write_text(json.dumps(q, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
    (out / REPORT).write_text("# 観察専用の研究優先順位\n\n" + "".join(
        f"- {t['title']} — {t['reason']} {t['next_step']}\n" for t in q["tasks"]), encoding="utf-8")


if __name__ == "__main__":
    run(Path.cwd())
