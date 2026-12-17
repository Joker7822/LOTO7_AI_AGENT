import test from "node:test";
import assert from "node:assert/strict";
import {reliabilityRows} from "../telemetry.mjs";
const v={evaluated:2,failed:1,excluded:0,incidents:1,automatic:0,succeeded:0,recent:1,previous:0,unresolved:true,
  mttr:null,mtbf:null,history:[{run:12,at:"2026-12-17T23:00:00Z",cause:"failure",seconds:null,restored:null}]};
test("missing and stale histories remain unavailable",()=>{
  assert.equal(reliabilityRows(null,false),null);
  assert.equal(reliabilityRows({always_on:v},true),null);
});
test("invalid counts and run links are isolated",()=>{
  const rows=reliabilityRows({always_on:v,pair_context:{...v,failed:10},data_quality:{...v,history:[{...v.history[0],run:"unsafe"}]}},false);
  assert.equal(rows.always_on,v);
  assert.equal(rows.pair_context,null);
  assert.equal(rows.data_quality,null);
});
