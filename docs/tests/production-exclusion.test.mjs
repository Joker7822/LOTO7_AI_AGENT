import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {runInNewContext} from "node:vm";
import {normalizeExclusion,normalizeSnapshot} from "../telemetry.mjs";

const source=round=>({status:"ok",verification:"verified_two_result_sources",latest:{round}});
const first={version:"production-exclusion-v1",first:709,through:709,initial_missed:0,
  counts:[1,0,0],wins:0,retained_wins:0,last:{round:709,missed:0,won:false},
  waiting:[],held:[],automatic_promotion:false};
const later={...first,through:712,counts:[2,1,0],wins:2,retained_wins:1,
  last:{round:712,missed:1,won:true},held:[711],waiting:[713]};

test("known 709 outcome, later confirmed rounds and pending issues stay separate",()=>{
  const a=normalizeExclusion(first,source(709));
  assert.equal(a.n,1);
  assert.equal(a.future,0);
  assert.equal(a.wins,0);
  const b=normalizeExclusion(later,source(712));
  assert.deepEqual([b.n,b.kept,b.future,b.futureKept,b.retainedWins],[3,2,2,1,1]);
  const pending={...first,through:708,counts:[0,0,0],initial_missed:null,last:null,waiting:[709]};
  assert.equal(normalizeExclusion(pending,source(708)).n,0);
});

test("inconsistent counts, incomplete partitions and untrusted sources fail closed",()=>{
  for(const bad of [{first:708},{through:711},{automatic_promotion:true},{counts:[3,-1,1]},
    {counts:[1,1,1],initial_missed:1},{waiting:[711]},{held:[708]},{held:[711,711]},
    {held:[]},{waiting:[714]},{last:null},{last:{...later.last,round:711}},{wins:4},
    {retained_wins:0},{initial_missed:null},{last:{...later.last,won:false}}]){
    assert.equal(normalizeExclusion({...later,...bad},source(712)),null,JSON.stringify(bad));
  }
  assert.equal(normalizeExclusion(first,{...source(709),verification:"historical"}),null);
  const snapshot=JSON.parse(readFileSync(new URL("../data/dashboard_snapshot.json",import.meta.url),"utf8"));
  delete snapshot.production_exclusion;
  assert.equal(normalizeSnapshot(snapshot,new Date(snapshot.generated_at_jst)).exclusion,null);
});

test("render verified counts and clear them on refresh failure",()=>{
  const app=readFileSync(new URL("../app.js",import.meta.url),"utf8");
  const html=readFileSync(new URL("../index.html",import.meta.url),"utf8");
  assert.ok(html.includes('id="production-exclusion"') && app.includes('renderExclusion(null)'));
  const node=(tag,cls,text="")=>({text,append(...items){this.text+=items.map(x=>x.text).join(" ")}});
  let root;
  const render=runInNewContext("("+app.slice(app.indexOf("function renderExclusion("),
    app.indexOf("export function layoutData("))+")",{node,clear:()=>root=node()});
  render({exclusion:normalizeExclusion(first,source(709))});
  assert.match(root.text,/1 \/ 1回.*65\.32%.*0 \/ 2個.*18\.92%.*0 \/ 1回/);
  assert.match(root.text,/第709回.*全5口落選/);
  render({exclusion:normalizeExclusion(later,source(712)),outdated:true});
  assert.match(root.text,/更新遅延中.*第713回.*第711回/);
  assert.match(root.text,/第710回以降.*2回中1回/);
  render(null);
  assert.match(root.text,/確認できません/);
  assert.doesNotMatch(root.text,/65\.32%|第709回/);
});
