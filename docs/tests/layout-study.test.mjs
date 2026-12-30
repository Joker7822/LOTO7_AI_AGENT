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

test("use a separate Plan A cohort and validate paired any-prize counts",()=>{
  const models=layout.models.map(m=>({...m,gained6:0,lost6:base.wins-m.wins}));
  const current={...layout,models,plan_a_compared:1};
  assert.equal(validate({...live,layout:current}),current);
  for(const invalid of [{plan_a_compared:8},{plan_a_compared:-1},{plan_a_compared:1.1},
      {models:layout.models},{models:[models[0],{...models[1],lost6:0},...models.slice(2)]},
      {models:[{...models[0],gained6:1,lost6:1},...models.slice(1)]}]){
    assert.equal(validate({...live,layout:{...current,...invalid}}),null);
  }
});

test("render progress for Plan A only and keep older snapshots readable",()=>{
  const nodes=[];
  function node(tag,_className,text){
    const item={tag,text,append(){},setAttribute(){},createTHead(){return this},
      createTBody(){return this},insertRow(){return this}};
    nodes.push(item);
    return item;
  }
  const render=runInNewContext("("+app.slice(app.indexOf("function renderLayout("),
    app.indexOf("async function refresh("))+")",{node,clear:()=>node("section"),layoutData:validate});
  render({prizeTotals:{live}});
  assert.equal(nodes.some(n=>n.tag==="progress"),false);
  const models=layout.models.map(m=>({...m,gained6:0,lost6:base.wins-m.wins}));
  const recent={...layout,models,plan_a_compared:1};
  render({prizeTotals:{live:{...live,layout:recent}}});
  const progress=nodes.find(n=>n.tag==="progress");
  assert.equal(progress.max,26);
  assert.equal(progress.value,1);
  assert.ok(nodes.some(n=>n.text==="0 / 1"));
});

test("historical pair comparison stays separate from current official results",()=>{
  const page=readFileSync(new URL("../index.html",import.meta.url),"utf8");
  const start=page.indexOf('id="fixed-pair-study"');
  assert.ok(start>page.indexOf('id="layout-results"'));
  const card=page.slice(start,page.indexOf("</details>",start));
  assert.match(card,/第125〜708回/);
  assert.match(card,/抽せん後の集計/);
  assert.match(card,/research\/fixed_pair_study\.md/);
});

test("multi-swap history shows both gained and lost draws outside live results",()=>{
  const page=readFileSync(new URL("../index.html",import.meta.url),"utf8");
  const start=page.indexOf('id="multi-swap-study"');
  assert.ok(start>page.indexOf('</article>',page.indexOf('id="layout-results"')));
  const card=page.slice(start,page.indexOf("</details>",start));
  assert.match(card,/第125〜708回の過去再現/);
  assert.match(card,/170回[\s\S]*121回/);
  assert.match(card,/115 \/ 48 \/ 4回[\s\S]*122 \/ 50 \/ 5回[\s\S]*126 \/ 47 \/ 4回/);
  assert.match(card,/35回[\s\S]*24回[\s\S]*将来の改善は未確認/);
  assert.match(card,/research\/multi_swap_study\.md/);
});

test("historical reference payouts match the study and stay outside live results",()=>{
  const page=readFileSync(new URL("../index.html",import.meta.url),"utf8");
  const start=page.indexOf('id="layout-hit-cash"');
  assert.ok(start>page.indexOf('</article>',page.indexOf('id="layout-results"')));
  const card=page.slice(start,page.indexOf("</details>",start));
  assert.match(card,/第125〜708回[\s\S]*876,000円[\s\S]*仮想集計/);
  assert.match(card,/黒字は24回[\s\S]*688,600円[\s\S]*将来の改善は未確認/);
  assert.match(card,/research\/layout_hit_cash\.md/);
  const report=readFileSync(new URL("../../research/layout_hit_cash.md",import.meta.url),"utf8");
  const rows=[...card.matchAll(/<tr><th scope="row">([^<]+)<\/th><td>(\d+)回<\/td><td>(\d+)回<\/td><td>([\d,]+)円<\/td><td>([\d.]+)%<\/td><\/tr>/g)];
  assert.equal(rows.length,4);
  for(const [,name,hits,positive,paid,roi] of rows){
    const line=report.split("\n").find(line=>line.startsWith("| "+name+" |"));
    const cells=line.split("|").map(value=>value.trim());
    assert.deepEqual([cells[2],cells[5],cells[6],cells[7]],[hits,positive,paid+"円",roi+"%"]);
    assert.equal((Number(paid.replaceAll(",",""))/876000*100).toFixed(2),roi);
  }
});

test("both five-ticket overlap modes match the theory and historical results independently",()=>{
  const page=readFileSync(new URL("../index.html",import.meta.url),"utf8");
  const start=page.indexOf('id="overlap-study"');
  assert.ok(start>page.indexOf('</article>',page.indexOf('id="layout-results"')));
  const card=page.slice(start,page.indexOf("</details>",start));
  assert.match(card,/id="overlap-pairs" type="radio"[^>]+checked/);
  assert.match(card,/id="overlap-shared" type="radio"/);
  assert.match(card,/第125〜708回の仮想集計/);
  assert.match(card,/research\/overlap_study\.md/);
  const report=readFileSync(new URL("../../research/overlap_study.md",import.meta.url),"utf8");
  const groups=[...card.matchAll(/<tbody(?: class="([^"]+)")?>([\s\S]*?)<\/tbody>/g)];
  assert.deepEqual(groups.map(g=>g[1]),[undefined,"overlap-pairs","overlap-shared"]);
  const pct=raw=>Number.parseFloat(raw).toFixed(2)+"%";
  groups.forEach(([,cls,body],index)=>{
    const name=["案A","2口ずつ共有","少数に集中"][index];
    const rows=[...body.matchAll(/<tr><th scope="row">(\d+)<\/th><td>([^<]+)<\/td><td>([^<]+)<\/td><td>(\d+)回<\/td><td>([^<]+)<\/td><\/tr>/g)];
    assert.deepEqual(rows.map(r=>Number(r[1])),cls ? [32,30,25,20] : [35]);
    for(const [,size,any,multi,hits,roi] of rows){
      const [fair,history]=report.split("\n").filter(l=>l.startsWith(`| ${name} | ${size} | `))
        .map(l=>l.split("|").map(v=>v.trim()));
      assert.deepEqual([any,multi,hits,roi],[pct(fair[3]),pct(fair[4]),history[3],history[9]]);
    }
  });
});
