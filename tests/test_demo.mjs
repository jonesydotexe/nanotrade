import assert from "node:assert/strict";
import test from "node:test";
import {sample,replay,normalize,compare,strategies} from "../ui/engine.mjs";
const opts={benchmark:"buy-hold",cash:100,feeBps:10,gapSeconds:300};
test("sample is chronological and deterministic",()=>{
  const books=sample();assert.equal(books.length,48);
  assert.deepEqual(replay(books,opts),replay(sample(),opts));
});
test("cash benchmark returns cash",()=>{
  const r=replay(sample(),{...opts,benchmark:"cash"});
  assert.equal(r.final,100);assert.equal(r.fills.length,0);
});
test("buy executes only on next snapshot, respects fee budget",()=>{
  const books=sample(),r=replay(books,opts);
  assert.equal(r.fills[0].timestamp,books[1].timestamp);
  assert.ok(r.fills[0].gross+r.fills[0].fee<=100);
});
test("expired gap results in no fills",()=>{
  const r=replay(sample(),{...opts,gapSeconds:20});assert.equal(r.expired,1);
  assert.equal(r.fills.length,0);
});
test("invalid input rejected",()=>{
  assert.throws(()=>normalize([]));assert.throws(()=>replay(sample(),{...opts,cash:-1}));
});
test("history export normalization rejects duplicates and crossed books",()=>{
  const row={symbol:"BTC-GBP",region:"UK",timestamp_utc:"2026-01-01T12:00:00Z",bids:[{price:"99",quantity:"0.2"}],asks:[{price:"100",quantity:"0.2"}]};
  assert.throws(()=>normalize([row,row]));
  const second={...row,timestamp_utc:"2026-01-01T12:01:00Z"};
  assert.equal(normalize([second,row])[0].timestamp,Date.parse(row.timestamp_utc));
  assert.throws(()=>normalize([row,{...second,bids:[{price:"101",quantity:"0.2"}]}]));
});

test("all fixed strategies use the same sample and nonnegative balances",()=>{
  const books=sample(),all=compare(books,opts);
  assert.deepEqual(Object.keys(all),strategies);
  assert.deepEqual(all,compare(books,opts));
  for(const result of Object.values(all)){
    assert.equal(result.points.length,books.length);
    assert.ok(result.points.every(point=>point.cash>=0&&point.units>=0));
  }
  assert.equal(all.cash.final,100);
  assert.ok(all.rebalance.fills.length>0);
});
test("comparison rejects insufficient data",()=>{
  assert.throws(()=>compare(sample().slice(0,12),opts),/13 observations/);
});

import {readFileSync} from "node:fs";
import {parseJournal,sampleJournal} from "../ui/journal.mjs";
import {quality} from "../ui/engine.mjs";
const journalFixture=JSON.parse(readFileSync(new URL("./fixtures/synthetic-paper.json",import.meta.url),"utf8"));
test("Python-generated synthetic journal imports and legacy schema is supported",()=>{
  const report=parseJournal(journalFixture);
  assert.equal(report.status,"completed");assert.equal(report.observations,3);
  assert.equal(report.paper.fills.length,1);
  const legacy=structuredClone(journalFixture);delete legacy.schema_version;
  assert.deepEqual(parseJournal(legacy),report);
});
test("journal rejects corrupted result and invalid timestamps",()=>{
  const bad=structuredClone(journalFixture);bad.paper.final_equity="200";
  assert.throws(()=>parseJournal(bad));
  const chron=structuredClone(journalFixture);chron.paper.points[1].timestamp_ms=chron.paper.points[0].timestamp_ms;
  assert.throws(()=>parseJournal(chron));
});
test("partial journal without a result and synthetic sample work",()=>{
  const partial={...journalFixture,status:"aborted",error:"offline",attempted:1,observations:0,inserted:0,paper:null};
  assert.equal(parseJournal(partial).paper,null);
  assert.ok(sampleJournal().paper.fills.length>0);
});
test("quality reports observation gaps and spread",()=>{
  const q=quality(sample(),30);
  assert.equal(q.observations,48);assert.equal(q.medianGap,60);assert.equal(q.gapsOver,47);
  assert.ok(q.medianSpread>0);
});

import {describe,holdout} from "../ui/engine.mjs";
test("disjoint chronological holdout restarts fixed policies",()=>{
  const books=sample(),report=holdout(books,opts);
  assert.equal(report.development.observations,33);
  assert.equal(report.holdout.observations,15);
  assert.ok(report.development.last<report.holdout.first);
  assert.equal(report.holdout.strategies.cash.returnPct,0);
  const changed=books.map((book,i)=>i<33?book:{...book,bids:book.bids.map(b=>({...b,price:b.price+10})),asks:book.asks.map(a=>({...a,price:a.price+10}))});
  assert.deepEqual(report.development,holdout(changed,opts).development);
});
test("undefined sell-event mean is not fabricated and bad split rejected",()=>{
  const r=replay(sample(),{...opts,benchmark:"cash"});
  assert.equal(describe(r).meanRealizedSellPnl,null);
  assert.throws(()=>holdout(sample().slice(0,15),opts));
  assert.throws(()=>holdout(sample(),opts,90));
});

test("history rejects ambiguous numeric and timezone formats",()=>{
  const row={symbol:"BTC-GBP",region:"UK",timestamp_utc:"2026-01-01T12:00:00Z",bids:[{price:"99",quantity:"1"}],asks:[{price:"100",quantity:"1"}]};
  const second={...row,timestamp_utc:"2026-01-01T12:01:00+00:00"};
  assert.equal(normalize([row,second]).length,2);
  for(const timestamp_utc of ["2026-01-01T12:01:00","2026-02-30T12:01:00Z","2026-01-01"]){
    assert.throws(()=>normalize([row,{...second,timestamp_utc}]));
  }
  for(const value of ["0x63"," 99 ","1_000","Infinity"]){
    assert.throws(()=>normalize([row,{...second,bids:[{price:value,quantity:"1"}]}]));
  }
});

test("single-character history and journal assets remain consistent with Python",()=>{
  const row={symbol:"W-GBP",region:"UK",timestamp_utc:"2026-01-01T12:00:00Z",bids:[{price:"99",quantity:"1"}],asks:[{price:"100",quantity:"1"}]};
  assert.equal(normalize([row,{...row,timestamp_utc:"2026-01-01T12:01:00Z"}]).length,2);
  const journal=structuredClone(journalFixture);journal.symbol="W-GBP";journal.paper.symbol="W-GBP";
  assert.equal(parseJournal(journal).symbol,"W-GBP");
});
