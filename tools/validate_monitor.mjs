import {statSync,readFileSync} from "node:fs";
import {parseMonitor,summarizeMonitor} from "../ui/monitor.mjs";
try{
  const file=process.argv[2];
  if(process.argv.length!==3||statSync(file).size>2_000_000)throw Error("Missing or oversized monitor file.");
  const frames=parseMonitor(readFileSync(file,"utf8"));
  const markets=summarizeMonitor(frames);
  // Every recorded round must have at least one actual quote for live acceptance.
  if(frames.some(f=>!f.rows.some(r=>r.ask!==null)))throw Error("A monitoring round has no quoted markets.");
  console.log(JSON.stringify({schema:"nanotrade-monitor-v1",region:"UK",rounds:frames.length,markets:markets.length,
    quoted:markets.reduce((n,r)=>n+r.quoted,0),first:new Date(frames[0].ticker).toISOString(),last:new Date(frames.at(-1).ticker).toISOString(),
    validation:"dashboard parser and spread analysis passed"}));
}catch(e){console.error("Monitor artifact rejected:",e.message);process.exitCode=1;}
