import { WORKER_NAMES, AXIS_LABELS } from "./research-health.mjs?v=20261218-four-axis";
import { predictionTabFromHash, predictionTabView } from "./prediction-tabs.mjs?v=20261227-dashboard";
import { loadPublishedSnapshot, SERIES_TABS, sensitivity } from "./telemetry.mjs?v=20261230-exclusion";
import {
  LEVEL_LABELS, buildView, percent, displayMetric, jstTimestamp as asJst
} from "./model.mjs?v=20261227-dashboard";

const REFRESH_MS = 120_000;
let busy = false;
const el = id => document.getElementById(id);
const set = (id, value) => { const node = el(id); if (node) node.textContent = value == null ? "—" : String(value); };
const formatInt = n => n == null ? "—" : Number(n).toLocaleString("ja-JP");
function node(tag, className = "", text = "") {
  const created = document.createElement(tag);
  if (className) created.className = className;
  if (text !== "") created.textContent = String(text);
  return created;
}
function clear(id) { const target = el(id); if (target) target.replaceChildren(); return target; }
function pill(status, label = LEVEL_LABELS[status] || "未取得") {
  const p = node("span", "pill " + status, label);
  return p;
}
function translateState(status) {
  if (!status || status === "未取得") return "状態未取得";
  const table = {
    waiting_for_verified_round_700_prefix: "第700回の確認待ち",
    awaiting_two_source_round_700: "第700回の2ソース確認待ち",
    awaiting_two_source_verification: "結果の2ソース確認待ち",
    active_prefrozen_waiting_result: "予測凍結済み・結果待ち",
    graded_then_next_prefrozen: "採点後、次回を凍結済み",
    active_target_prefrozen_waiting_result: "予測凍結済み・結果待ち",
    complete_fixed_horizon: "固定検証が完了",
    active: "検証中"
  };
  return table[status] || (/^invalid_/.test(status) ? "証拠の不整合で停止" : "状態: " + status);
}
function balls(id, values, type) {
  const holder = clear(id);
  if (!holder) return;
  if (!Array.isArray(values) || !values.length) {
    holder.append(node("span", "empty-ball", "確認できる数字がありません"));
    return;
  }
  for (const n of values) {
    if (!Number.isInteger(n) || n < 1 || n > 37) continue;
    holder.append(node("span", "ball" + (type === "bonus" ? " bonus" : ""), String(n).padStart(2, "0")));
  }
}
function renderOverview(v) {
  const light = el("overall-light");
  if (light) light.className = "status-light " + v.state;
  set("overall-status", v.stateLabel);
  set("checked-at", v.sourceChecked);
  set("fetched-at", "画面再取得: " + v.fetchedAt);
  set("latest-round", v.latestRound == null ? "—" : "第" + v.latestRound + "回");
  set("latest-date", "抽せん日 " + v.drawDate);
  set("trust-status", v.sourceStatus);
  set("trust-note", v.sourceVerified ? "結果を独立した2ソースで照合" : "確認完了まで信頼済みとして扱いません");
  set("next-round", v.nextRound == null ? "—" : "第" + v.nextRound + "回");
  set("next-date", "抽せん予定 " + v.nextDate);
  const generation = v.stats[0].value;
  set("generation", formatInt(generation));
  set("evaluations", "累計 " + formatInt(v.stats[1].value) + " 件の研究評価");
  set("draw-description", v.sourceVerified ? "2ソース照合済み · " + v.drawDate : "未照合のため参考表示 · " + v.drawDate);
  balls("main-balls", v.latestMain, "main");
  balls("bonus-balls", v.latestBonus, "bonus");
}
function renderRecoveredPrediction(ops){
  const r=ops?.recoveredPrediction,holder=clear("recovered-ticket-list");
  if(r?.status!=="verified_recovered_unissued"){
    set("recovered-heading","復旧登録した実予測の照合");
    set("recovered-status",r?.status==="inconsistent"?"整合性未確認":"記録未確認");
    set("recovered-meta","検証済みの復旧記録がある場合のみ表示します。");
    set("recovered-payout","—");set("recovered-roi","—");
    return;
  }
  set("recovered-heading","第"+r.round+"回・復旧登録した実予測");
  set("recovered-status","照合済み／正式発行なし");
  set("recovered-meta","抽せん "+r.draw_date+" ／ 生成 "+asJst(r.generated_at_jst)+" ／ 復旧 "+asJst(r.registered_at_jst));
  set("recovered-payout",formatInt(r.reference_payout_yen)+"円");
  set("recovered-roi",(r.reference_payout_yen/r.reference_cost_yen*100).toFixed(2)+"%");
  for(const t of r.tickets){
    const line=node("div","issued-result-line");
    line.append(node("strong","","予測 "+t.ticket),node("span","","本 "+t.main_hits+"個 / B "+t.bonus_hits+"個"),node("b","",t.grade),
      node("span","issued-result-numbers",t.numbers.map(n=>String(n).padStart(2,"0")).join(" ")));
    holder?.append(line);
  }
}
function renderPrizeTotals(ops){
  const grades=["1等","2等","3等","4等","5等","6等","はずれ"];
  const amount=n=>Number.isSafeInteger(n)?n.toLocaleString("ja-JP")+"円":"—";
  for(const [key,source] of [["history","historical"],["live","live"]]){
    const p=ops?.prizeTotals?.[source];
    const ok=p&&["verified","payout_incomplete"].includes(p.status);
    set(key+"-prize-scope",ok?p.rounds+"回 / "+p.tickets+"口"+(key==="live"?" ／ 除外 "+p.excluded_rounds+"回・結果待ち "+p.pending_rounds+"回":"")+(ops.outdated?" ／ 更新遅延あり":""):"集計未確認");
    if(key==="live"){
      const first=p?.first_settled,last=p?.last_settled;
      set("live-prize-period",ok&&first&&last?"集計対象：第"+first.round+"回（"+first.draw_date+"）〜第"+last.round+"回（"+last.draw_date+"）":"集計対象期間：未確認");
      set("live-prize-start",ok&&first?"初回集計対象の予測作成日時： "+asJst(first.created_at_jst):"初回予測作成日時：未確認");
      set("live-prize-end",ok&&last?"最終集計対象の予測作成日時： "+asJst(last.created_at_jst):"最終予測作成日時：未確認");
    }
    set(key+"-prize-wins",ok?p.winning_tickets.toLocaleString("ja-JP")+"口":"—");
    set(key+"-prize-payout",ok?amount(p.reference_payout_yen):"—");
    set(key+"-prize-cost",ok?amount(p.reference_cost_yen):"—");
    set(key+"-prize-roi",ok&&Number.isFinite(p.reference_roi)?(p.reference_roi*100).toFixed(2)+"%":"—");
    grades.forEach((g,i)=>set(key+"-prize-grade-"+(i+1),ok?p.grade_counts[g].toLocaleString("ja-JP")+"口":"—"));
  }
}

function renderPredictionTabs(ops, view) {
  renderPrizeTotals(ops);
  const cohort=ops?.prizeTotals?.liveV2;
  const settled=cohort&&["verified","payout_incomplete"].includes(cohort.status);
  const waiting=cohort?.status==="awaiting_first_settlement";
  set("live-v2-summary",settled?"照合済み "+cohort.rounds+"回 ／ "+cohort.tickets+"口":waiting?(cohort.pending_rounds?"事前発行済み・初回結果待ち":"初回の正式発行待ち"):"v2専用成績は未確認");
  set("live-v2-payout",settled&&Number.isSafeInteger(cohort.reference_payout_yen)?cohort.reference_payout_yen.toLocaleString("ja-JP")+"円":"—");
  set("live-v2-roi",settled&&Number.isFinite(cohort.reference_roi)?(cohort.reference_roi*100).toFixed(2)+"%":"—");
  set("live-v2-wins",settled?cohort.winning_tickets+"口":"—");
  set("live-v2-date",settled?"第"+cohort.first_settled.round+"回（"+cohort.first_settled.draw_date+"）〜第"+cohort.last_settled.round+"回（"+cohort.last_settled.draw_date+"）":"第705回以降の実際のv2発行分のみ");
  const issued=ops?.issuedPrediction;
  set("live-tab-issued-at",issued?.status==="published"?"直近の正式発行：第"+issued.targetRound+"回 ／ "+asJst(issued.publishedAt):"直近の正式発行日時：未確認");
  const tab=predictionTabView(ops,view);
  for(const [id,value] of Object.entries(tab))set(id,value);
  if(ops) {
    const timestamp=asJst(ops.generatedAt);
    const freshness="公開データ作成: "+timestamp+(ops.outdated?" ／ 更新遅延あり・最新状態は未確認":"");
    set("history-tab-freshness",freshness);
    set("live-tab-freshness",freshness);
  }
}

function installPredictionTabs() {
  const names=["history","live"];
  const select=(name,focus=false)=>{
    for(const key of names){
      const selected=key===name;
      const tab=el("prediction-tab-"+key),panel=el("prediction-panel-"+key);
      if(!tab||!panel)continue;
      tab.setAttribute("aria-selected",String(selected));
      tab.tabIndex=selected?0:-1;
      panel.hidden=!selected;
      if(selected&&focus)tab.focus();
    }
  };
  for(const name of names){
    const tab=el("prediction-tab-"+name);
    tab?.addEventListener("click",()=>select(name));
    tab?.addEventListener("keydown",event=>{
      const other=names[1-names.indexOf(name)];
      const target=event.key==="Home"?"history":event.key==="End"?"live":
        ["ArrowLeft","ArrowRight"].includes(event.key)?other:null;
      if(target){event.preventDefault();select(target,true);}
    });
  }
  for(const link of document.querySelectorAll("[data-prediction-tab]")){
    link.addEventListener("click",()=>select(link.dataset.predictionTab));
  }
  const sync=()=>{const name=predictionTabFromHash(location.hash);if(name)select(name);};
  window.addEventListener("hashchange",sync);
  select(predictionTabFromHash(location.hash)||"live");
}

function renderProgress(v) {
  const grid = clear("progress-grid");
  if (!grid) return;
  for (const item of v.completedCheckpoints) {
    const article = node("article", "progress-card " + item.id);
    const head = node("header");
    head.append(node("h3", "", item.name));
    const isMissing = item.done == null;
    const completed = !isMissing && item.done >= item.total && !item.ongoing;
    head.append(pill(isMissing ? "unknown" : completed ? "ok" : "watch",
      isMissing ? "未取得" : completed ? "完了" : item.done === 0 ? "開始待ち" : "検証中"));
    article.append(head);
    article.append(node("p", "", item.description));
    const main = node("div", "progress-main");
    const count = node("div", "progress-counter", isMissing ? "—" : String(item.done));
    count.append(node("small", "", " / " + item.total + (item.ongoing ? "（節目）" : "")));
    main.append(count);
    main.append(node("span", "label", percent(item.done, item.total) + "%"));
    article.append(main);
    const track = node("div", "progress-track");
    track.setAttribute("role", "progressbar");
    track.setAttribute("aria-label", item.name);
    track.setAttribute("aria-valuemin", "0");
    track.setAttribute("aria-valuemax", String(item.total));
    if (!isMissing) track.setAttribute("aria-valuenow", String(item.done));
    const fill = node("div", "progress-fill");
    fill.style.width = isMissing ? "0%" : percent(item.done, item.total) + "%";
    track.append(fill);
    article.append(track);
    const foot = node("div", "progress-foot");
    foot.append(node("span", "", translateState(item.status)));
    foot.append(node("b", "", item.target == null ? (item.ongoing ? "継続更新" : "事前登録済み") : "凍結対象 第" + item.target + "回"));
    article.append(foot);
    if (item.metric != null) {
      const extra = node("div", "role-findings", item.metricLabel + ": " + displayMetric(item.metric) + "個");
      article.append(extra);
    }
    grid.append(article);
  }
}
function renderResearch(v) {
  const chart = clear("rank-chart");
  for (const metric of v.historical) {
    const entry = node("div", "rank-row " + metric.id);
    entry.append(node("span", "rank-name", metric.label));
    const track = node("div", "rank-track");
    const bar = node("div", "rank-fill");
    bar.style.width = metric.value == null ? "0%" : Math.min(100, Math.max(0, metric.value / 2.3 * 100)) + "%";
    track.append(bar);
    entry.append(track);
    entry.append(node("span", "rank-value", metric.value == null ? "—" : displayMetric(metric.value, 3)));
    chart.append(entry);
  }
  set("research-generations", formatInt(v.stats[0].value));
  set("research-evaluations", formatInt(v.stats[1].value) + " 件");
  set("research-budget", v.stats[2].value == null ? "—" : formatInt(v.stats[2].value) + v.stats[2].suffix);
  const modes = {SEARCH:"探索中", VALIDATION_ONLY:"検証限定", WAIT_FOR_NEW_DATA:"新データ待ち"};
  set("research-mode", modes[v.researchMode] || v.researchMode);
  set("research-null", v.scoutP == null ? "未確定" : "p = " + displayMetric(v.scoutP, 4));
}
function renderRoiCashV2(ops) {
  const roi=ops.roiCashV2;
  const state=el("roi-v2-state");
  const barV2=el("roi-bar-v2");
  const barV1=el("roi-bar-v1");
  if(!roi || roi.status==="unavailable"){
    if(state){state.className="roi-state unknown";state.textContent="資料未取得";}
    for(const id of [
      "roi-v2-model","roi-v2-target","roi-last-issued","roi-cost-draw",
      "roi-v2-amount","roi-v2-payout","roi-v1-amount","roi-v1-payout",
      "roi-v2-net","roi-v2-spend","roi-reference-period",
      "roi-bar-v2-label","roi-bar-v1-label"
    ])set(id,"確認できません");
    set("roi-future-skill","未確認");
    set("roi-v2-risk","参照可能な監査済みROIデータがありません。過去の数値を推測しません。");
    set("roi-real-cash","実際の購入・払戻：検証できません");
    if(barV2)barV2.style.width="0%";
    if(barV1)barV1.style.width="0%";
    return;
  }
  const money=x=>x==null?"未確認":Number(x).toLocaleString("ja-JP")+"円";
  const roiPercent=x=>(x*100).toFixed(2)+"%";
  const status={
    roi_v2_published:"v2で発行済み",
    selected_not_yet_issued:"v2採用・発行待ち",
    source_unverified:"結果の照合待ち",
    outside_current_policy:"対象外"
  };
  if(state){
    state.className="roi-state"+(roi.status==="roi_v2_published"?"":roi.status==="selected_not_yet_issued"?" waiting":" unknown");
    state.textContent=status[roi.status]||"確認中";
  }
  set("roi-v2-model",roi.status==="outside_current_policy"?"過去のv2採用成績（現在の本番モデルとは別）":"次回以降の未発行予測に採用 ／ 35数字を5口に配置");
  set("roi-v2-target","第"+roi.targetRound+"回");
  const old=roi.latestIssuedPolicy;
  set("roi-last-issued",old?
    (roi.latestIssuedV2?"v2":old.endsWith("roi-cooccurrence-v4")?"v4":"旧モデル")+"で発行（第"+roi.latestIssuedTargetRound+"回）":
    "発行履歴なし");
  set("roi-cost-draw",money(roi.costPerDraw)+" / 5口");
  set("roi-future-skill","未確認");
  set("roi-v2-amount",roiPercent(roi.v2Roi));
  set("roi-v1-amount",roiPercent(roi.previousRoi));
  set("roi-v2-payout",money(roi.v2Payout)+" / 支出 "+money(roi.historicalCost));
  set("roi-v1-payout",money(roi.previousPayout)+" / 同じ支出 "+money(roi.historicalCost));
  set("roi-v2-net",(roi.v2Net<0?"−":"+")+money(Math.abs(roi.v2Net)));
  set("roi-v2-spend","仮想 "+formatInt(roi.rounds)+"回・合計 "+money(roi.historicalCost)+" の結果");
  set("roi-reference-period",
    "第2〜"+roi.referenceRound+"回（"+roi.referenceDate+"時点、"+roi.rounds+"回）"+
    (roi.referenceCurrent?"／ 現在の検証済み結果まで":"／ 最新の結果を含まない固定比較"));
  set("roi-bar-v2-label",roiPercent(roi.v2Roi));
  set("roi-bar-v1-label",roiPercent(roi.previousRoi));
  if(barV2)barV2.style.width=(Math.min(100,Math.max(0,roi.v2Roi*100)))+"%";
  if(barV1)barV1.style.width=(Math.min(100,Math.max(0,roi.previousRoi*100)))+"%";
  set("roi-v2-risk",
    "重要：過去のv2払戻には第118回の高額当せん "+money(roi.singleWin)+
    " が1口含まれます。これを差し引く感度分析では参考回収率は "+
    roiPercent(roi.withoutSingleWinRoi)+
    "となり、従来v1の"+roiPercent(roi.previousRoi)+
    "を下回ります。これは過去の仮想収支であり、将来の収益性や予測力の証明ではありません。");
  set("roi-real-cash","実際の購入・払戻：領収書未確認、本人の損益・回収率は算出不可");
}
function renderIssuedPredictions(ops){
  const prediction=ops.issuedPrediction;
  const grid=clear("issued-ticket-grid");
  const history=clear("issued-previous-results");
  set("issued-previous-heading","直近の照合済み予測成績");
  if(prediction.status!=="published"){
    const unissued=prediction.status==="not_published";
    set("issued-target",unissued?"発行済みの予測がありません":"正式発行の有無を確認できません");
    set("issued-details","本番発行台帳で確認できた場合のみ公開します");
    set("issued-status",unissued?"未発行":"未確認");
    set("issued-result-status",unissued?"予測番号なし":"照合結果は未確認");
    set("issued-next-check",unissued?"未発行・未登録の候補は掲載しません":"更新ボタンで再取得できます");
    set("issued-previous-status","未取得");
    grid?.append(node("p","muted",unissued?"新たに発行された予測はまだ確認できません。":"整合性を確認できないため番号を表示しません。"));
    history?.append(node("p","muted","直近の照合済み予測成績は未取得です。"));
    return;
  }
  set("issued-target","第"+prediction.targetRound+"回 · 発行記録（Production 5口）");
  set("issued-details","予測発行: "+asJst(prediction.publishedAt)+"　/　モデル: "+prediction.model);
  set("issued-status",prediction.currentResult?"2ソース照合済み":"発行済み");
  for(const ticket of prediction.tickets){
    const article=node("article","issued-ticket");
    article.append(node("strong","issued-ticket-label","予測 "+ticket.ticket));
    const row=node("div","ball-row issued-ball-row");
    for(const n of ticket.numbers)row.append(node("span","ball",String(n).padStart(2,"0")));
    article.append(row);
    if(prediction.currentResult){
      const scored=prediction.currentResult.tickets[ticket.ticket-1];
      article.append(node("span","issued-ticket-grade",
        "本数字 "+scored.mainHits+"個・ボーナス "+scored.bonusHits+"個 / "+scored.grade));
    }
    grid?.append(article);
  }
  set("issued-result-status",prediction.currentResult?
      "第"+prediction.targetRound+"回：抽せん結果を照合済み":
      "第"+prediction.targetRound+"回：公式結果の検証待ち");
  set("issued-next-check",prediction.currentResult?
      "2ソース検証済みの実結果だけで一致数を採点しました":
      "結果が確認されるまで当否は表示しません。抽せん予定: "+prediction.drawDate);
  // Older safe snapshots may contain a verified current target but no
  // separate historical slot. Never hide an already independently graded
  // current draw in the "recent verified results" panel.
  const prev=prediction.lastVerified || prediction.currentResult;
  set("issued-previous-status",prev?"第"+prev.round+"回・照合済み":"照合済み結果なし");
  if(!prev){
    history?.append(node("p","muted","照合済みの過去予測成績がありません。"));
    return;
  }
  set("issued-previous-heading","直近の照合済み予測成績 · 第"+prev.round+"回");
  const official=node("p","issued-official",
    "公式本数字 "+prev.main.map(n=>String(n).padStart(2,"0")).join(" ") +
    "　 BONUS "+prev.bonus.map(n=>String(n).padStart(2,"0")).join(" "));
  history?.append(official);
  const table=node("div","issued-result-list");
  for(const t of prev.tickets){
    const line=node("div","issued-result-line");
    line.append(node("strong","","予測 "+t.ticket));
    line.append(node("span","","本 "+t.mainHits+"個 / B "+t.bonusHits+"個"));
    line.append(node("b","",t.grade));
    if(t.numbers?.length===7){
      line.append(node("span","issued-result-numbers",
        "事前発行: "+t.numbers.map(n=>String(n).padStart(2,"0")).join(" ")));
    }
    table.append(line);
  }
  history?.append(table);
}
function renderOperations(v) {
  const grid = clear("role-grid");
  for (const role of v.roles) {
    const card = node("article", "role-card");
    const head = node("div", "role-top");
    head.append(node("span", "role-icon", "✦"));
    head.append(pill(role.status, role.statusLabel));
    card.append(head);
    card.append(node("h3", "", role.label));
    const details = role.findings.filter(x => x.level !== "ok");
    card.append(node("p", "", details.length ? details[0].description : role.status === "ok" ? "担当領域を継続監視中" : "監査結果の取得待ち"));
    card.append(node("div", "role-findings", "監査: " + (role.findings.length ? role.findings.length + "項目" : "未取得")));
    grid.append(card);
  }
  set("champion-name", v.champion);
  set("production-round", v.production.target + (v.production.isCurrent ? "（次回向け）" : "（最後の記録）"));
  set("production-time", v.production.issuedAt);
  set("audit-time", "監査時刻: " + v.councilChecked);
  set("alerts-count", v.handoffs.length + v.inconsistencies.length + " 件");
  const list = clear("alert-list");
  for (const message of v.inconsistencies) {
    const item = node("article", "alert-item block");
    item.append(node("span", "alert-owner", "データ表示の注意"));
    item.append(node("p", "", message));
    list.append(item);
  }
  for (const issue of v.handoffs) {
    const item = node("article", "alert-item " + issue.priority);
    item.append(node("span", "alert-owner", issue.owner));
    item.append(node("p", "", issue.description));
    list.append(item);
  }
  if (!v.handoffs.length && !v.inconsistencies.length) {
    list.append(node("p", "all-clear", "✓ 対応が必要な監査事項はありません。"));
  }
  if (v.problems.length) {
    const issues = node("p", "error-line", "一部の最新データを取得できません。ブラウザから再読み込みしてください。");
    list.append(issues);
  }
}
const NS="http://www.w3.org/2000/svg";
const metricSelection={portfolio:"mean_delta_vs_random",v2:"mean_log_edge",adaptive:"mean_log_edge"};
function renderCommandCenter(ops){
  const plan=ops.operationsPlan;
  set("command-center-count",plan.counts.block+" 停止 / "+plan.counts.watch+" 要確認 / "+plan.counts.info+" 待機");
  set("command-center-overall",plan.overall==="block"?"重大な未対応事項があります":plan.overall==="watch"?"要確認事項を優先順位付きで表示":"監視中・重大な未対応なし");
  const grid=clear("command-center-grid");
  if(!plan.tasks.length){
    grid.append(node("p","command-empty","✓ 現在、追加対応が必要な事項はありません。"));return;
  }
  for(const task of plan.tasks){
    const card=node("article","command-card "+task.priority);
    const head=node("div","command-card-head");
    head.append(node("b","",task.owner));
    const tag=task.priority==="block"?"停止":task.priority==="watch"?"要確認":"待機";
    head.append(pill(task.priority==="info"?"ok":task.priority,tag));
    card.append(head);
    card.append(node("h4","",task.title));
    card.append(node("p","",task.detail));
    const next=node("div","command-next");
    next.append(node("strong","","次の安全な対応"));
    next.append(document.createTextNode(task.recommendedAction));
    card.append(next);
    if(task.url){
      const link=node("a","workflow-link","根拠・実行履歴を見る ↗");
      link.href=task.url;link.target="_blank";link.rel="noopener noreferrer";
      card.append(link);
    }
    grid.append(card);
  }
}
function renderWorkflowStatus(ops){
  set("monitor-timestamp",asJst(ops.generatedAt));
  set("monitor-commit",ops.sourceCommit.slice(0,12));
  set("workflow-summary",ops.healthyRuns+" / "+ops.workflows.length+" 正常終了（最新実行）");
  const grid=clear("workflow-grid");
  for(const w of ops.workflows){
    const box=node("article","workflow-card"),head=node("div","workflow-row");
    head.append(node("b","",w.label));
    head.append(pill(w.health==="running"||w.health==="warning"?"watch":w.health==="block"?"block":w.health==="ok"?"ok":"unknown",w.status));
    box.append(head);
    box.append(node("p","workflow-updated","最終実行 "+asJst(w.updatedAt)));
    if(w.failures!=null)box.append(node("span","workflow-note","直近5回の失敗: "+w.failures));
    if(w.url){const link=node("a","workflow-link","実行ログを見る ↗");link.href=w.url;link.rel="noopener noreferrer";link.target="_blank";box.append(link);}
    grid.append(box);
  }
  const freshness=el("snapshot-freshness");
  if(freshness){freshness.className="freshness"+(ops.outdated?" warn":"");freshness.textContent=ops.outdated?"更新が遅れています。GitHub Actions の実行状況を確認してください":"同一コミットに基づく監視データ";}
}
function svgEl(tag,attrs={},label=""){
  const e=document.createElementNS(NS,tag);
  for(const [key,value] of Object.entries(attrs))e.setAttribute(key,String(value));
  if(label)e.textContent=label;
  return e;
}
function renderSeriesGraph(series,field,baseline){
  const svg=svgEl("svg",{viewBox:"0 0 420 174",role:"img","aria-label":"将来検証"+series.length+"回の"+(field==="e_value"?"累積e値":"累積平均")});
  if(!series.length)return svg;
  const values=series.map(x=>x[field]);
  if(values.some(v=>typeof v!=="number"))return svg;
  const l=47,r=407,t=19,b=140;
  let low=Math.min(...values,baseline),high=Math.max(...values,baseline);
  const padding=Math.max((high-low)*.23,field==="mean_top7_hits"?.08:.00003);
  low-=padding;high+=padding;
  const xx=i=>l+(series.length===1?.5:i/(series.length-1))*(r-l);
  const yy=v=>b-(v-low)/(high-low)*(b-t);
  svg.append(svgEl("line",{x1:l,y1:b,x2:r,y2:b,stroke:"#4d6382","stroke-width":.7}));
  const zy=yy(baseline);
  svg.append(svgEl("line",{x1:l,y1:zy,x2:r,y2:zy,stroke:"#92a4bb","stroke-width":1,"stroke-dasharray":"4 5"}));
  svg.append(svgEl("text",{x:3,y:zy+4,fill:"#8ba5c2","font-size":10},Number.isInteger(baseline)?String(baseline):baseline.toFixed(3)));
  svg.append(svgEl("polyline",{points:values.map((v,i)=>xx(i)+","+yy(v)).join(" "),fill:"none",stroke:"#6ae4d7","stroke-width":2.5,"stroke-linecap":"round","stroke-linejoin":"round"}));
  for(let i=0;i<series.length;i++){
    const dot=svgEl("circle",{cx:xx(i),cy:yy(values[i]),r:3,fill:"#8bf4eb",stroke:"#081829","stroke-width":1});
    dot.append(svgEl("title",{},"第"+series[i].round+"回: "+values[i].toFixed(7)));
    svg.append(dot);
  }
  svg.append(svgEl("text",{x:l,y:164,fill:"#8ba5c2","font-size":10},"第"+series[0].round+"回"));
  svg.append(svgEl("text",{x:r,y:164,fill:"#8ba5c2","font-size":10,"text-anchor":"end"},"第"+series.at(-1).round+"回"));
  return svg;
}
function renderResearchApplication(ops){
  const g=ops.researchApplication;
  const list=clear("application-review-list");
  if(g.status!=="research_review_ready_only"){
    set("application-health",g.status==="not_yet_published"?"初回研究結果待ち":"整合性を要確認");
    for(const id of ["application-papers","application-verified","application-null"])set(id,"—");
    if(list)list.append(node("p","muted",g.status==="stale_or_unsafe"?
      "過去の研究ゲート報告は、現在の抽せん履歴・研究ガード・安全条件で再検証できません。旧数値を最新成果として表示しません。":
      "研究ゲートの結果が未公開、または検証できません。"));
    return;
  }
  set("application-health",g.trustedSource?"人の手法審査待ち":"抽せん結果の二重照合待ち");
  set("application-papers",String(g.papers)+" 件");
  set("application-verified",String(g.verifiedDois)+" 件");
  set("application-null","安全性検査済み");
  const topics={
    calibration:"予測確率の校正",
    online_evaluation:"オンライン学習の評価",
    anytime_evidence:"逐次検定・e値",
    distribution_shift:"時系列の変化",
    selection_bias:"多重比較・過剰適合",
    ensemble:"複数モデルの統合"
  };
  if(!list)return;
  if(!g.tasks.length){
    list.append(node("p","muted","現在、有効な研究計画はありません。"));
    return;
  }
  for(const item of g.tasks){
    const row=node("article","application-review");
    const heading=node("div","application-review-heading");
    heading.append(node("strong","",topics[item.topic]));
    heading.append(node("span","",item.twoProviderMatches+" 件の二重照合済み参考情報"));
    row.append(heading);
    row.append(node("p","",item.status==="bibliography_needs_verification"?
      "次の対応：論文の書誌情報を独立して照合。手法の実行は不可。":
      "次の対応：全文・仮定・再現性・ライセンスを人が審査。実験と本番採用は未承認。"));
    list.append(row);
  }
}
function renderResearchPriorities(ops){
  const p=ops.researchPriorities,list=clear("research-queue-list");
  if(p.status!=="audited_research_plan"){
    set("research-queue-status",p.status==="not_yet_published"?"初回計画待ち":"整合性を要確認");
    set("research-queue-count","安全な最新アクションはまだ確定していません。");
    if(list)list.append(node("p","muted",p.status==="stale_or_unsafe"?
      "既存の研究計画は現在のデータ・検証状態・安全条件と整合していません。更新済みの新しい計画が届くまで掲載を保留します。":
      "研究プランナーの報告を待機中です。"));
    return;
  }
  set("research-queue-status",p.counts.block?"優先対応あり":p.counts.watch?"要確認事項あり":"監視継続");
  set("research-queue-count","停止 "+p.counts.block+" / 要確認 "+p.counts.watch+
      " / 待機 "+p.counts.info+"（全 "+p.totalTasks+" 件）");
  if(!list)return;
  if(!p.tasks.length){
    list.append(node("p","muted","新しい対応項目はありません。研究ガードは継続監視しています。"));
    return;
  }
  const labels={block:"最優先",watch:"要確認",info:"待機"};
  for(const t of p.tasks){
    const el=node("article","research-queue-item "+t.priority);
    const header=node("div","research-queue-head");
    header.append(node("strong","",t.title));
    header.append(node("span","",labels[t.priority]));
    el.append(header);
    el.append(node("p","",t.reason));
    const step=node("div","research-queue-next");
    step.append(node("b","","次の対応："));
    step.append(document.createTextNode(t.nextStep));
    el.append(step);
    list.append(el);
  }
}
function renderAlwaysOn(ops){
  const a=ops.alwaysOnActivity, container=clear("always-on-paper-list");
  if (a.status==="not_yet_started" || a.status==="invalid_or_unsafe"){
    set("always-on-health",a.status==="not_yet_started"?"初回実行待ち":"要確認");
    for(const key of ["always-on-count","always-on-time","always-on-activity","always-on-mode"])set(key,"—");
    set("always-on-search","検索待ち");
    container.append(node("p","muted","監査活動の記録がまだないか、安全な表示を確認できません。"));
    return;
  }
  const prefrozenBlock = a.stale && ops.scientificValidation?.blocker === "missing_original_prefrozen_701";
  set("always-on-health",prefrozenBlock?"第701回事前凍結欠損・研究監査保留":a.stale?"更新遅延":a.observationOnly?"情報監査のみ・登録済み検証停止":a.status==="online_unavailable"?"接続要確認":ops.scientificValidation?.independent?"独立検証を継続中":"記録更新中");
  set("always-on-count",String(a.sequence)+" 回");
  set("always-on-time",asJst(a.lastActivity));
  set("always-on-activity",a.activity);
  set("always-on-mode",a.observationOnly?"第701回事前凍結欠損・監査限定":a.researchMode==="SEARCH"?"探索許可":a.researchMode==="VALIDATION_ONLY"?"検証限定":"新データ待ち");
  const searchStatus = a.searchStatus.startsWith("unavailable:")?"通信失敗":a.searchStatus==="searched"?"文献検索済み":a.searchStatus==="no_relevant_metadata"?"関連論文なし":"次の巡回で検索";
  set("always-on-search",searchStatus);
  if (!a.papers.length){
    container.append(node("p","muted","まだ候補文献はありません。オンライン調査の成功後に表示します。"));
    return;
  }
  for(const p of a.papers){
    const item=node("article","always-on-paper");
    const anchor=node("a","always-on-doi",p.title+" ↗");
    anchor.href=p.url;anchor.target="_blank";anchor.rel="noopener noreferrer";
    item.append(anchor);
    item.append(node("p","",p.year+"年 · 未検証の研究候補"));
    container.append(item);
  }
}
function renderScientific(ops){
  const v=ops.scientificValidation;
  const plot=clear("science-e-plot");
  if(v.status!=="verified_diagnostic_only"){
    const label=v.status==="not_yet_published"?"最初の研究レポートを待っています。":
      v.blocker==="missing_original_prefrozen_701"?
      "第701回は事前記録がないため旧手順で採点できません。":
      v.blocker==="independent_review_pending"?"第707回以降の事前記録と研究報告の照合待ちです。":
      "現在の原データ・登録証拠との整合を確認できず、研究指標を非表示にしています。";
    set("science-future-pill",v.status==="not_yet_published"?"研究データ待ち":"要確認");
    for(const id of ["science-four-top7","science-five-top7","science-log-delta","science-ci",
                     "science-p","science-e","science-max-e","science-trusted"])set(id,"—");
    if(plot)plot.append(node("p","muted",label));
    return;
  }
  const sign=n=>(n>=0?"+":"")+n.toFixed(7);
  set("science-four-top7",v.originalTop7.toFixed(3)+" 個");
  set("science-five-top7",v.candidateTop7.toFixed(3)+" 個");
  set("science-log-delta",sign(v.candidateLog-v.originalLog));
  set("science-ci","["+sign(v.pairedCI.low95)+", "+sign(v.pairedCI.high95)+"]");
  set("science-p","p="+v.adjustedExploratoryP.toFixed(4)+"（"+v.nullWorlds+"世界）");
  set("science-e",v.eValue.toFixed(4));
  set("science-max-e",v.maxE.toFixed(4));
  set("science-threshold",v.threshold.toFixed(0));
  set("science-trusted",v.futureDraws+" 回");
  set("science-future-pill",v.futureDraws===0?"未来データ待ち":v.thresholdCrossed?"要監査・自動採用なし":"未来の観測中");
  if(!plot)return;
  if(!v.series.length)plot.append(node("p","science-empty","まだ独立した将来結果はありません。将来e値は中立値1で開始します。"));
  else {
    plot.append(renderSeriesGraph(v.series,"e_value",1));
    if(v.independent)plot.append(node("p","science-note","第707回から独立して検証しています。第701〜706回はこの集計に含めません。第"+v.pendingTarget+"回（"+v.pendingDate+"）の予測は事前記録済みです。"));
  }
}
function renderPredictionMetrics(ops){
  const m=ops.predictionMetrics;
  const show=(id,value)=>set(id,value);
  const format=(v,digits=4)=>typeof v==="number"&&Number.isFinite(v)?
    (v>=0?"+":"")+v.toFixed(digits):"—";
  const amount=v=>typeof v==="number"&&Number.isFinite(v)?v.toLocaleString("ja-JP")+" 円":"—";
  const h=m.historical,r=m.randomBaseline,c=m.calibration,p=m.referencePayout,o=m.futureOos;
  show("metric-history-scope",h.status==="historical_only"?
    "第"+h.start+"〜"+h.end+"回 / "+h.rounds+"回 / 過去検証":"未確認（"+h.status+"）");
  show("metric-history-hits",h.status==="historical_only"?
    h.top7.toFixed(4)+"個（理論 "+h.uniform.toFixed(4)+"個）":"—");
  show("metric-history-delta",format(h.delta));
  show("metric-random-scope",r.status==="historical_only"?
    r.rounds+"回 / 同条件ランダム比較":"未確認（"+r.status+"）");
  show("metric-random-max",r.status==="historical_only"?format(r.maxDelta)+"個":"—");
  show("metric-random-score",format(r.scoreDelta));
  show("metric-calibration-scope",c.status==="descriptive_only"?
    c.trusted+"/"+c.horizon+"回 / 未来OOS・途中経過":"未確認（"+c.status+"）");
  show("metric-calibration-log",format(c.logImprovement,8));
  show("metric-calibration-brier",format(c.brierImprovement,8));
  show("metric-payout-scope",p.status==="historical_hypothetical_only"?
    p.tickets+"口 / 公表当選額による仮定の試算":"未確認（"+p.status+"）");
  show("metric-payout-cost",amount(p.cost));
  show("metric-payout-return",p.roi==null?"—":(p.roi*100).toFixed(2)+"%（"+amount(p.payout)+"）");
  show("metric-future-evidence",o.status==="diagnostic_only"?
    o.trusted+"/"+o.horizon+"回 / 予測優位性は未確認"+(o.policyPreRegistered?"":" / 確認規則の登録が事後"):
    "正式な未来証拠は未確認");
}

function renderR25Oos(ops){
  const r=ops.r25Oos;
  const labels={not_registered:"事前登録情報なし",invalid_or_unverified:"整合性・照合異常",awaiting_first_freeze:"初回凍結待ち",active:"将来検証中",attention:"要確認",complete:"26回照合完了"};
  set("r25-status",labels[r.status]||"未確認");
  set("r25-integrity",r.integrity===true?"一致":r.integrity===false?"未確認・異常":"—");
  for(const k of ["frozen","graded","complete"])set("r25-"+k,r[k]==null?"—":r[k]+" / "+r.horizon);
  for(const a of ["R100","R25"]){
    const p=r.arms[a];
    set("r25-"+a.toLowerCase(),p?.roi==null?"未採点":(p.roi*100).toFixed(2)+"%（"+formatInt(p.payout)+"円 / "+formatInt(p.cost)+"円）");
  }
  const list=a=>a.length?a.map(t=>"第"+t+"回").join("、"):"なし";
  const gaps=r.missed.length?"　抽せん前の記録がない回は補完できないため、固定期間の26回分は揃いません。":"";
  set("r25-issues",r.integrity===true?
    "事前記録なし "+list(r.missed)+" ／ 採点待ち "+list(r.ungraded)+" ／ 払戻未確認 "+list(r.incomplete)+gaps:
    "研究証拠を確認できません。");
}
function renderProspective(ops){
  const host=clear("prospective-trends");
  for(const tab of SERIES_TABS){
    const data=ops.series[tab.id],card=node("article","panel prospective-panel"),top=node("div","panel-heading");
    top.append(node("h3","",tab.label));
    top.append(node("span","label-outline",data.length+"回 / 事前凍結実績"));
    card.append(top);
    const choices=node("div","metric-tabs");
    for(const metric of tab.choices){
      const btn=node("button","metric-tab"+(metric.id===metricSelection[tab.id]?" active":""),metric.label);
      btn.type="button";btn.setAttribute("aria-pressed",metric.id===metricSelection[tab.id]?"true":"false");
      btn.addEventListener("click",()=>{metricSelection[tab.id]=metric.id;renderProspective(ops);});
      choices.append(btn);
    }
    card.append(choices);
    const plot=node("div","prospective-plot");
    if(!data.length)plot.append(node("div","prospective-empty","まだ実際の未来結果はありません。事前凍結・照合後に表示します。"));
    else{
      const selected=tab.choices.find(x=>x.id===metricSelection[tab.id])||tab.choices[0];
      plot.append(renderSeriesGraph(data,selected.id,selected.zero));
      const last=data.at(-1)[selected.id];
      plot.append(node("p","prospective-latest","累積平均: "+(last==null?"未取得":last.toFixed(selected.id==="mean_top7_hits"?3:6))));
    }
    card.append(plot);card.append(node("p","prospective-caption",tab.description));host.append(card);
  }
}
function appendOperationalWarnings(ops){
  const list=el("alert-list");if(!list)return;
  if(ops.alerts.length)list.querySelector(".all-clear")?.remove();
  for(const a of ops.alerts){
    const item=node("article","alert-item "+(a.severity==="block"?"block":"watch"));
    item.append(node("span","alert-owner",a.source));
    item.append(node("p","",a.description));
    if(a.url){const link=node("a","workflow-link","実行ログ ↗");link.href=a.url;link.target="_blank";link.rel="noopener noreferrer";item.append(link);}
    list.append(item);
  }
}
export function renderResearchHealth(ops){
  const area=clear("research-health-grid");
  if(!area)return;
  const h=ops?.researchHealth;
  if(h?.status!=="available"){
    set("research-health-meta",h?.status==="stale"?"公開データが古いため現在の判定は確認できません":h?.status==="invalid"?"4軸の整合性を確認できません":"4軸監視データ未取得");
    return;
  }
  set("research-health-meta","第"+h.round+"回 ／ 入力ソース"+(h.trusted?"照合済み":"未確認")+" ／ "+asJst(h.checkedAt));
  const sub={main:"",legacy:"従来手順：",independent:"独立手順：",heartbeat:"活動証跡：",readiness:"準備状況：",priority_queue:"優先順位："};
  for(const w of h.workers){
    const card=node("article","panel research-health-card");
    card.append(node("h3","",WORKER_NAMES[w.name]));
    const axis=(label,entries)=>{
      const group=node("div","research-health-axis");
      group.append(node("small","",label));
      for(const [key,status,detail] of entries){
        const row=node("div","research-health-result");
        const tone=["SUCCESS","CURRENT","CURRENT_PREFROZEN","checked_healthy","healthy","ok","pass"].includes(status)?"ok":
          ["FAILED","TIMED_OUT","PROVENANCE_INVALID","RECOVERY_EVIDENCE_INVALID","INVALID_SCIENTIFIC_REVIEW"].includes(status)?"block":"watch";
        row.append(pill(tone,(sub[key]||"")+(AXIS_LABELS[status]||"確認できません")));
        if(detail)row.append(node("p","muted",detail));
        group.append(row);
      }
      card.append(group);
      return group;
    };
    const op=axis("稼働", [["main",w.operation.status,
      (w.operation.created_at?asJst(w.operation.created_at)+" ／ ":"")+"監視許容 "+w.operation.tolerance_hours+"時間"]]);
    if(w.runUrl){const link=node("a","research-health-run","Actions実行ログ");link.href=w.runUrl;op.append(link);}
    axis("安全制約",Object.entries(w.safety).map(([k,v])=>[k,v]));
    axis("成果物",Object.entries(w.artifact).map(([k,v])=>[k,v.status,
      [v.round!==null?"第"+v.round+"回":"",v.pending_target!==null?"対象 第"+v.pending_target+"回":"",
       v.last_activity_at?asJst(v.last_activity_at):""].filter(Boolean).join(" ／ ")]));
    const s=w.science;
    axis("科学的有効性",[["main",s.status,[s.verified_draws!==null?"検証 "+s.verified_draws+"回":"",
      s.current_e_value!==null?"e値 "+s.current_e_value.toPrecision(4):"",
      s.threshold!==null?"閾値 "+s.threshold:""].filter(Boolean).join(" ／ ")]]);
    area.append(card);
  }
}

function renderMethodReview(v,r){
  const root=clear("method-review");
  if(!root)return;
  if(!v){root.append(node("p","muted","比較の根拠を確認できないため判定を保留しています。"));return;}
  const names={random:"一様ランダム",champion:"Champion",matched_ensemble:"同条件の32組平均"};
  const notes={
    incomplete_26_draw_future_holdout:"検証があと"+(26-v.history.length)+"回必要",
    confirmation_rule_not_prefrozen_before_first_outcome:"初回結果より前に判定基準を固定していないため、回数を満たしても新たな事前登録が必要",
    no_confirmed_prospective_predictive_edge:"将来データでの優位性が未確認",
    random_baseline_promotion_gate_not_met:"ランダム比較の採用条件が未達",
    matched_ensemble_promotion_gate_not_met:"32組平均との比較条件が未達"
  };
  const states={diagnostic_only:"参考評価のみ・判定基準の事前登録なし",collecting:"将来検証中",stop_review:"採用見送り・研究継続の要否を審査",human_review:"人による採用審査の対象"};
  const n=v.history.length;
  root.append(node("p","science-note",states[v.status]+" ／ 検証 "+n+"/26回・除外 "+v.excluded+"回"));
  root.append(node("p","muted",v.candidate+" ／ Champion "+v.champion));
  const grid=node("div","prediction-summary-grid");
  for(const [k,label] of Object.entries(names)){
    const s=v.summary[k], item=node("div");
    item.append(node("small","",label+"との差"),node("strong","",(s.mean>0?"+":"")+s.mean.toFixed(4)),
      node("small","",s.wins+"勝 / "+n+"回"));
    const range=sensitivity(v.history,k);
    if(range)item.append(node("small","","1回ずつ除いた平均差 "+range.map(x=>x.toFixed(4)).join(" ～ ")));
    grid.append(item);
  }
  root.append(grid,node("p","science-note","候補の平均スコアから比較対象の平均を引いた値です。同点は勝ちに含めません。モデルの採用・停止は自動実行しません。"));
  if(n>=2)root.append(node("p","muted","1回ずつ除いた範囲がゼロをまたぐと、どの回を除くかで優劣が逆転します。この範囲は信頼区間ではありません。"));
  if(Array.isArray(v.review_blockers) && v.review_blockers.length){
    root.append(node("h4","","本番採用に向けた未達項目"));
    const list=node("ul","muted");
    for(const code of v.review_blockers)list.append(node("li","",Object.hasOwn(notes,code)?notes[code]:"追加の監査確認が必要"));
    root.append(list);
  }
  if(v.reference_disagreement)root.append(node("p","muted","比較対象によって優劣が変わります。"));
  if(v.weakening.length)root.append(node("p","muted","前半の優位が後半に消失（各"+Math.floor(n/2)+"回）："+v.weakening.map(k=>names[k]).join("、")+"。過学習の有無は未確定です。"));
  const details=node("details","incident-log");
  details.append(node("summary","","回別の差を見る（ランダム ／ Champion ／ 32組平均）"));
  for(const x of [...v.history].reverse())details.append(node("p","muted","第"+x.round+"回　"+Object.keys(names).map(k=>x[k].toFixed(4)).join(" ／ ")));
  root.append(details);
  root.append(node("h4","","別研究の診断 · 過去データで選んだ上位3候補"));
  if(!r){root.append(node("p","muted","同じ抽せん履歴での再評価を確認できません。"));return;}
  const diagnostics=node("div","prediction-summary-grid");
  for(const [label,value,caption] of [
    ["候補間の共通数字",(r.common_total/r.pairs).toFixed(2)+" / 7","全数字一致 "+r.identical_pairs+" / 72組"],
    ["重複で省略した試行",r.skipped+" / "+r.attempts,"直近の評価試行 "+r.evaluated+"件"],
    ["評価試行1,000件あたりの適合度差",r.gain_per_1000===null?"比較不可":r.gain_per_1000.toExponential(3),"上位3候補の適合度の幅 "+r.fitness_spread.toExponential(3)]
  ]){
    const item=node("div");
    item.append(node("small","",label),node("strong","",value),node("small","",caption));
    diagnostics.append(item);
  }
  if(r.effective_profiles){
    root.append(node("p","science-note","上位3候補で選択に影響した特徴の組み合わせは"+r.effective_profiles+"種類。"+
      "特徴を種類ごとに一定値に置き換え、24回中6回以上で上位7数字が変わるかを調べました。"+
      (r.unknown_effects?"計算できなかった候補と特徴の組み合わせは"+r.unknown_effects+"件です。":"")+
      "この違いだけでは予測手法の独立性は確認できません。"));
  }
  root.append(diagnostics,node("p","muted","第"+r.round+"回までの直近24回で、各回の上位7数字を3通りの候補ペアで比較。過去の同じデータでの反復選抜には過学習のリスクがあります。評価試行数は計算量の目安で、将来の当選率や処理時間を示しません。"));
}
function renderHistory(ops) {
  const area=clear("reliability-grid");
  if(!area)return;
  if(!ops?.reliability){
    area.append(node("p","muted",ops?.outdated?"公開情報が古いため集計を保留しています。":"履歴を取得できません。"));
    return;
  }
  const rate=(a,b)=>b ? (100*a/b).toFixed(1)+"%（"+a+"/"+b+"）":"算出不可";
  const period=s=>s===null?"算出不可":s<60?s+"秒":s<3600?Math.round(s/60)+"分":(s/3600).toFixed(1)+"時間";
  const link=(id,label)=>{
    const a=node("a","research-health-run",label);
    a.href="https://github.com/Joker7822/LOTO7_AI_AGENT/actions/runs/"+id;
    return a;
  };
  for(const [key,name] of Object.entries(WORKER_NAMES)){
    const v=ops.reliability[key], card=node("article","panel research-health-card");
    card.append(node("h3","",name));
    area.append(card);
    if(!v){card.append(node("p","muted","履歴を確認できません。"));continue;}
    const fact=(label,value)=>{
      const row=node("div","fact-row");
      row.append(node("span","",label),node("b","",value));
      card.append(row);
    };
    fact("実行失敗率",rate(v.failed,v.evaluated));
    fact("障害件数（前週 → 直近7日）",v.previous+" → "+v.recent);
    fact("平均復旧時間（MTTR）",period(v.mttr));
    fact("平均稼働時間（MTBF）",period(v.mtbf));
    if(key==="pair_context")fact("自動再実行の成功率",rate(v.succeeded,v.automatic));
    const details=node("details","incident-log");
    details.append(node("summary","", "障害 "+v.incidents+"件 ／ 未復旧 "+Number(v.unresolved)+"件 ／ 集計除外 "+v.excluded+"件"));
    for(const i of v.history){
      const line=node("p","muted");
      const cause={failure:"失敗",startup_failure:"起動失敗",timed_out:"時間超過",action_required:"要対応"}[i.cause];
      line.append(link(i.run,asJst(i.at)+" "+cause)," → ",i.restored?link(i.restored,period(i.seconds)+"で実行復帰"):"未復旧");
      details.append(line);
    }
    if(v.incidents>5)details.append(node("small","muted","直近5件を表示"));
    card.append(details);
  }
}

function renderExclusion(ops){
  const panel=clear("exclusion-results");
  if(!panel)return;
  const d=ops?.exclusion;
  if(!d){
    panel.append(node("p","muted","正式発行と抽せん結果の照合データを確認できません。"));
    return;
  }
  const {n,kept,one,two,last}=d;
  panel.append(node("p","muted",(ops.outdated?"更新遅延中 · ":"")+"第709回からの正式発行分　照合済み "+n+"回"));
  for(const [rounds,label] of [[d.waiting,"結果確認待ち"],[d.held,"記録不足・不一致で保留"]]){
    if(rounds.length)panel.append(node("p","muted",label+"　"+rounds.map(t=>"第"+t+"回").join("、")));
  }
  if(!n)return;
  const cards=node("div","layout-kpis");
  const percentOf=(k,total)=>(100*k/total).toFixed(2)+"%";
  for(const [title,value,note] of [
    ["本数字7個を残した回",kept+" / "+n+"回",percentOf(kept,n)+" ／ 無作為 "+percentOf(435,666)],
    ["除外した中の本数字",(one+2*two)+" / "+(2*n)+"個",percentOf(one+2*two,2*n)+" ／ 無作為 "+percentOf(7,37)],
    ["6等以上が当たった回",d.wins+" / "+n+"回","うち7個を残した回 "+d.retainedWins+"回"]
  ]){
    const card=node("div");
    card.append(node("span","",title),node("strong","",value),node("span","",note));
    cards.append(card);
  }
  panel.append(cards,
    node("p","","直近の照合　第"+last.round+"回　"+(last.missed?"本数字を"+last.missed+"個除外":"本数字7個を維持")+" ／ "+(last.won?"6等以上あり":"全5口落選")),
    node("p","muted","除外した本数字の個数　0個 "+kept+"回 ／ 1個 "+one+"回 ／ 2個 "+two+"回"),
    node("p","explain","第709回は集計開始時に結果が判明済みです。"+
      (d.future?"第710回以降に本数字7個を残したのは"+d.future+"回中"+d.futureKept+"回です。":"第710回以降はまだ照合がありません。")+
      "無作為の基準は37個から2個を選んだ場合です。本数字7個を残しても、5口への分かれ方で外れることがあります。途中の成績だけでは優位性を判断できません。"));
}

export function layoutData(live) {
  const d=live?.layout, n=live?.rounds;
  const valid=(x,max)=>Number.isSafeInteger(x)&&x>=0&&x<=max;
  if(!d||live.status!=="verified"||!Number.isSafeInteger(n)||n<1||
     !valid(d.wins,Math.min(n,live.winning_tickets))||!valid(d.fifth,d.wins)||
     !valid(d.spread,n-d.wins)||!valid(d.compared,n)||d.minimum!==26||
     !Array.isArray(d.models)||d.models.length!==4||
     typeof d.focus!=="string"||d.focus.length>100)return null;
  const current=d.plan_a_compared!==undefined;
  if(current&&!valid(d.plan_a_compared,d.compared))return null;
  const base=d.models[0];
  if(!base||base.gained!==0||base.lost!==0||base.wins>d.wins||base.fifth>d.fifth)return null;
  for(const m of d.models){
    if(!m||!valid(m.wins,d.compared)||!valid(m.fifth,m.wins)||
       !valid(m.gained,d.compared-base.fifth)||!valid(m.lost,base.fifth)||
       m.fifth!==base.fifth+m.gained-m.lost)return null;
    if(current&&(!valid(m.gained6,d.compared-base.wins)||!valid(m.lost6,base.wins)||
       m.wins!==base.wins+m.gained6-m.lost6||m.gained6>m.wins||
       (m===base&&(m.gained6!==0||m.lost6!==0))))return null;
  }
  return d;
}

function renderLayout(ops){
  const panel=clear("layout-results");
  if(!panel)return;
  const live=ops?.prizeTotals?.live, d=layoutData(live);
  if(!d){panel.append(node("p","muted","検証済みの集計を取得できません。"));return;}
  const n=live.rounds, losses=n-d.wins;
  const rate=x=>(100*x/n).toFixed(2)+"%";
  const cards=node("div","layout-kpis");
  for(const [label,value,note] of [
    ["6等以上",rate(d.wins),d.wins+" / "+n+"回"],
    ["5等以上",rate(d.fifth),d.fifth+" / "+n+"回"],
    ["全5口が落選",losses+"回","うち本数字が分散 "+d.spread+"回"]
  ]){
    const card=node("div");
    card.append(node("span","",label),node("strong","",value),node("span","",note));
    cards.append(card);
  }
  panel.append(node("p","muted",(ops.outdated?"更新遅延中 · ":"")+"正式発行　検証済み "+n+"回 ／ 除外 "+live.excluded_rounds+"回 ／ 判定待ち "+live.pending_rounds+"回"),cards,
    node("p","explain","発行時刻と抽せん結果を検証できた回のみ集計。分散は本数字が5口全体に4個以上あり、各口では3個以下だった落選回です。"));
  if(!d.compared){panel.append(node("p","muted","配置比較の対象なし"));return;}
  const current=d.plan_a_compared!==undefined;
  panel.append(node("h3","","配置の比較研究　"+d.compared+"回"),
    node("p","muted","旧方式を含む各回の正式5口で、同じ35数字の配置を変更。直前104回の記録が揃う回が対象です。"+
      (current?"獲得は変更後だけ、喪失は元の配置だけで6等以上が当たった回数です。":"増減は5等以上の回数差です。")));
  const table=node("table"), head=table.createTHead().insertRow(), body=table.createTBody();
  for(const label of ["配置","6等以上","5等以上",current?"獲得 / 喪失":"増減"])head.append(node("th","",label));
  d.models.forEach((m,i)=>{
    const row=body.insertRow(), diff=m.gained-m.lost;
    const delta=current?m.gained6+" / "+m.lost6:(diff>0?"+":"")+diff+"回";
    row.append(node("th","",["元の配置","3数字","4数字","5等以上特化"][i]),node("td","",m.wins+"回"),node("td","",m.fifth+"回"),node("td","",i?delta:"基準"));
  });
  panel.append(table);
  if(!current){
    panel.append(node("p","muted","案Aの選択状況は次回の集計更新後に表示します。"));
    return;
  }
  const progress=node("progress");
  progress.max=d.minimum;progress.value=Math.min(d.minimum,d.plan_a_compared);
  progress.setAttribute("aria-label","案Aの最低比較回数までの進捗");
  panel.append(node("b","","案Aの正式発行分　"+d.plan_a_compared+"回（最低"+d.minimum+"回）"),progress,
    node("p","layout-focus",d.focus),
    node("p","explain","研究用の選択は案Aだけで判定します。6等以上の増加に十分な裏付けがあり、上位等級や直近の成績が悪化しない場合に限ります。本番への自動採用はありません。"));
}

async function refresh(){
  if(busy)return;
  busy=true;const button=el("refresh");
  if(button)button.disabled=true;set("refresh-label","更新中");
  set("load-status","公開データを確認中");
  let stage="公開JSON取得・検証";
  try{
    const now=new Date();
    const loaded=await loadPublishedSnapshot(fetch,now);
    stage="表示データ変換";
    const ops=loaded.snapshot;
    const view=buildView(ops.sources,{},now);
    if(ops.outdated&&view.state==="ok"){view.state="watch";view.stateLabel="監視データが古くなっています";}
    if((ops.alerts.some(a=>a.severity==="block")||ops.operationsPlan.overall==="block")&&view.state!=="unknown"){view.state="block";view.stateLabel="一部の自動処理で異常を確認";}
    stage="画面描画";
    renderOverview(view);
    set("fetched-at",
      "画面再取得: "+asJst(now.toISOString())+
      " ／ 公開データ作成: "+asJst(ops.generatedAt)+
      " ／ 取得先: "+(loaded.source.includes("raw.githubusercontent.com")?"GitHub Raw":"GitHub Pages")+
      (ops.outdated?" ／ 更新遅延あり":""));
    renderLayout(ops);
    renderExclusion(ops);
    renderPredictionTabs(ops,view);
    renderProgress(view);renderResearch(view);renderOperations(view);renderRoiCashV2(ops);renderIssuedPredictions(ops);renderRecoveredPrediction(ops);
    renderMethodReview(ops.methodReview,ops.recursiveReview);renderHistory(ops);renderResearchHealth(ops);renderWorkflowStatus(ops);renderR25Oos(ops);renderPredictionMetrics(ops);renderProspective(ops);renderScientific(ops);renderAlwaysOn(ops);renderResearchApplication(ops);renderResearchPriorities(ops);renderCommandCenter(ops);appendOperationalWarnings(ops);
    set("alerts-count",view.handoffs.length+view.inconsistencies.length+ops.alerts.length+" 件");
    el("main").removeAttribute("data-load-error");
    set("load-status",ops.outdated?"公開データに更新遅延あり":"公開データを取得済み");
    el("load-status").parentElement.classList.toggle("warning",ops.outdated);
    document.title=(view.state==="ok"?"● ":view.state==="watch"?"◐ ":"！ ")+"LOTO7 AI AGENT | 現在の状態";
  }catch(e){
    // Do not mix a failed refresh with previously verified results or workflow badges.
    el("main").setAttribute("data-load-error","");
    set("load-status","公開データを確認できません");
    el("load-status").parentElement.classList.add("warning");
    document.title="！ LOTO7 AI AGENT | 更新失敗";
    const unavailable=buildView({});
    renderOverview(unavailable);
    renderOperations(unavailable);
    set("draw-description","抽せん結果を確認できません");
    set("alerts-count","取得失敗");
    clear("progress-grid")?.append(node("p","muted","将来検証の進捗を確認できません。"));
    clear("prospective-trends");
    set("overall-status",stage+"に失敗しました");
    set("fetched-at","更新失敗: "+new Date().toLocaleString("ja-JP",{timeZone:"Asia/Tokyo"})+" JST");
    const light=el("overall-light");if(light)light.className="status-light unknown";
    set("snapshot-freshness","未取得・通信状況を確認してください");
    const list=clear("alert-list");list?.append(node("p","error-line",stage+": "+String(e.message||"監視情報の取得失敗")));
    renderRoiCashV2({roiCashV2:{status:"unavailable"}});
    renderLayout(null);
    renderExclusion(null);
    renderPredictionTabs(null,null);
    renderIssuedPredictions({issuedPrediction:{status:"unavailable"}});
    renderRecoveredPrediction(null);
    renderMethodReview(null);renderHistory(null);renderResearchHealth(null);
  }finally{busy=false;if(button)button.disabled=false;set("refresh-label","更新");}
}
for(const link of document.querySelectorAll("[data-expand-research]")){
  link.addEventListener("click",()=>{
    const details=el("research-details");
    if(details)details.open=true;
  });
}
if(location.hash==="#research-details" || location.hash.startsWith("#always-on-accuracy") ||
   location.hash.startsWith("#research-application") || location.hash.startsWith("#advanced-validation") ||
   location.hash==="#research" || location.hash==="#prediction-metrics"){
  const details=el("research-details");
  if(details)details.open=true;
}
installPredictionTabs();
el("refresh")?.addEventListener("click",refresh);
document.addEventListener("visibilitychange",()=>{if(!document.hidden)refresh();});
setInterval(()=>{if(!document.hidden)refresh();},REFRESH_MS);
refresh();
