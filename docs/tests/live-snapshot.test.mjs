import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {normalizeSnapshot,loadPublishedSnapshot} from "../telemetry.mjs";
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
