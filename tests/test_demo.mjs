import assert from "node:assert/strict";
import test from "node:test";
import {sample,replay,normalize} from "../docs/engine.mjs";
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
