import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {predictionTabFromHash,predictionTabView} from "../prediction-tabs.mjs";
import {normalizeSnapshot,normalizeIssuedPrediction} from "../telemetry.mjs";
import {buildView} from "../model.mjs";
const html=readFileSync(new URL("../index.html",import.meta.url),"utf8");
const app=readFileSync(new URL("../app.js",import.meta.url),"utf8");
const snapshot=JSON.parse(readFileSync(new URL("../data/dashboard_snapshot.json",import.meta.url),"utf8"));
test("two accessible panels use distinct history and live content",()=>{
  for(const name of ["history","live"]){
    assert.match(html,new RegExp('role="tab" id="prediction-tab-'+name+'" aria-controls="prediction-panel-'+name+'"'));
    assert.match(html,new RegExp('id="prediction-panel-'+name+'" role="tabpanel" aria-labelledby="prediction-tab-'+name+'"'));
  }
  const historical=html.slice(html.indexOf('id="prediction-panel-history"'),html.indexOf('id="prediction-panel-live"'));
  assert.match(historical,/id="history-tab-rounds"/);
  assert.match(historical,/44990515557\/artifacts\/14742025156/);
  assert.doesNotMatch(historical,/id="issued-ticket-grid"/);
  assert.match(app,/panel.hidden=!selected/);
  assert.match(app,/ArrowLeft/);
  assert.match(app,/renderPredictionTabs\(null,null\)/);
});
test("deep links select the correct tab",()=>{
  assert.equal(predictionTabFromHash("#roi-v2"),"history");
  assert.equal(predictionTabFromHash("#issued-predictions"),"live");
  assert.equal(predictionTabFromHash("#prediction-panel-history"),"history");
  assert.equal(predictionTabFromHash("#prediction-panel-live"),"live");
  assert.equal(predictionTabFromHash("#operations"),null);
});
test("summary and LIVE agree through a year boundary, missing data and stale schedules",()=>{
  const source={status:"ok",verification:"verified_two_result_sources",latest:{round:709},
    sources:{official_schedule:{round:710,date:"2027-01-08"}}};
  const ops={issuedPrediction:{status:"published",targetRound:709},outdated:false};
  const state=()=>predictionTabView(ops,buildView({source}));
  assert.equal(state()["quick-prediction-state"],"第710回 未発行");
  assert.equal(state()["live-tab-state"],"発行待ち");
  assert.match(state()["live-tab-date"],/2027\/01\/08/);
  const missing=predictionTabView({issuedPrediction:normalizeIssuedPrediction(null)},buildView({source}));
  assert.equal(missing["quick-prediction-state"],"確認待ち");
  assert.equal(missing["live-tab-state"],"最新状態は未確認");
  ops.issuedPrediction.targetRound=710;
  assert.equal(state()["quick-prediction-state"],"第710回 発行済み");
  assert.equal(state()["live-tab-state"],"発行済み");
  ops.outdated=true;
  assert.equal(state()["quick-prediction-state"],"確認待ち");
  ops.outdated=false;
  source.verification="unverified";
  assert.equal(state()["live-tab-state"],"最新状態は未確認");
  source.verification="verified_two_result_sources";
  source.sources.official_schedule.round=709;
  assert.equal(state()["quick-prediction-state"],"確認待ち");
  assert.equal(state()["live-tab-state"],"最新状態は未確認");
  assert.equal(buildView({source}).nextDate,"未確認");
  assert.equal(predictionTabView(null,null)["quick-prediction-state"],"未取得");
});
test("actual snapshot metrics are rendered only as historical aggregate diagnostics",()=>{
  const now=new Date(snapshot.generated_at_jst),ops=normalizeSnapshot(snapshot,now);
  const view=buildView(ops.sources,{},now),result=predictionTabView(ops,view);
  assert.equal(result["history-tab-rounds"],ops.roiCashV2.rounds.toLocaleString("ja-JP")+"回");
  assert.match(result["history-tab-period"],/ROI Cash v2/);
  assert.equal(result["history-tab-roi"],"87.47%");
});
test("previous issue cannot masquerade as next live forecast; stale and missing fail closed",()=>{
  const ops={outdated:false,issuedPrediction:{status:"published",targetRound:704}};
  const view={nextRound:705,nextDate:"2026-11-27"};
  assert.equal(predictionTabView(ops,view)["live-tab-state"],"発行待ち");
  assert.match(predictionTabView(ops,view)["live-tab-note"],/第704回.*次回予測ではありません/);
  ops.issuedPrediction.targetRound=705;
  assert.equal(predictionTabView(ops,view)["live-tab-state"],"発行済み");
  ops.outdated=true;
  assert.equal(predictionTabView(ops,view)["live-tab-state"],"最新状態は未確認");
  assert.equal(predictionTabView(null,null)["history-tab-roi"],"—");
  assert.equal(predictionTabView(null,null)["live-tab-state"],"最新状態は未確認");
});
