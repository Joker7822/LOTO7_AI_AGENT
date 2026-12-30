import test from "node:test";
import assert from "node:assert/strict";
import {normalizeR25Oos} from "../telemetry.mjs";

const valid={version:"dashboard-r25-oos-v1",first_target:708,last_target:733,horizon:26,
  authorizes_promotion:false,actual_purchase_verified:false,future_skill_confirmed:false,
  registration_integrity:true,status:"active",frozen:1,graded:1,complete_grades:1,
  missed_freeze_targets:[],ungraded_targets:[],incomplete_payout_targets:[],
  arms:{R100:{payout_yen:0,reference_cost_yen:1500,roi:0},
        R25:{payout_yen:1500,reference_cost_yen:1500,roi:1,tickets:"PRIVATE"}}};
test("old snapshots remain compatible and research vectors are not projected",()=>{
  assert.equal(normalizeR25Oos(undefined).status,"not_registered");
  const x=normalizeR25Oos(valid);
  assert.equal(x.status,"active");
  assert.equal(x.arms.R25.roi,1);
  assert.equal(JSON.stringify(x).includes("PRIVATE"),false);
});
test("invalid accounting and inconsistent progress fail closed",()=>{
  const bad=structuredClone(valid);
  bad.arms.R25.roi=2;
  assert.equal(normalizeR25Oos(bad).status,"invalid_or_unverified");
  assert.equal(normalizeR25Oos({...valid,graded:2}).status,"invalid_or_unverified");
  assert.equal(normalizeR25Oos({...valid,authorizes_promotion:true}).status,"invalid_or_unverified");
});

test("missing prospective draws stay distinct from a broken registration",async()=>{
  const {readFileSync}=await import("node:fs");
  const {runInNewContext}=await import("node:vm");
  const app=readFileSync(new URL("../app.js",import.meta.url),"utf8");
  const fields={};
  const render=runInNewContext("("+app.slice(app.indexOf("function renderR25Oos("),
    app.indexOf("function renderProspective("))+")",{
    set:(id,s)=>{fields[id]=s},formatInt:String
  });
  render({r25Oos:normalizeR25Oos({...valid,status:"attention",missed_freeze_targets:[708,709]})});
  assert.equal(fields["r25-integrity"],"一致");
  assert.match(fields["r25-issues"],/第708回、第709回.*26回分は揃いません/);
  render({r25Oos:normalizeR25Oos(valid)});
  assert.doesNotMatch(fields["r25-issues"],/揃いません/);
  render({r25Oos:normalizeR25Oos({...valid,registration_integrity:false})});
  assert.equal(fields["r25-issues"],"研究証拠を確認できません。");
});
