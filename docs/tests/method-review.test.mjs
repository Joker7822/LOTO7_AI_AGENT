import test from "node:test";
import assert from "node:assert/strict";
import {validateReview} from "../telemetry.mjs";
const s={mean:1,wins:1};
const v={automatic_stop:false,automatic_promotion:false,champion:"C",candidate:"A",status:"diagnostic_only",
  excluded:0,registered_before_results:false,reference_disagreement:false,weakening:[],
  history:[{round:1,random:1,champion:1,matched_ensemble:1}],summary:{random:s,champion:s,matched_ensemble:s}};
test("reject stale or premature claims and mismatched scores",()=>{
  const check=(data,old=false)=>validateReview(data,[{round:1}],old,"C");
  assert.equal(check(v),v);
  assert.equal(check(v,true),null);
  for(const diff of [{automatic_promotion:true},{status:"human_review"},{champion:"B"},{history:[]},
      {summary:{...v.summary,random:{mean:2,wins:1}}}])assert.equal(check({...v,...diff}),null);
});

import {validateRecursive,sensitivity} from "../telemetry.mjs";
test("one omitted draw can reverse a descriptive comparison",()=>{
  assert.deepEqual(sensitivity([{a:1},{a:-2},{a:0}],"a"),[-1,0.5]);
  assert.equal(sensitivity([{a:1}],"a"),null);
});
test("reject stale history, impossible overlap and unbalanced work counts",()=>{
  const r={round:708,historical_only:true,common_total:456,identical_pairs:24,pairs:72,
    attempts:100,skipped:20,evaluated:80,gain_per_1000:null,fitness_spread:0.01};
  assert.equal(validateRecursive(r,708,false),r);
  assert.equal(validateRecursive(r,708,true),null);
  const measured={...r,effective_profiles:2,unknown_effects:0};
  assert.equal(validateRecursive(measured,708,false),measured);
  assert.equal(validateRecursive({...measured,effective_profiles:1},708,false),null);
  assert.equal(validateRecursive({...measured,unknown_effects:16},708,false),null);
  for(const diff of [{round:707},{historical_only:false},{common_total:457},{skipped:21},
    {gain_per_1000:Infinity},{fitness_spread:-1}])assert.equal(validateRecursive({...r,...diff},708,false),null);
});
