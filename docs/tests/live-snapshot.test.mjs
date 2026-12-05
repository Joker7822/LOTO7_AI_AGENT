import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {normalizeSnapshot,loadPublishedSnapshot,normalizeIssuedPrediction} from "../telemetry.mjs";
import {buildView} from "../model.mjs";
const snapshot=JSON.parse(readFileSync(new URL("../data/dashboard_snapshot.json",import.meta.url),"utf8"));
test("committed public snapshot passes actual browser normalization",()=>{
 const now=new Date(snapshot.generated_at_jst);
 const ops=normalizeSnapshot(snapshot,now);
 const view=buildView(ops.sources,{},now);
 assert.equal(view.latestRound,snapshot.sources.source.latest.round);
});
test("raw fallback works with actual committed snapshot",async()=>{
 const now=new Date(snapshot.generated_at_jst);
 const result=await loadPublishedSnapshot(async url=>url.includes("raw.githubusercontent.com")?{ok:true,json:async()=>snapshot}:{ok:false,status:503},now);
 assert.match(result.source,/raw.githubusercontent.com/);
 assert.equal(result.errors.length,1);
});

test("issued v4 policy is recognized from draw 706 only; unknown policies remain rejected",()=>{
 const issued=structuredClone(snapshot.latest_prediction);
 assert.equal(normalizeIssuedPrediction(issued).status,"published");
 const invalid=structuredClone(issued);
 invalid.model="baseline-5fdb8dc2ad+unapproved-policy";
 assert.throws(()=>normalizeIssuedPrediction(invalid),/配置方式/);
 const early=structuredClone(issued);
 early.target_round=705;early.source_base_round=704;
 early.model="baseline-5fdb8dc2ad+production-ai-ranked35-roi-cooccurrence-v4";
 assert.throws(()=>normalizeIssuedPrediction(early),/配置方式/);
 const overlap=structuredClone(issued);
 overlap.tickets[1].numbers=[...overlap.tickets[0].numbers];
 assert.throws(()=>normalizeIssuedPrediction(overlap),/重複/);
});
