import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {parseScan,normalizeScan,sampleScan,estimate,formatFixed} from "../ui/scanner.mjs";
const t=1767268800000;
const row=["BTC-GBP","0.0000001","0.01","0.00001","100","0.1","49990","50000","120000",[t,"800","900"]];
const payload=(rows=[row])=>["nanotrade-scan-v1","UK",t,t,rows];
test("shared export shape and synthetic affordability",()=>{
  const fixture=parseScan(readFileSync(new URL("./fixtures/public-scan-shape.json",import.meta.url),"utf8"));
  assert.equal(fixture.rows.length,2);
  const rows=sampleScan().rows;
  assert.equal(rows.filter(r=>estimate(r,"0.70","7","10").status==="Within budget").length,1);
  assert.equal(rows.filter(r=>estimate(r,"7","7","10").status==="Within budget").length,4);
});
test("exact fee, quantity and boundary arithmetic",()=>{
  const r=normalizeScan(payload()).rows[0];
  let x=estimate(r,"0.51","7","10");
  assert.equal(formatFixed(x.cost),"0.51");
  assert.equal(formatFixed(x.units),"0.00001");
  assert.equal(x.status,"Within budget");
  assert.equal(estimate(r,"0.50","7","10").status,"Above budget");
  assert.equal(estimate(r,"0.50","7","0").status,"Within budget");
  let q=normalizeScan(payload([["XYZ-GBP","0.03","0.01","0.05","10","0.2","0.99","1.00",null,null]])).rows[0];
  x=estimate(q,"0.22","7","10");
  assert.equal(formatFixed(x.units),"0.21");
  assert.equal(formatFixed(x.cost),"0.22");
  assert.equal(x.status,"Within budget");
  assert.throws(()=>estimate(r,"8","7","0"));
  assert.throws(()=>estimate(r,"0.50","7","10001"));
});
test("no quote and infeasible maximum do not yield eligibility",()=>{
  const no=normalizeScan(payload([[...row.slice(0,6),null,null,null,null]])).rows[0];
  assert.equal(estimate(no,"7","7","10").status,"No quote");
  const impossible=[...row];impossible[4]="0.00001";impossible[5]="1";
  assert.equal(estimate(normalizeScan(payload([impossible])).rows[0],"7","7","10").status,"Constraints incompatible");
});
test("reject malformed, duplicate, wrong region and oversized data",()=>{
  for(const invalid of [
    '{"data":1,"data":2}', '[]', '['.repeat(10)+']'.repeat(10), 'x'.repeat(2_000_001),
    JSON.stringify(payload([row,row])), JSON.stringify(["nanotrade-scan-v1","EEA",t,t,[row]]),
    JSON.stringify(payload([[...row.slice(0,6),"50000","50000",null,null]])),
    JSON.stringify(payload([[...row.slice(0,6),"1e-9","50000",null,null]])),
    JSON.stringify(payload([[...row.slice(0,9),[t+100000,"1","1"]]])),
    JSON.stringify(["nanotrade-scan-v1","UK",Date.now()+60000,t,[row]])
  ])assert.throws(()=>parseScan(invalid));
});

test("single-character asset codes use the same bounded import and estimate",()=>{
  const w=normalizeScan(payload([["W-GBP",...row.slice(1)]])).rows[0];
  assert.equal(w.symbol,"W-GBP");
  assert.equal(estimate(w,"0.51","7","10").status,"Within budget");
  for(const symbol of ["-GBP","$BTC-GBP","W/GBP","W-GBP/extra","ß-GBP","ABCDEFGHIJKLM-GBP"]){
    assert.throws(()=>normalizeScan(payload([[symbol,...row.slice(1)]])));
  }
});
