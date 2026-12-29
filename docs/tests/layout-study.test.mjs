import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {runInNewContext} from "node:vm";

const app=readFileSync(new URL("../app.js",import.meta.url),"utf8");
const validate=runInNewContext("("+app.slice(app.indexOf("function layoutData("),app.indexOf("function renderLayout("))+")");
const base={wins:3,fifth:1,gained:0,lost:0};
const alt={wins:2,fifth:0,gained:0,lost:1};
const layout={wins:5,fifth:1,spread:6,compared:7,minimum:26,models:[base,alt,alt,base],focus:"比較中"};
const live={status:"verified",rounds:16,winning_tickets:6,layout};

test("layout rates and research subsets stay separate",()=>{
  assert.equal(validate(live),layout);
  assert.equal(validate({...live,status:"unavailable"}),null);
  assert.equal(validate({...live,layout:null}),null);
});
test("reject inconsistent counts, gains and selection thresholds",()=>{
  for(const invalid of [{wins:7},{spread:12},{compared:17},{minimum:1},{models:[base]},
      {models:[base,alt,alt,{...alt,lost:0}]}]){
    assert.equal(validate({...live,layout:{...layout,...invalid}}),null);
  }
});
