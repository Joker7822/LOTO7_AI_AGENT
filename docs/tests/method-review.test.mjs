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
