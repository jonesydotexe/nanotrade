import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {parseMonitor,summarizeMonitor,syntheticMonitor,bps} from "../ui/monitor.mjs";
const fixture=JSON.parse(readFileSync(new URL("./fixtures/synthetic-monitor.json",import.meta.url),"utf8"));
const parse=v=>parseMonitor(JSON.stringify(v));
test("cross-language spread summary, missing quote and observed gap",()=>{
  const [btc,eth]=summarizeMonitor(parse(fixture));
  assert.equal(bps(btc.median),"202.03");
  assert.equal(bps(btc.p90),"304.57");
  assert.equal(bps(btc.min),"100.51");
  assert.equal(eth.quoted,2);
  assert.equal(eth.series[1].spread,null);
  assert.equal(eth.maxGap,20000);
});
test("sample and missing latest quote are explicit",()=>{
  const initial=summarizeMonitor(parse(syntheticMonitor()));
  assert.equal(initial.length,2);
  assert.equal(initial[1].quoted,3);
  const a=structuredClone(fixture);a[2].at(-1)[4].pop();
  const eth=summarizeMonitor(parse(a))[1];
  assert.equal(eth.latest,null);assert.equal(eth.quoted,1);assert.equal(eth.maxGap,null);
});
test("reject invalid structure, duplicate timestamps and out-of-order frames",()=>{
  for(const mutate of [
    a=>a[2].reverse(),a=>a[2].push(a[2].at(-1)),a=>a[2][0][1]="EEA",
    a=>a[2][0][4].push(a[2][0][4][0]),a=>a[2][0][4][0][6]="100",
    a=>a[2][0][4][0][9]=[1767268800000,"1","1"],
    a=>a[2][0][4][0][7]={},a=>a[2][0][4][0][0]="$BTC-GBP",
    a=>a[2]=[a[2][0]],a=>a[2][0][2]=Date.now()+60000
  ]){
    const a=structuredClone(fixture);mutate(a);
    assert.throws(()=>parse(a));
  }
  assert.throws(()=>parseMonitor("[".repeat(20)+"]".repeat(20)));
});
