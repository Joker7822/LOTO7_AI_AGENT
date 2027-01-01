// Independent validation of public four-axis data. No execution or promotion authority.
export const WORKER_NAMES = Object.freeze({advanced_lab:"高度検証ラボ",always_on:"自律研究監査",accuracy_extension:"精度拡張・独立将来検証",pair_context:"ペア文脈研究",data_quality:"研究データ品質"});
export const AXIS_LABELS = Object.freeze({
  "UNCONFIRMED": "確認できません",
  "RUNNING": "実行中",
  "PENDING": "起動待ち",
  "RUN_OVERDUE": "実行時間超過",
  "SUCCESS": "実行成功",
  "FAILED": "実行失敗",
  "CANCELLED": "取消",
  "SKIPPED": "スキップ",
  "TIMED_OUT": "タイムアウト",
  "OTHER_CONCLUSION": "その他の終了状態",
  "SUCCESS_BUT_OVERDUE": "成功・次回実行遅延",
  "SOURCE_UNVERIFIED": "入力ソース未確認",
  "PROVENANCE_INVALID": "来歴検証異常",
  "BLOCKED_MISSING_PREFROZEN_701": "第701回の事前記録欠落で旧手順は終了",
  "WAIT_FOR_RESEARCH_GUARD": "研究ガード待ち",
  "WAIT_FOR_INDEPENDENT_SOURCE": "独立ソース待ち",
  "REFRESH_REGISTERED_SCIENCE": "登録済み研究の証拠更新待ち",
  "INVALID_SCIENTIFIC_REVIEW": "科学レビュー不整合",
  "READY_FOR_BOUNDED_RESEARCH": "制約付き研究の条件確認",
  "WAIT_FOR_NEW_DATA": "新しい検証済み結果待ち",
  "WAITING_FOR_RESULT": "事前凍結済み・結果待ち",
  "READY_TO_GRADE": "採点条件確認",
  "RECOVERY_EVIDENCE_INVALID": "回復証拠不整合",
  "RESEARCH_ONLY": "研究専用",
  "attention": "要点検",
  "checked_healthy": "品質点検済み",
  "healthy": "品質条件良好",
  "ok": "品質条件良好",
  "pass": "品質条件良好",
  "warning": "要注意",
  "blocked": "停止",
  "MISSING_OR_INVALID": "未取得・不正",
  "CURRENT": "最新データと一致",
  "STALE_SAFETY_HELD": "安全停止による据置",
  "STALE_OR_MISMATCHED": "古い・入力不一致",
  "CURRENT_PREFROZEN": "事前凍結済み",
  "GRADE_PENDING": "採点待ち",
  "FORECAST_SKILL_NOT_ESTABLISHED": "予測優位性未確立",
  "ORIGINAL_PROTOCOL_BLOCKED": "元の検証手順は停止",
  "PROSPECTIVE_MONITORING": "前向き検証中（優位性未確立）",
  "HISTORICAL_ONLY": "過去データの研究のみ",
  "EVIDENCE_NOT_CURRENT_OR_UNCONFIRMED": "根拠未確認",
  "NOT_A_FORECAST_TEST": "予測能力の検証対象外"
});
const GROUPS = {"OP":["UNCONFIRMED","RUNNING","PENDING","RUN_OVERDUE","SUCCESS","FAILED","CANCELLED","SKIPPED","TIMED_OUT","OTHER_CONCLUSION","SUCCESS_BUT_OVERDUE"],"SAFETY":["UNCONFIRMED","SOURCE_UNVERIFIED","PROVENANCE_INVALID","BLOCKED_MISSING_PREFROZEN_701","WAIT_FOR_RESEARCH_GUARD","WAIT_FOR_INDEPENDENT_SOURCE","REFRESH_REGISTERED_SCIENCE","INVALID_SCIENTIFIC_REVIEW","READY_FOR_BOUNDED_RESEARCH","WAIT_FOR_NEW_DATA","WAITING_FOR_RESULT","READY_TO_GRADE","RECOVERY_EVIDENCE_INVALID","RESEARCH_ONLY","attention","checked_healthy","healthy","ok","pass","warning","blocked"],"ARTIFACT":["MISSING_OR_INVALID","CURRENT","SOURCE_UNVERIFIED","STALE_SAFETY_HELD","STALE_OR_MISMATCHED","CURRENT_PREFROZEN","GRADE_PENDING","UNCONFIRMED"],"SCIENCE":["FORECAST_SKILL_NOT_ESTABLISHED","ORIGINAL_PROTOCOL_BLOCKED","PROSPECTIVE_MONITORING","UNCONFIRMED","HISTORICAL_ONLY","EVIDENCE_NOT_CURRENT_OR_UNCONFIRMED","NOT_A_FORECAST_TEST"]};
const keys = (v, expected) => v && typeof v==="object" && !Array.isArray(v) && Object.keys(v).length===expected.length && expected.every(k=>Object.hasOwn(v,k));
const code = (v,g) => GROUPS[g].includes(v);
const int = v => v===null || (Number.isSafeInteger(v)&&v>=0);
const num = v => v===null || (typeof v==="number"&&Number.isFinite(v)&&v>=0);
const date = (v,t) => v===null || (typeof v==="string" && /(?:Z|[+-]\d\d:\d\d)$/.test(v)&&Number.isFinite(Date.parse(v))&&Date.parse(v)<=t);
export function normalizeResearchHealth(value, timestamp, outdated, sourceRound){
  if(value==null)return {status:"unavailable"};
  if(value.version!=="dashboard-research-health-v1" || Date.parse(value.checked_at)!==timestamp.getTime() ||
    value.forecast_skill_established!==false || value.production_change_authorized!==false || value.new_trials_authorized!==false)
    return {status:"invalid"};
  if(outdated)return {status:"stale"};
  if(value.status==="unavailable")return {status:"unavailable"};
  if(value.status!=="available" || !Number.isSafeInteger(sourceRound) || value.latest_source_round!==sourceRound ||
    typeof value.source_trusted!=="boolean" || !keys(value.workers,Object.keys(WORKER_NAMES)))return {status:"invalid"};
  const workers=[];
  for(const name of Object.keys(WORKER_NAMES)){
    const r=value.workers[name], t=timestamp.getTime();
    const hours={advanced_lab:8,always_on:4,accuracy_extension:192,pair_context:36,data_quality:12}[name];
    const safetyKeys=name==="accuracy_extension"?["legacy","independent"]:["main"];
    const artifactKeys=name==="always_on"?["heartbeat","readiness","priority_queue"]:["main"];
    if(!keys(r,["operation","safety","artifact","science"]) ||
      !keys(r.operation,["status","run_id","created_at","tolerance_hours"]) ||
      !code(r.operation.status,"OP") || !int(r.operation.run_id) || r.operation.run_id===0 ||
      !date(r.operation.created_at,t) || r.operation.tolerance_hours!==hours ||
      (r.operation.status!=="UNCONFIRMED" && (!r.operation.run_id || !r.operation.created_at)) ||
      !keys(r.safety,safetyKeys) || !safetyKeys.every(k=>code(r.safety[k],"SAFETY")) ||
      !keys(r.artifact,artifactKeys) || !artifactKeys.every(k=>{
        const a=r.artifact[k];
        return keys(a,["status","round","pending_target","last_activity_at"])&&code(a.status,"ARTIFACT")&&
          int(a.round)&&int(a.pending_target)&&date(a.last_activity_at,t)&&
          (value.source_trusted || !["CURRENT","CURRENT_PREFROZEN","GRADE_PENDING"].includes(a.status));
      }) ||
      !keys(r.science,["status","verified_draws","current_e_value","threshold"]) || !code(r.science.status,"SCIENCE") ||
      !int(r.science.verified_draws) || !num(r.science.current_e_value) || !num(r.science.threshold))
      return {status:"invalid"};
    workers.push({name,...r,runUrl:r.operation.run_id?"https://github.com/Joker7822/LOTO7_AI_AGENT/actions/runs/"+r.operation.run_id:null});
  }
  return {status:"available", round:sourceRound, trusted:value.source_trusted, checkedAt:value.checked_at,workers};
}
