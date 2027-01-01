import { normalizeResearchHealth } from "./research-health.mjs?v=20261218-four-axis";
// A single, committed main-branch snapshot eliminates mixed-time JSON reads.
// GitHub Actions state itself is sampled, so the UI never claims real-time liveness.
export const SNAPSHOT_VERSION = "loto7-ops-snapshot-v1";
// Prefer the Pages-served JSON on the same origin as the dashboard. It works
// even when a browser blocks third-party raw.githubusercontent.com requests.
// The raw GitHub file is a read-only mirror for deployment lag or HTTP errors.
export const SNAPSHOT_URL = new URL("./data/dashboard_snapshot.json", import.meta.url).href;
export const SNAPSHOT_MIRROR_URL = "https://raw.githubusercontent.com/Joker7822/LOTO7_AI_AGENT/main/docs/data/dashboard_snapshot.json";
export const WORKFLOW_HEALTH = Object.freeze({
  ok: "成功", running: "実行中", warning: "要確認",
  block: "失敗", unknown: "未取得"
});

function parseDate(value) {
  if (typeof value !== "string") return null;
  const d = new Date(value);
  return Number.isFinite(d.getTime()) ? d : null;
}
function finite(value) {
  return typeof value === "number" && Number.isFinite(value);
}
export function normalizeScientificValidation(value) {
  if (!value || value.status === "not_yet_published") {
    return {status:"not_yet_published",futureDraws:null};
  }
  if (value.status !== "verified_diagnostic_only") {
    return {
      status:"stale_or_mismatched_evidence",futureDraws:null,
      blocker:["missing_original_prefrozen_701","independent_review_pending"].includes(value.blocker) ? value.blocker : null
    };
  }
  const valid = n => typeof n === "number" && Number.isFinite(n);
  const tail = value.future_e_series;
  const n = value.future_draws;
  const independent = value.candidate_protocol === "independent_707_start";
  const start = independent ? 707 : 701;
  if ((!independent && value.candidate_protocol !== undefined && value.candidate_protocol !== "predeclared_701_start") ||
      value.promotion_eligible !== false ||
      !Number.isInteger(n) || n < 0 || !Array.isArray(tail) ||
      tail.length !== n || !valid(value.future_current_e) ||
      !valid(value.future_max_e) || !valid(value.future_threshold) ||
      value.future_current_e <= 0 || value.future_max_e < 1 ||
      value.future_threshold <= 1 ||
      value.future_max_e < value.future_current_e - 1e-8 ||
      value.future_threshold_crossed !== (value.future_max_e >= value.future_threshold) ||
      value.historical_matched_fair_worlds !== 32 ||
      !valid(value.historical_selection_adjusted_p_exploratory_only) ||
      value.historical_selection_adjusted_p_exploratory_only < 0 ||
      value.historical_selection_adjusted_p_exploratory_only > 1 ||
      !valid(value.original_four_top7) || !valid(value.candidate_five_top7) ||
      !valid(value.original_four_log_edge) || !valid(value.candidate_five_log_edge)) {
    throw new Error("高度な研究指標の整合性を確認できません");
  }
  const ci = value.historical_paired_block_ci || {};
  if (!valid(ci.low95) || !valid(ci.high95) || ci.low95 > ci.high95) {
    throw new Error("時系列bootstrapの研究区間が不正です");
  }
  const series = tail.map((d,i) => {
    if (!Number.isInteger(d.round) || d.round !== start + i ||
        !valid(d.e_value) || d.e_value <= 0) {
      throw new Error("将来e値の回別整合性が不正です");
    }
    return {round:d.round,e_value:d.e_value};
  });
  if (independent && (n < 1 || value.history_round_end !== start + n - 1 ||
      value.history_round_start !== value.history_round_end - 59 ||
      value.pending_target !== start + n || !/^\d{4}-\d{2}-\d{2}$/.test(value.pending_date) ||
      series[n - 1].e_value !== value.future_current_e || value.future_threshold !== 20 ||
      series.reduce((peak, d) => Math.max(peak,d.e_value),1) !== value.future_max_e)) {
    throw new Error("第707回以降の独立検証と集計値が一致しません");
  }
  return {
    status:"verified_diagnostic_only",
    independent,
    pendingTarget:independent ? value.pending_target : null,
    pendingDate:independent ? value.pending_date : null,
    futureDraws:n,
    eValue:value.future_current_e,
    maxE:value.future_max_e,
    threshold:value.future_threshold,
    thresholdCrossed:value.future_threshold_crossed,
    originalTop7:value.original_four_top7,
    candidateTop7:value.candidate_five_top7,
    originalLog:value.original_four_log_edge,
    candidateLog:value.candidate_five_log_edge,
    nullWorlds:value.historical_matched_fair_worlds,
    adjustedExploratoryP:value.historical_selection_adjusted_p_exploratory_only,
    pairedCI:{low95:ci.low95,high95:ci.high95},
    series,
  };
}

export function normalizeAlwaysOnActivity(value, now = new Date()) {
  if (!value || value.status === "not_yet_started") {
    return {status:"not_yet_started",papers:[],sequence:0};
  }
  if (!["active_bounded_research","online_unavailable","stale_historical_activity",
         "registered_science_blocked_observational_audit"].includes(value.status) ||
      value.promotion_authorized !== false ||
      (value.observation_only === true &&
        value.registered_science_status !== "BLOCKED_MISSING_PREFROZEN_701") ||
      (value.status === "registered_science_blocked_observational_audit" &&
        value.observation_only !== true) ||
      !Number.isInteger(value.sequence) || value.sequence < 1 ||
      !Array.isArray(value.papers) || !Array.isArray(value.review_notes) ||
      typeof value.last_activity_jst !== "string") {
    return {status:"invalid_or_unsafe",papers:[],sequence:0};
  }
  const ageHours=(now.getTime()-new Date(value.last_activity_jst).getTime())/3600000;
  if (!Number.isFinite(ageHours)) return {status:"invalid_or_unsafe",papers:[],sequence:0};
  const papers=value.papers.slice(0,8).map(p=>{
    const link=typeof p.url === "string" && /^https:\/\/doi\.org\/10\.\d{4,9}\/[a-z0-9._;():%/-]+$/i.test(p.url) ? p.url : null;
    if (!link || p.review_status!=="unreviewed" ||
        typeof p.title!=="string" || p.title.length>200 || !Number.isInteger(p.year)) {
      return null;
    }
    return {title:p.title,year:p.year,url:link,reviewStatus:"unreviewed"};
  }).filter(Boolean);
  return {
    status:value.status,
    observationOnly:value.observation_only === true,
    registeredScienceStatus:value.observation_only === true ? "BLOCKED_MISSING_PREFROZEN_701" :
      value.registered_science_status === "independent_707_start" ? "independent_707_start" : null,
    stale:ageHours>2.5 || ageHours < -1 || value.status==="stale_historical_activity",
    sequence:value.sequence,
    lastActivity:value.last_activity_jst,
    activity:String(value.current_activity||"").slice(0,150),
    phase:String(value.current_phase||"").slice(0,60),
    researchMode:String(value.research_mode||"").slice(0,40),
    searchStatus:String(value.online_search_status||"").slice(0,80),
    papers,
    reviewNotes:value.review_notes.slice(0,6).map(n=>String(n).slice(0,160))
  };
}

export function normalizeIssuedPrediction(value) {
  if (!value || value.status === "not_published") {
    return {status:value?"not_published":"unavailable",tickets:[],lastVerified:null,currentResult:null};
  }
  const validNumbers=(nums, size)=>Array.isArray(nums) && nums.length===size &&
    nums.every((n,i)=>Number.isInteger(n) && n>=1 && n<=37 && (i===0 || nums[i-1]<n));
  const dateOk=t=>typeof t==="string" && /^\d{4}-\d\d-\d\d$/.test(t);
  const timeOk=t=>typeof t==="string" && !Number.isNaN(Date.parse(t)) && /[+-]\d\d:\d\d$/.test(t);
  if(value.version!=="issued-production-forecast-public-v1" ||
     value.status!=="published" ||
     value.no_future_oos_vectors!==true || value.accuracy_claim!==false ||
     value.exposure!=="publicly_issued_production_only" ||
     !Number.isInteger(value.target_round) || value.target_round<1 ||
     value.source_base_round!==value.target_round-1 ||
     !dateOk(value.draw_date) || !timeOk(value.published_at_jst) ||
     typeof value.model!=="string" || !/^[A-Za-z0-9._+-]{1,150}$/.test(value.model) ||
     !Array.isArray(value.tickets) || value.tickets.length!==5) {
    throw new Error("公開済みProduction予測の整合性を確認できません");
  }
  // From draw 702, the Production model version contains a separate
  // geometry policy suffix. Refuse incorrect labels or overlapping tickets.
  if (value.target_round>=702) {
    const suffix=value.model.split("+").at(-1);
    const legacy="production-disjoint35-layout-v1";
    const allowed=value.target_round>=705
      ? [legacy,"production-ai-ranked-disjoint35-layout-v1",
         "production-ai-ranked35-pairwise-combination-v1",
         "production-ai-ranked35-roi-cash-v2"]
      : [legacy];
    if (value.target_round>=706) allowed.push("production-ai-ranked35-roi-cooccurrence-v4");
    if (!value.model.includes("+") || !allowed.includes(suffix)) {
      throw new Error("第702回以降のProduction配置方式が不正です");
    }
  }
  const tickets=value.tickets.map((t,i)=>{
    if(t.ticket!==i+1 || !validNumbers(t.numbers,7)){
      throw new Error("公開予測の口数・数字が不正です");
    }
    return {ticket:t.ticket,numbers:[...t.numbers]};
  });
  if (value.target_round>=702 &&
      new Set(tickets.flatMap(t=>t.numbers)).size!==35) {
    throw new Error("第702回以降の5口35数字に重複があります");
  }
  const prize=(main,bonus)=>main===7?"1等":main===6&&bonus>=1?"2等":
    main===6?"3等":main===5?"4等":main===4?"5等":
    main===3&&bonus>=1?"6等":"はずれ";
  const gradeResult=(result,round,historical=false)=>{
    if(result==null)return null;
    if(result.round!==round || !dateOk(result.date) ||
       !validNumbers(result.main,7) || !validNumbers(result.bonus,2) ||
       result.bonus.some(n=>result.main.includes(n)) ||
       !Array.isArray(result.tickets) || result.tickets.length!==5 ||
       (historical && result.source_verification!=="verified_two_result_sources")) {
      throw new Error("公開済み予測の当選照合根拠が不正です");
    }
    // Compatibility with older valid public snapshots, which omitted the
    // historical prediction numbers. New snapshots include all five so the
    // browser can independently recompute the score of archived tickets.
    const hasHistoricalNumbers=historical && result.tickets.some(t=>t.numbers!==undefined);
    if(hasHistoricalNumbers && !result.tickets.every(t=>validNumbers(t.numbers,7))){
      throw new Error("過去の公開予測の数字が不正です");
    }
    if(historical && result.issued_at_jst!==undefined){
      const issued=Date.parse(result.issued_at_jst);
      const cutoff=Date.parse(result.date+"T20:00:00+09:00");
      if(!timeOk(result.issued_at_jst) || !(issued<cutoff)){
        throw new Error("過去の公開予測が抽せん前に発行されていません");
      }
    }
    const checked=result.tickets.map((t,i)=>{
      if(t.ticket!==i+1 || !Number.isInteger(t.main_hits) ||
         !Number.isInteger(t.bonus_hits) ||
         t.main_hits<0 || t.main_hits>7 || t.bonus_hits<0 || t.bonus_hits>2 ||
         t.grade!==prize(t.main_hits,t.bonus_hits)){
        throw new Error("公開済み予測の当選結果が不正です");
      }
      const numbers=historical&&hasHistoricalNumbers?t.numbers:
        historical?null:tickets[i].numbers;
      if(numbers){
        const mh=numbers.filter(n=>result.main.includes(n)).length;
        const bh=numbers.filter(n=>result.bonus.includes(n)).length;
        if(mh!==t.main_hits || bh!==t.bonus_hits){
          throw new Error("当選結果が公開予測と不一致です");
        }
      }
      return {ticket:t.ticket,mainHits:t.main_hits,bonusHits:t.bonus_hits,
              grade:t.grade,numbers:numbers?[...numbers]:null};
    });
    return {round:result.round,date:result.date,main:[...result.main],
            bonus:[...result.bonus],tickets:checked,
            issuedAt:historical?(result.issued_at_jst||null):null};
  };
  const currentResult=gradeResult(value.current_result,value.target_round);
  if(!["awaiting_independently_verified_draw","independently_verified"].includes(value.result_status) ||
      (value.result_status==="independently_verified")!==Boolean(currentResult)){
    throw new Error("公開済み予測の結果検証状態が不正です");
  }
  const historicalRound=value.latest_verified?.round;
  if(value.latest_verified && (!Number.isInteger(historicalRound) ||
      historicalRound<1 || historicalRound>value.target_round)){
    throw new Error("公開済み過去予測の回別が不正です");
  }
  const lastVerified=value.latest_verified
    ? gradeResult(value.latest_verified,historicalRound,true) : null;
  if(lastVerified && currentResult && lastVerified.round===value.target_round &&
      lastVerified.tickets.some((t,i)=>t.mainHits!==currentResult.tickets[i].mainHits ||
        t.bonusHits!==currentResult.tickets[i].bonusHits || t.grade!==currentResult.tickets[i].grade)){
    throw new Error("現在と過去の公開予測照合結果が一致しません");
  }
  return {
    status:"published",targetRound:value.target_round,drawDate:value.draw_date,
    publishedAt:value.published_at_jst,model:value.model,
    tickets,resultStatus:value.result_status,currentResult,lastVerified,
  };
}

// Recovery is deliberately NOT normalized as a formally issued forecast.
export function normalizeRecoveredPrediction(value, source) {
  const empty={status:"not_available",tickets:[]};
  if(value==null || value.status==="not_available")return empty;
  const invalid={status:"inconsistent",tickets:[]};
  if(value.status!=="verified_recovered_unissued" || value.version!=="recovered-unissued-result-public-v1" ||
     value.officially_issued!==false || value.purchase_verified!==false ||
     value.excluded_from_formal_issued_roi!==true || value.excluded_from_prospective_oos!==true ||
     source?.status!=="ok" || source?.verification!=="verified_two_result_sources" ||
     !Number.isInteger(value.round) || value.round<702 || !Number.isInteger(source.latest?.round) ||
     value.round>source.latest.round || !/^\d{4}-\d\d-\d\d$/.test(value.draw_date) ||
     !Array.isArray(value.tickets) || value.tickets.length!==5 || value.reference_cost_yen!==1500) return invalid;
  const valid=(ns,n)=>Array.isArray(ns)&&ns.length===n&&ns.every((v,i)=>Number.isInteger(v)&&v>=1&&v<=37&&(!i||ns[i-1]<v));
  if(!valid(value.main,7)||!valid(value.bonus,2)||value.bonus.some(n=>value.main.includes(n)))return invalid;
  if(value.round===source.latest.round&&(value.draw_date!==source.latest.date||
      JSON.stringify(value.main)!==JSON.stringify(source.latest.main)||JSON.stringify(value.bonus)!==JSON.stringify(source.latest.bonus)))return invalid;
  const cutoff=Date.parse(value.draw_date+"T18:00:00+09:00");
  const made=Date.parse(value.generated_at_jst), registered=Date.parse(value.registered_at_jst);
  if(!/[+-]\d\d:\d\d$/.test(value.generated_at_jst)||!/[+-]\d\d:\d\d$/.test(value.registered_at_jst)||
      !(made<cutoff&&cutoff<=registered))return invalid;
  let payout=0;const seen=new Set();
  for(let i=0;i<5;i++){
    const t=value.tickets[i];
    if(!t||t.ticket!==i+1||!valid(t.numbers,7)||t.numbers.some(n=>seen.has(n)))return invalid;
    t.numbers.forEach(n=>seen.add(n));
    const mh=t.numbers.filter(n=>value.main.includes(n)).length,bh=t.numbers.filter(n=>value.bonus.includes(n)).length;
    const g=mh===7?"1等":mh===6&&bh?"2等":mh===6?"3等":mh===5?"4等":mh===4?"5等":mh===3&&bh?"6等":"はずれ";
    if(t.main_hits!==mh||t.bonus_hits!==bh||t.grade!==g||!Number.isSafeInteger(t.reference_payout_yen)||
       t.reference_payout_yen<0||(g==="はずれ"&&t.reference_payout_yen!==0))return invalid;
    payout+=t.reference_payout_yen;
  }
  if(seen.size!==35||!Number.isSafeInteger(payout)||payout!==value.reference_payout_yen)return invalid;
  return {...value};
}

export function normalizeRoiCashV2(value, latestRound, issued, production) {
  if (value==null) return {status:"unavailable",reference:null};
  const validInt=x=>Number.isSafeInteger(x)&&x>=0;
  const ref=value.reference;
  if (value.version!=="dashboard-roi-cash-v2-v1" ||
      value.policy!=="production-ai-ranked35-roi-cash-v2" ||
      value.adoption!=="explicit_operator_instruction_not_statistical_promotion" ||
      value.new_issuance_from_round!==705 ||
      !validInt(latestRound) || value.next_target_round!==latestRound+1 ||
      typeof value.champion!=="string" || !/^baseline-[0-9a-f]{10}$/.test(value.champion) ||
      typeof value.operator_selected!=="boolean" ||
      typeof value.source_verified!=="boolean" ||
      value.automatic_purchase_authorized!==false ||
      value.actual_purchase_receipts_verified!==false ||
      value.actual_purchase_cost_yen!==null ||
      value.actual_personal_roi!==null ||
      value.future_cash_roi_improvement_confirmed!==false ||
      value.candidate_specific_verified_future_roi!==null ||
      value.approved_future_roi_promotion_gate_passed!==false ||
      !["roi_v2_published","selected_not_yet_issued","source_unverified","outside_current_policy"].includes(value.issuance_status) ||
      (value.operator_selected && value.issuance_status==="outside_current_policy") ||
      typeof value.latest_issued_v2!=="boolean" ||
      !/^https:\/\/github\.com\/Joker7822\/LOTO7_AI_AGENT\/pull\/161$/.test(value.adoption_pr_url||"") ||
      !ref || ref.scope!=="exploratory_walk_forward_hypothetical_purchases" ||
      ref.first_round!==2 || ref.last_round!==704 ||
      ref.last_draw_date!=="2026-11-20" ||
      ref.draw_count!==703 || ref.last_round-ref.first_round+1!==ref.draw_count ||
      ref.public_data_sha256!=="9114a6f11003e7cc590e317f50b08da7cfc32cd5dfb1b9779432b032eca87b80" ||
      typeof ref.same_dataset_as_latest!=="boolean" ||
      ref.ticket_count_per_draw!==5 || ref.ticket_cost_yen!==300 ||
      ref.total_cost_yen_per_arm!==ref.draw_count*ref.ticket_count_per_draw*ref.ticket_cost_yen ||
      ref.roi_v2_payout_yen!==922400 || ref.previous_v1_payout_yen!==228600 ||
      ref.rank_order_payout_yen!==205500 || ref.largest_single_win_yen!==705400 ||
      ref.largest_single_win_round!==118 ||
      ref.roi_v2_net_yen!==ref.roi_v2_payout_yen-ref.total_cost_yen_per_arm ||
      ref.roi_v2_without_largest_single_win_yen!==ref.roi_v2_payout_yen-ref.largest_single_win_yen ||
      ref.roi_v2_without_largest_single_win_yen<0 ||
      (ref.same_dataset_as_latest && latestRound!==ref.last_round) ||
      !/^https:\/\/github\.com\/Joker7822\/LOTO7_AI_AGENT\/actions\/runs\/\d+$/.test(ref.audit_url||"")) {
    throw new Error("ROI v2の本番状態・参考払戻・根拠を検証できません");
  }
  const published=issued.status==="published";
  const layout=published?issued.model.split("+").at(-1):null;
  const v4="production-ai-ranked35-roi-cooccurrence-v4";
  const weeklyMatches=published && production?.published===true &&
    production.target_round==="第"+issued.targetRound+"回" &&
    production.published_at_jst===issued.publishedAt &&
    production.model_version===issued.model && production.ticket_policy===layout;
  // Older v1 snapshots split the composite model at the first '+'. Accept
  // only that exact representation with matching weekly publication evidence.
  const legacyPolicy="pair-ridge-bonus-v2+"+v4;
  const legacyMatch=weeklyMatches && issued.targetRound>=709 &&
    value.latest_issued_policy===legacyPolicy &&
    issued.model==="subset32-no20-v1-m00+"+legacyPolicy;
  const policy=legacyMatch?layout:value.latest_issued_policy;
  const validModel = v=>v===null || [
    "production-disjoint35-layout-v1","production-ai-ranked-disjoint35-layout-v1",
    "production-ai-ranked35-pairwise-combination-v1","production-ai-ranked35-roi-cash-v2"
  ].includes(v) || (v===v4 && value.latest_issued_target_round>=706);
  if (!validModel(policy) ||
      (published && issued.targetRound>=702 && production!=null && !weeklyMatches) ||
      (value.latest_issued_target_round!==null &&
       (!validInt(value.latest_issued_target_round) ||
        value.latest_issued_target_round>latestRound+1)) ||
      (value.latest_issued_v2 && policy!==value.policy) ||
      (value.issuance_status==="roi_v2_published")!==(value.latest_issued_v2 && value.latest_issued_target_round===value.next_target_round) ||
      (published && (issued.targetRound!==value.latest_issued_target_round || layout!==policy))) {
    throw new Error("ROI v2と発行済み台帳のモデル識別子が一致しません");
  }
  return {
    status:value.issuance_status,
    policy:value.policy,
    champion:value.champion,
    targetRound:value.next_target_round,
    latestIssuedTargetRound:value.latest_issued_target_round,
    latestIssuedPolicy:policy,
    latestIssuedV2:value.latest_issued_v2,
    currentSourceVerified:value.source_verified,
    referenceCurrent:ref.same_dataset_as_latest,
    referenceRound:ref.last_round,
    referenceDate:ref.last_draw_date,
    rounds:ref.draw_count,
    costPerDraw:ref.ticket_count_per_draw*ref.ticket_cost_yen,
    historicalCost:ref.total_cost_yen_per_arm,
    v2Payout:ref.roi_v2_payout_yen,
    previousPayout:ref.previous_v1_payout_yen,
    baselinePayout:ref.rank_order_payout_yen,
    v2Roi:ref.roi_v2_payout_yen/ref.total_cost_yen_per_arm,
    previousRoi:ref.previous_v1_payout_yen/ref.total_cost_yen_per_arm,
    v2Net:ref.roi_v2_net_yen,
    singleWin:ref.largest_single_win_yen,
    withoutSingleWinRoi:ref.roi_v2_without_largest_single_win_yen/ref.total_cost_yen_per_arm,
    auditUrl:ref.audit_url,
    adoptionUrl:value.adoption_pr_url,
    futureRoiVerified:false,
    personalPurchaseVerified:false,
  };
}

export function normalizeResearchApplication(value) {
  if (!value || value.status === "not_yet_published") {
    return {status:"not_yet_published",tasks:[]};
  }
  if (value.status !== "research_review_ready_only") {
    return {status:"stale_or_unsafe",tasks:[]};
  }
  const topics = new Set(["calibration","online_evaluation","anytime_evidence",
                          "distribution_shift","selection_bias","ensemble"]);
  if (value.actual_prediction_accuracy_improvement_verified !== false ||
      value.synthetic_control !== "passed" ||
      !Number.isInteger(value.papers) || value.papers < 0 ||
      !Number.isInteger(value.verified_dois) || value.verified_dois < 0 ||
      !Number.isInteger(value.proposal_count) ||
      !Array.isArray(value.tasks) || value.tasks.length !== value.proposal_count ||
      value.tasks.length > 6 || !["SEARCH","VALIDATION_ONLY","WAIT_FOR_NEW_DATA"].includes(value.research_mode)) {
    return {status:"stale_or_unsafe",tasks:[]};
  }
  const result = [];
  for(const item of value.tasks){
    if(!topics.has(item.topic) ||
       !["bibliography_needs_verification","awaiting_full_text_and_methodology_review"].includes(item.status) ||
       item.requires_human_approval !== true ||
       !Number.isInteger(item.two_provider_matches) || item.two_provider_matches < 0 ||
       item.two_provider_matches > 4){
      return {status:"stale_or_unsafe",tasks:[]};
    }
    result.push({topic:item.topic,status:item.status,twoProviderMatches:item.two_provider_matches});
  }
  return {
    status:"research_review_ready_only",papers:value.papers,verifiedDois:value.verified_dois,
    researchMode:value.research_mode,trustedSource:value.trusted_result_source===true,
    syntheticControl:"passed",tasks:result
  };
}

export function normalizeResearchPriorities(value) {
  if (!value || value.status === "not_yet_published") {
    return {status:"not_yet_published",tasks:[],totalTasks:0};
  }
  if (value.status !== "audited_research_plan") {
    return {status:"stale_or_unsafe",tasks:[],totalTasks:0};
  }
  const priorities={block:0,watch:1,info:2};
  const lanes=new Set(["source_integrity","prospective_integrity",
                        "research_governance","bibliography","experiment_review"]);
  if (value.promotion_authorized !== false ||
      !["SEARCH","VALIDATION_ONLY","WAIT_FOR_NEW_DATA"].includes(value.research_mode) ||
      typeof value.source_two_verified !== "boolean" ||
      !Number.isInteger(value.total_tasks) || value.total_tasks < 0 ||
      !value.counts || !Array.isArray(value.tasks) || value.tasks.length > 6 ||
      value.tasks.length > value.total_tasks ||
      ["block","watch","info"].some(p => !Number.isInteger(value.counts[p]) || value.counts[p]<0) ||
      Object.values(value.counts).reduce((a,b)=>a+b,0)!==value.total_tasks) {
    return {status:"stale_or_unsafe",tasks:[],totalTasks:0};
  }
  let prev=-1;
  const tasks=[];
  for(const t of value.tasks){
    if(!Object.hasOwn(priorities,t.priority) || !lanes.has(t.lane) ||
       priorities[t.priority]<prev || t.safe_autonomous_action!=="report_only" ||
       ["title","reason","next_step","owner"].some(k=>typeof t[k]!=="string" ||
         !t[k].trim() || t[k].length>320)) {
      return {status:"stale_or_unsafe",tasks:[],totalTasks:0};
    }
    prev=priorities[t.priority];
    tasks.push({priority:t.priority,lane:t.lane,title:t.title,reason:t.reason,
                nextStep:t.next_step,owner:t.owner});
  }
  return {status:"audited_research_plan",tasks,totalTasks:value.total_tasks,
          counts:value.counts,researchMode:value.research_mode,
          sourceTwoVerified:value.source_two_verified};
}

// Diagnostics are aggregate-only and cannot authorize changes to Production.
export function normalizePredictionMetrics(value) {
  const missing = {status:"unavailable"};
  const base = {
    historical:missing, randomBaseline:missing, calibration:missing,
    referencePayout:missing, futureOos:missing,
  };
  if (!value) return base; // compatibility with older committed snapshots
  if (value.version!=="prediction-metrics-scorecard-v1" ||
      value.scope!=="read_only_aggregate_diagnostics" ||
      value.prediction_skill_confirmed!==false) {
    throw new Error("予測指標の権限・形式が不正です");
  }
  const statuses = {
    historical:["historical_only","unavailable","invalid_evidence"],
    random_baseline:["historical_only","unavailable","invalid_evidence"],
    calibration:["descriptive_only","waiting_for_future_draws","unavailable","invalid_evidence"],
    reference_payout:["historical_hypothetical_only","unavailable","invalid_evidence"],
    future_oos:["diagnostic_only","unavailable","invalid_evidence"],
  };
  for(const [key,allowed] of Object.entries(statuses)){
    if(!value[key] || !allowed.includes(value[key].status)) {
      throw new Error("予測指標の状態が不正です: "+key);
    }
  }
  const num = n => finite(n) ? n : null;
  const count = n => Number.isInteger(n) && n>=0 ? n : null;
  const h=value.historical, r=value.random_baseline, c=value.calibration;
  const p=value.reference_payout, o=value.future_oos;
  if(p.actual_profit!==null || o.confirmed!==false || c.ece!==null) {
    throw new Error("参考収支・未来検証・未算出校正値を誤表示できません");
  }
  return {
    historical:{status:h.status,rounds:count(h.rounds),start:count(h.start_round),
      end:count(h.end_round),top7:num(h.top7_mean_hits),uniform:num(h.uniform_expected_hits),
      delta:num(h.top7_delta_vs_uniform)},
    randomBaseline:{status:r.status,rounds:count(r.rounds),
      maxHits:num(r.portfolio_mean_max_hits),randomMax:num(r.random_mean_max_hits),
      maxDelta:num(r.mean_max_hits_delta),scoreDelta:num(r.mean_score_delta)},
    calibration:{status:c.status,trusted:count(c.trusted_draws),horizon:count(c.horizon_draws),
      logImprovement:num(c.mean_log_improvement_vs_uniform),
      brierImprovement:num(c.mean_brier_improvement_vs_uniform)},
    referencePayout:{status:p.status,tickets:count(p.tickets),
      cost:count(p.reference_cost_yen),payout:count(p.reference_payout_yen),
      roi:num(p.reference_roi)},
    futureOos:{status:o.status,trusted:count(o.trusted_draws),
      horizon:count(o.horizon_draws),
      policyPreRegistered:o.policy_registered_before_first_outcome===true,
      claimStatus:String(o.claim_status||"").slice(0,100)},
  };
}

// One verified draw contributes one observation, even when several tickets win.
// Keep a missing or inconsistent panel isolated from the rest of the dashboard.
export function normalizeExclusion(v, source) {
  const count=x=>Number.isSafeInteger(x)&&x>=0;
  if(v?.version!=="production-exclusion-v1"||v.automatic_promotion!==false||
     source?.status!=="ok"||source.verification!=="verified_two_result_sources"||
     v.first!==709||!count(v.through)||v.through<708||v.through!==source.latest?.round||
     !Array.isArray(v.counts)||v.counts.length!==3||!v.counts.every(count)||
     !Array.isArray(v.waiting)||!Array.isArray(v.held))return null;
  const unresolved=[...v.waiting,...v.held], pending=new Set(unresolved);
  if(pending.size!==unresolved.length||unresolved.some(t=>!count(t)||t<709||t>v.through+1))return null;
  const [kept,one,two]=v.counts, n=kept+one+two;
  if(n+pending.size!==v.through-708+Number(pending.has(v.through+1))||
     !count(v.wins)||!count(v.retained_wins)||v.retained_wins>kept||
     v.retained_wins>v.wins||v.wins-v.retained_wins>one+two)return null;
  const known=v.through>=709&&!pending.has(709);
  if(known?!(count(v.initial_missed)&&v.counts[v.initial_missed]>0):v.initial_missed!==null)return null;
  const last=v.last;
  if(n){
    let t=v.through;
    while(pending.has(t))t--;
    if(last?.round!==t||!count(last.missed)||!(v.counts[last.missed]>0)||typeof last.won!=="boolean"||
       (t===709&&last.missed!==v.initial_missed)||
       (t>709&&last.missed===v.initial_missed&&v.counts[last.missed]<2))return null;
    const w=last.missed===0?v.retained_wins:v.wins-v.retained_wins;
    if(last.won?w===0:w===(last.missed===0?kept:one+two))return null;
  }else if(last!==null)return null;
  return {n,kept,one,two,wins:v.wins,retainedWins:v.retained_wins,
    waiting:v.waiting,held:v.held,future:n-Number(known),futureKept:kept-Number(v.initial_missed===0),
    last:last&&{round:last.round,missed:last.missed,won:last.won}};
}

export function normalizePrizeTotals(value) {
  const empty={status:"unavailable"};
  if(!value || !["dashboard-prize-totals-v1","dashboard-prize-totals-v2"].includes(value.version))return {historical:empty,live:empty,liveV2:empty};
  const grades=["1等","2等","3等","4等","5等","6等","はずれ"];
  const int=n=>Number.isSafeInteger(n)&&n>=0;
  function one(v,scope){
    const cohort=scope==="issued_roi_cash_v2";
    if(cohort&&(!v||v.model!=="production-ai-ranked35-roi-cash-v2"||v.start_target_round!==705||v.independent_future_skill_confirmed!==false))return empty;
    if(cohort&&v.status==="awaiting_first_settlement"){
      if(v.scope!==scope||v.actual_purchase_verified!==false||v.rounds!==0||v.tickets!==0||v.winning_tickets!==0||v.reference_cost_yen!==0||v.reference_payout_yen!==null||v.reference_roi!==null||v.first_settled!==null||v.last_settled!==null||v.excluded_rounds!==0||!int(v.pending_rounds)||v.pending_rounds>1||!v.grade_counts||Object.keys(v.grade_counts).length!==grades.length||!grades.every(k=>v.grade_counts[k]===0))return empty;
      return v;
    }
    if(!v||v.scope!==scope||v.actual_purchase_verified!==false||
       !["verified","payout_incomplete"].includes(v.status))return empty;
    const g=v.grade_counts;
    if(!g||Object.keys(g).length!==grades.length||!grades.every(k=>int(g[k]))||
       ![v.rounds,v.tickets,v.winning_tickets,v.reference_cost_yen,v.excluded_rounds,v.pending_rounds].every(int)||
       v.rounds===0||v.tickets!==v.rounds*5||grades.reduce((s,k)=>s+g[k],0)!==v.tickets||
       v.winning_tickets!==v.tickets-g["はずれ"]||v.reference_cost_yen!==v.tickets*300)return empty;
    if(v.status==="verified"){
      if(!int(v.reference_payout_yen)||!Number.isFinite(v.reference_roi)||
         Math.abs(v.reference_roi-v.reference_payout_yen/v.reference_cost_yen)>1e-9)return empty;
    }else if(v.reference_payout_yen!==null||v.reference_roi!==null)return empty;
    if(scope==="historical_roi_cash_v2"){
      if(v.model!=="production-ai-ranked35-roi-cash-v2"||v.rounds!==703||
         v.first_round!==2||v.last_round!==704||v.first_draw_date!=="2013-04-12"||
         v.last_draw_date!=="2026-11-20"||v.reference_payout_yen!==922400||
         v.artifact_id!==14742025156||v.ticket_csv_sha256!=="da3ae04a601aec74d1ad7b27d08e6ca3ff9408feee3bed877ddc546fc896c030"||
         v.audit_url!=="https://github.com/Joker7822/LOTO7_AI_AGENT/actions/runs/44990515557"||
         grades.some((k,i)=>g[k]!==[0,0,1,4,52,90,3368][i]))return empty;
    }
    if((scope==="issued_production"||cohort)&&value.version==="dashboard-prize-totals-v2"){
      const date=x=>x&&Number.isInteger(x.round)&&x.round>0&&
        typeof x.draw_date==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(x.draw_date)&&
        typeof x.created_at_jst==="string"&&x.created_at_jst.endsWith("+09:00")&&
        Number.isFinite(Date.parse(x.created_at_jst))&&
        Date.parse(x.created_at_jst)<Date.parse(x.draw_date+"T18:00:00+09:00");
      if(!date(v.first_settled)||!date(v.last_settled)||(cohort&&v.first_settled.round<705)||v.last_settled.round-v.first_settled.round+1<v.rounds||
         v.first_settled.draw_date>v.last_settled.draw_date||
         Date.parse(v.first_settled.created_at_jst)>Date.parse(v.last_settled.created_at_jst))return empty;
    }
    return v;
  }
  return {historical:one(value.historical,"historical_roi_cash_v2"),live:one(value.live,"issued_production"),liveV2:value.version==="dashboard-prize-totals-v2"?one(value.live_v2,"issued_roi_cash_v2"):empty};
}

export function normalizeR25Oos(v) {
  const base={status:"not_registered",first:708,last:733,horizon:26,integrity:null,frozen:null,graded:null,complete:null,missed:[],ungraded:[],incomplete:[],arms:{}};
  const invalid={...base,status:"invalid_or_unverified",integrity:false};
  if(!v)return base;
  if(v.version!=="dashboard-r25-oos-v1"||v.first_target!==708||v.last_target!==733||v.horizon!==26||v.authorizes_promotion!==false||v.actual_purchase_verified!==false)return invalid;
  if(v.status==="not_registered")return base;
  if(v.status==="invalid_or_unverified")return invalid;
  if(!["awaiting_first_freeze","active","attention","complete"].includes(v.status)||v.registration_integrity!==true||v.future_skill_confirmed!==false)return invalid;
  if(![v.frozen,v.graded,v.complete_grades].every(x=>Number.isInteger(x)&&x>=0&&x<=26)||v.complete_grades>v.graded||v.graded>v.frozen)return invalid;
  const lists=[v.missed_freeze_targets,v.ungraded_targets,v.incomplete_payout_targets];
  if(!lists.every(a=>Array.isArray(a)&&new Set(a).size===a.length&&a.every(t=>Number.isInteger(t)&&t>=708&&t<=733)))return invalid;
  if(v.complete_grades+lists[2].length!==v.graded||lists[1].length>v.frozen-v.graded)return invalid;
  if((v.status==="complete")!==(v.complete_grades===26)|| (v.status==="attention")!==lists.some(a=>a.length>0))return invalid;
  const arms={};
  for(const a of ["R100","R25"]){
    const p=v.arms?.[a];
    if(!p)return invalid;
    if(v.complete_grades===0){
      if(p.payout_yen!==null||p.reference_cost_yen!==null||p.roi!==null)return invalid;
      arms[a]={payout:null,cost:null,roi:null};
    }else{
      const cost=v.complete_grades*1500;
      if(!Number.isSafeInteger(p.payout_yen)||p.payout_yen<0||p.reference_cost_yen!==cost||typeof p.roi!=="number"||!Number.isFinite(p.roi)||Math.abs(p.roi-p.payout_yen/cost)>1e-10)return invalid;
      arms[a]={payout:p.payout_yen,cost,roi:p.roi};
    }
  }
  return {...base,status:v.status,integrity:true,frozen:v.frozen,graded:v.graded,complete:v.complete_grades,missed:lists[0],ungraded:lists[1],incomplete:lists[2],arms};
}

export function normalizeSnapshot(snapshot, now = new Date()) {
  if (!snapshot || typeof snapshot !== "object" ||
      snapshot.version !== SNAPSHOT_VERSION ||
      !snapshot.sources || typeof snapshot.sources !== "object" ||
      !Array.isArray(snapshot.workflows) ||
      !snapshot.series || typeof snapshot.series !== "object") {
    throw new Error("監視スナップショットの形式が不正です");
  }
  const timestamp = parseDate(snapshot.generated_at_jst);
  if (!timestamp) throw new Error("監視データの取得時刻が不正です");
  const ageMinutes = (now.getTime() - timestamp.getTime()) / 60_000;
  const outdated = ageMinutes > 90 || ageMinutes < -5;
  const sha = typeof snapshot.source_commit === "string" && /^[0-9a-f]{40}$/.test(snapshot.source_commit)
    ? snapshot.source_commit : null;
  if (!sha) throw new Error("監視データの参照コミットが不正です");
  const workflows = snapshot.workflows.map(item => {
    const health = Object.hasOwn(WORKFLOW_HEALTH, item.health) ? item.health : "unknown";
    const link = typeof item.url === "string" &&
      /^https:\/\/github\.com\/Joker7822\/LOTO7_AI_AGENT\/actions\/runs\/\d+$/.test(item.url)
        ? item.url : null;
    return {
      label: String(item.label || "Unknown").slice(0, 100),
      health, status: WORKFLOW_HEALTH[health],
      conclusion: item.conclusion || null,
      url: link,
      updatedAt: item.updated_at || null,
      failures: Number.isInteger(item.recent_failure_count) ? item.recent_failure_count : null
    };
  });
  const needed = ["portfolio", "v2", "adaptive"];
  for (const key of needed) {
    if (!Array.isArray(snapshot.series[key])) {
      throw new Error("将来検証の時系列データがありません: " + key);
    }
  }
  const series = {};
  for (const key of needed) {
    series[key] = snapshot.series[key].map(p => ({
      round: p.round,
      date: p.date,
      mean_log_edge: finite(p.mean_log_edge) ? p.mean_log_edge : null,
      mean_brier_edge: finite(p.mean_brier_edge) ? p.mean_brier_edge : null,
      mean_top7_hits: finite(p.mean_top7_hits) ? p.mean_top7_hits : null,
      mean_delta_vs_random: finite(p.mean_delta_vs_random) ? p.mean_delta_vs_random : null,
      mean_delta_vs_champion: finite(p.mean_delta_vs_champion) ? p.mean_delta_vs_champion : null,
    }));
    for (let i = 0; i < series[key].length; i++) {
      const p = series[key][i];
      // A draw excluded from trusted evidence (e.g. single-source round 700)
      // creates a legitimate gap. Enforce increasing, unique, positive rounds
      // instead of inventing an OOS grade for the missing draw.
      if (!Number.isInteger(p.round) || p.round < 1 ||
          (i > 0 && p.round <= series[key][i - 1].round)) {
        throw new Error("将来検証の回別順序・重複を確認できません");
      }
    }
  }

  // Incident plan is computed from this exact snapshot, not a separate fetch.
  const plan = snapshot.operations_plan;
  if (!plan || plan.version !== "agent-operations-command-center-v1" ||
      plan.source_commit !== sha || !Array.isArray(plan.tasks) ||
      !plan.counts || !plan.authority ||
      plan.authority.model_promotions !== false ||
      plan.authority.forecast_overwrites !== false ||
      plan.authority.retroactive_freezes !== false ||
      plan.authority.workflow_retries !== false ||
      plan.authority.production_publication !== false) {
    throw new Error("AI司令塔の安全性とデータ整合性を確認できません");
  }
  const allowActionUrl = url => {
    if (typeof url !== "string") return null;
    if (/^https:\/\/github\.com\/Joker7822\/LOTO7_AI_AGENT\/actions\/runs\/\d+$/.test(url)) return url;
    if (url === "https://github.com/Joker7822/LOTO7_AI_AGENT/blob/main/loto7_agent_output/agent_role_council_report.md") return url;
    return null;
  };
  const priority = {block:0,watch:1,info:2};
  const incidentTasks = plan.tasks.map(t => {
    if (!Object.hasOwn(priority,t.priority) || t.autonomous_mutation_allowed !== false ||
        t.requires_existing_workflow_or_human_review !== true ||
        !/^[a-f0-9]{16}$/.test(t.id)) {
      throw new Error("安全でないAIエージェントの対応指示が含まれています");
    }
    return {
      id:t.id,priority:t.priority,
      title:String(t.title||"要確認").slice(0,140),
      owner:String(t.owner||"担当未確認").slice(0,100),
      detail:String(t.detail||"").slice(0,300),
      recommendedAction:String(t.recommended_action||"").slice(0,320),
      url:allowActionUrl(t.url)
    };
  });
  if (incidentTasks.some((t,i) => i>0 && priority[t.priority]<priority[incidentTasks[i-1].priority]) ||
      new Set(incidentTasks.map(x=>x.id)).size!==incidentTasks.length ||
      ["block","watch","info"].some(p=>incidentTasks.filter(x=>x.priority===p).length!==plan.counts[p])) {
    throw new Error("AI司令塔の優先順位と件数が一致しません");
  }
  const issuedPrediction = normalizeIssuedPrediction(snapshot.latest_prediction);
  const recoveredPrediction = normalizeRecoveredPrediction(snapshot.recovered_prediction, snapshot.sources.source);
  const roiCashV2 = normalizeRoiCashV2(snapshot.roi_cash_v2, snapshot.sources.source?.latest?.round,
    issuedPrediction, snapshot.sources.production);
  const scientificValidation = normalizeScientificValidation(snapshot.scientific_validation);
  const alwaysOnActivity = normalizeAlwaysOnActivity(snapshot.always_on_accuracy, now);
  const researchApplication = normalizeResearchApplication(snapshot.research_application);
  const researchPriorities = normalizeResearchPriorities(snapshot.research_priorities);
  const predictionMetrics = normalizePredictionMetrics(snapshot.prediction_metrics);
  const r25Oos = normalizeR25Oos(snapshot.r25_oos);
  const researchHealth = normalizeResearchHealth(snapshot.research_health, timestamp, outdated, snapshot.sources.source?.latest?.round);
  const alerts = [];
  if(["attention","invalid_or_unverified"].includes(r25Oos.status))alerts.push({severity:"watch",source:"R25独立将来検証",description:"研究事前登録・凍結・採点の状態を確認してください。正式発行とは別の監視です。"});
  if (alwaysOnActivity.stale || alwaysOnActivity.status === "invalid_or_unsafe") alerts.push({
    severity:"watch",source:"自律研究活動",
    description:alwaysOnActivity.status==="stale_historical_activity" ? "研究活動の証跡が最新の検証済み抽せん回に追いついていません。実行成功だけでは研究が更新された証拠になりません。" : "定期監査が古いか、活動証跡を検証できません。研究workflowの最新実行を確認してください。"
  });
  if (scientificValidation.status === "stale_or_mismatched_evidence") alerts.push({
    severity:"watch",source:"高度な研究データ",
    description:scientificValidation.blocker==="missing_original_prefrozen_701" ? "第701回は事前記録が欠落しているため、旧手順では採点できません。" :
      scientificValidation.blocker==="independent_review_pending" ? "第707回以降の事前記録と最新の研究報告が一致するまで、集計値の表示を保留しています。" :
      "統計研究の状態が古いか、原データと一致していません。結果を採用せず専用CIを確認してください。"
  });
  if (outdated) alerts.push({
    severity: "watch", source: "監視データの鮮度",
    description: "監視スナップショットが90分以上前、または時刻が不正です。GitHub Actionsを確認してください。"
  });
  for (const w of workflows) {
    if (w.health === "block") alerts.push({
      severity: "block", source: w.label,
      description: "最新のGitHub Actions実行が失敗しています。詳細ログを確認してください。",
      url: w.url
    });
    if (w.health === "unknown") alerts.push({
      severity: "watch", source: w.label,
      description: "GitHub Actionsの状態を確認できません。正常とみなさず再取得してください。",
      url: w.url
    });
  }
  return {
    sourceCommit: sha, generatedAt: timestamp.toISOString(),
    ageMinutes, outdated, workflows, series, alerts,
    sources: snapshot.sources,
    issuedPrediction,
    recoveredPrediction,
    roiCashV2,
    scientificValidation,
    alwaysOnActivity,
    researchApplication,
    researchPriorities,
    predictionMetrics,
    r25Oos,
    researchHealth,
    recursiveReview: validateRecursive(snapshot.method_review?.recursive, snapshot.sources.source?.latest?.round, outdated),
    methodReview: validateReview(snapshot.method_review,series.portfolio,outdated,snapshot.sources.champion?.model_version),
    reliability: reliabilityRows(snapshot.research_reliability, outdated),
    prizeTotals: normalizePrizeTotals(snapshot.prize_totals),
    exclusion: normalizeExclusion(snapshot.production_exclusion,snapshot.sources.source),
    operationsPlan: { overall:plan.overall, counts:plan.counts, tasks:incidentTasks },
    healthyRuns: workflows.filter(x => x.health === "ok").length
  };
}

/**
 * Load only published, schema-validated snapshots. Never mix timestamps or
 * rebuild evidence in the browser. Fetch Pages and the raw/main mirror
 * concurrently and choose the newest validated timestamp. Even a snapshot
 * under 90 minutes old can lag a newer commit. Stale evidence remains marked
 * stale and source inputs from two snapshots are NEVER mixed.
 */
export async function loadPublishedSnapshot(fetchFn, now = new Date(), timeoutMs = 7000) {
  const urls = [SNAPSHOT_URL, SNAPSHOT_MIRROR_URL];
  // Both endpoints can be "fresh" by the 90-minute monitoring threshold
  // while GitHub Pages is still behind raw/main. Compare their timestamps,
  // rather than accepting the first fresh response and hiding newer evidence.
  const results = await Promise.all(urls.map(async url => {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      const response = await fetchFn(url + "?v=" + now.getTime(), {
        cache: "no-store",
        headers: {Accept: "application/json"},
        signal: controller.signal
      });
      if (!response.ok) throw new Error("HTTP " + response.status);
      return {snapshot:normalizeSnapshot(await response.json(),now),source:url};
    } catch (error) {
      return {error:(url===SNAPSHOT_URL?"GitHub Pages":"GitHub Raw")+": "+
        String(error?.message||error)};
    } finally {
      clearTimeout(timer);
    }
  }));
  const valid=results.filter(x=>x.snapshot);
  const errors=results.filter(x=>x.error).map(x=>x.error);
  if(!valid.length) {
    throw new Error("公開状態JSONを取得・検証できません。" + (errors.length ? " " + errors.join(" / ") : ""));
  }
  valid.sort((a,b)=>{
    // A future-dated but schema-valid timestamp must not override an
    // otherwise healthy snapshot; "fresh" is a bounded time interval.
    const freshFirst=Number(a.snapshot.outdated)-Number(b.snapshot.outdated);
    const delta=new Date(b.snapshot.generatedAt)-new Date(a.snapshot.generatedAt);
    // On equal timestamps prefer the first-party Pages endpoint.
    return freshFirst || delta || urls.indexOf(a.source)-urls.indexOf(b.source);
  });
  return {...valid[0],errors};
}

export const SERIES_TABS = Object.freeze([
  { id:"portfolio", label:"5口 Future-OOS",
    description:"事前凍結した5口の累積平均score差（基準 Random / Champion）。26回未完了の暫定値です。",
    choices:[
      { id:"mean_delta_vs_random", label:"Randomとの差", zero:0 },
      { id:"mean_delta_vs_champion", label:"Championとの差", zero:0 }
    ] },
  { id:"v2", label:"v2 26回の信号検証",
    description:"第701回からの事前凍結・二重ソース検証済みだけ。26回終了までは診断値です。",
    choices:[
      { id:"mean_log_edge", label:"log-score差", zero:0 },
      { id:"mean_brier_edge", label:"Brier改善", zero:0 },
      { id:"mean_top7_hits", label:"Top7平均", zero:49/37 }
    ] },
  { id:"adaptive", label:"継続学習の未来検証",
    description:"予測を先に凍結し、確定結果でだけ適応した信号。途中の値は探索的です。",
    choices:[
      { id:"mean_log_edge", label:"log-score差", zero:0 },
      { id:"mean_brier_edge", label:"Brier改善", zero:0 },
      { id:"mean_top7_hits", label:"Top7平均", zero:49/37 }
    ] }
]);
export function reliabilityRows(data, outdated) {
  if (outdated || !data) return null;
  const count = n => Number.isSafeInteger(n) && n >= 0;
  return Object.fromEntries(["advanced_lab","always_on","accuracy_extension","pair_context","data_quality"].map(key => {
    const v = data[key];
    const ok = v && ["evaluated","failed","excluded","incidents","automatic","succeeded","recent","previous"].every(k=>count(v[k])) &&
      v.failed <= v.evaluated && v.incidents <= v.failed && v.succeeded <= v.automatic && v.automatic <= v.evaluated &&
      v.recent + v.previous <= v.incidents && typeof v.unresolved === "boolean" &&
      [v.mttr,v.mtbf].every(x=>x===null || count(x)) &&
      Array.isArray(v.history) && v.history.length === Math.min(5,v.incidents) &&
      v.history.every(i=>i && count(i.run) && i.run>0 && typeof i.at==="string" && Number.isFinite(Date.parse(i.at)) &&
        ["failure","startup_failure","timed_out","action_required"].includes(i.cause) &&
        (i.restored===null ? i.seconds===null : count(i.restored) && i.restored>0 && count(i.seconds)));
    return [key,ok?v:null];
  }));
}

export function validateReview(v, points, outdated, champion){
  const keys=["random","champion","matched_ensemble"];
  if(outdated || !v || v.automatic_promotion!==false || v.automatic_stop!==false ||
    typeof v.registered_before_results!=="boolean" || typeof v.candidate!=="string" || !v.candidate ||
    !champion || v.champion!==champion || v.candidate===champion ||
    !Number.isSafeInteger(v.excluded) || v.excluded<0 ||
    !Array.isArray(v.history) || v.history.length!==points.length || !points.length || points.length>26 ||
    !Array.isArray(v.weakening) || !v.weakening.every(k=>keys.includes(k)) ||
    !v.history.every((x,i)=>x && x.round===points[i].round && keys.every(k=>Number.isFinite(x[k])&&Math.abs(x[k])<100)))return null;
  const n=points.length, means=[];
  for(const key of keys){
    const data=v.history.map(x=>x[key]), s=v.summary?.[key];
    if(!s || !Number.isFinite(s.mean) || Math.abs(data.reduce((a,b)=>a+b,0)/n-s.mean)>0.000001 ||
       data.filter(x=>x>0).length!==s.wins)return null;
    means.push(s.mean);
  }
  if((n<26 && v.status!==(v.registered_before_results?"collecting":"diagnostic_only")) ||
     (n===26 && v.status!=="stop_review" && !(v.status==="human_review" && v.registered_before_results && Math.min(...means)>0)) ||
     v.reference_disagreement!==(Math.min(...means)<0 && Math.max(...means)>0))return null;
  return v;
}


export function validateRecursive(r, latest, outdated){
  if(outdated || !r || r.historical_only!==true || !Number.isSafeInteger(latest) || latest<24 ||
    (r.effective_profiles!==undefined && (![2,3].includes(r.effective_profiles) ||
      !Number.isSafeInteger(r.unknown_effects) || r.unknown_effects<0 || r.unknown_effects>15)) ||
    r.round!==latest || r.pairs!==72 || ![r.common_total,r.identical_pairs,r.attempts,r.skipped,r.evaluated]
      .every(x=>Number.isSafeInteger(x)&&x>=0) || r.identical_pairs>72 ||
    r.common_total<7*r.identical_pairs || r.common_total>432+r.identical_pairs ||
    r.attempts<1 || r.attempts!==r.skipped+r.evaluated ||
    !Number.isFinite(r.fitness_spread) || r.fitness_spread<0 ||
    (r.gain_per_1000!==null && (!r.evaluated || !Number.isFinite(r.gain_per_1000))))return null;
  return r;
}

export function sensitivity(history, key){
  if(history.length<2)return null;
  const values=history.map(x=>x[key]);
  const total=values.reduce((a,b)=>a+b,0);
  const n=values.length-1;
  return [(total-Math.max(...values))/n,(total-Math.min(...values))/n];
}
