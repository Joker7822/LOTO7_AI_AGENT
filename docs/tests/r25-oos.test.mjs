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
