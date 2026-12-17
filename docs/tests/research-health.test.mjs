import test from "node:test";
import assert from "node:assert/strict";
import {normalizeResearchHealth, WORKER_NAMES} from "../research-health.mjs";
const t=new Date("2026-12-18T01:00:00Z");
const h={version:"dashboard-research-health-v1",checked_at:t.toISOString(),status:"available",
  latest_source_round:707,source_trusted:true,forecast_skill_established:false,production_change_authorized:false,new_trials_authorized:false,
  workers:Object.fromEntries(Object.keys(WORKER_NAMES).map((k,i)=>[k,{
    operation:{status:"SUCCESS",run_id:123,created_at:"2026-12-18T00:00:00Z",tolerance_hours:[8,4,192,36,12][i]},
    safety:Object.fromEntries((k==="accuracy_extension"?["legacy","independent"]:["main"]).map(x=>[x,"BLOCKED_MISSING_PREFROZEN_701"])),
    artifact:Object.fromEntries((k==="always_on"?["heartbeat","readiness","priority_queue"]:["main"]).map(x=>[x,{status:"STALE_SAFETY_HELD",round:701,pending_target:null,last_activity_at:null}])),
    science:{status:"ORIGINAL_PROTOCOL_BLOCKED",verified_draws:null,current_e_value:null,threshold:null}
  }]))};
test("successful workflow remains separate from held evidence",()=>{
  const v=normalizeResearchHealth(h,t,false,707);
  assert.equal(v.status,"available");
  assert.equal(v.workers.length,5);
  assert.equal(v.workers[0].operation.status,"SUCCESS");
  assert.equal(v.workers[0].safety.main,"BLOCKED_MISSING_PREFROZEN_701");
  assert.equal(v.workers[0].artifact.main.status,"STALE_SAFETY_HELD");
  assert.equal(v.workers[0].runUrl,"https://github.com/Joker7822/LOTO7_AI_AGENT/actions/runs/123");
});
test("old, mismatched, unsafe and missing snapshots never show current green",()=>{
  assert.equal(normalizeResearchHealth(null,t,false,707).status,"unavailable");
  assert.equal(normalizeResearchHealth(h,t,true,707).status,"stale");
  assert.equal(normalizeResearchHealth(h,t,false,708).status,"invalid");
  assert.equal(normalizeResearchHealth({...h,new_trials_authorized:true},t,false,707).status,"invalid");
  assert.equal(normalizeResearchHealth({...h,checked_at:"2026-12-18T00:00:00Z"},t,false,707).status,"invalid");
  const bad=structuredClone(h);
  bad.workers.advanced_lab.operation.run_id="javascript:alert(1)";
  assert.equal(normalizeResearchHealth(bad,t,false,707).status,"invalid");
  const untrusted=structuredClone(h);
  untrusted.source_trusted=false;
  untrusted.workers.advanced_lab.artifact.main.status="CURRENT";
  assert.equal(normalizeResearchHealth(untrusted,t,false,707).status,"invalid");
});
