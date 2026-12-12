import test from "node:test";
import assert from "node:assert/strict";
import {normalizeRecoveredPrediction} from "../telemetry.mjs";

const source={status:"ok",verification:"verified_two_result_sources",latest:{round:707,date:"2026-12-11",main:[1,2,3,4,8,15,22],bonus:[36,37]}};
function sample(){
  return {version:"recovered-unissued-result-public-v1",status:"verified_recovered_unissued",round:707,draw_date:"2026-12-11",
    generated_at_jst:"2026-12-11T17:15:18+09:00",registered_at_jst:"2026-12-11T18:12:07+09:00",
    main:[...source.latest.main],bonus:[...source.latest.bonus],officially_issued:false,purchase_verified:false,
    excluded_from_formal_issued_roi:true,excluded_from_prospective_oos:true,reference_cost_yen:1500,reference_payout_yen:1500,
    tickets:Array.from({length:5},(_,i)=>({ticket:i+1,numbers:Array.from({length:7},(_,j)=>i*7+j+1),main_hits:[4,1,1,1,0][i],bonus_hits:0,grade:i===0?"5等":"はずれ",reference_payout_yen:i===0?1500:0}))};
}
test("recovered result is not a formal issuance",()=>{
  const r=normalizeRecoveredPrediction(sample(),source);
  assert.equal(r.status,"verified_recovered_unissued");
  assert.equal(r.officially_issued,false);
  assert.equal(r.reference_payout_yen,1500);
});
test("tampered or future result hides every ticket",()=>{
  for(const patch of [{officially_issued:true},{round:708},{reference_payout_yen:1501},{excluded_from_formal_issued_roi:false}]){
    assert.deepEqual(normalizeRecoveredPrediction({...sample(),...patch},source).tickets,[]);
  }
  const r=sample();r.tickets[0].main_hits=3;
  assert.deepEqual(normalizeRecoveredPrediction(r,source).tickets,[]);
  assert.deepEqual(normalizeRecoveredPrediction(sample(),{...source,verification:"unverified"}).tickets,[]);
});
test("old snapshots safely omit recovery",()=>assert.deepEqual(normalizeRecoveredPrediction(null,source).tickets,[]));
