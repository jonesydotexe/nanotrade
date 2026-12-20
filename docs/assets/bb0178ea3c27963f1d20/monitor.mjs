/* Ticker-only observation windows; no network, recommendation, or execution. */
import {normalizeScan} from "./scanner.mjs";
const SCHEMA="nanotrade-monitor-v1";
const MAX_BYTES=2_000_000;
export function parseMonitor(raw,now=Date.now()){
  if(typeof raw!=="string"||raw.length>MAX_BYTES)throw Error("Monitor file exceeds size limit.");
  let depth=0,quoted=false,escaped=false;
  for(const c of raw){
    if(quoted){if(escaped)escaped=false;else if(c==="\\")escaped=true;else if(c==='"')quoted=false;continue;}
    if(c==='"')quoted=true;
    else if(c==="{"||c==="}")throw Error("Objects are not allowed in monitor files.");
    else if(c==="["){if(++depth>8)throw Error("Monitor nested too deeply.");}
    else if(c==="]"){if(--depth<0)throw Error("Invalid monitor array.");}
  }
  const v=JSON.parse(raw);
  if(!Array.isArray(v)||v.length!==3||v[0]!==SCHEMA||v[1]!=="UK"||!Array.isArray(v[2])||v[2].length<2||v[2].length>12)throw Error("Expected 2–12 UK monitor scans.");
  const frames=v[2].map(s=>normalizeScan(s,now));
  const seen=new Set();
  for(let i=0;i<frames.length;i++){
    const f=frames[i];
    if(i&&(f.captured<=frames[i-1].captured||f.ticker<=frames[i-1].ticker))throw Error("Duplicate or out-of-order monitor timestamps.");
    for(const r of f.rows){
      if(r.depth!==null)throw Error("Unexpected depth in ticker-only monitor.");
      seen.add(r.symbol);
      if(seen.size>500)throw Error("Too many distinct monitor markets.");
    }
  }
  return frames;
}
const ceil=(a,b)=>(a+b-1n)/b;
export const bps=v=>v===null?"—":(v/100n).toString()+"."+(v%100n).toString().padStart(2,"0");
export function summarizeMonitor(frames){
  const lookups=frames.map(f=>new Map(f.rows.map(r=>[r.symbol,r])));
  const symbols=[...new Set(frames.flatMap(f=>f.rows.map(r=>r.symbol)))].sort();
  return symbols.map(symbol=>{
    const series=frames.map((f,i)=>{
      const q=lookups[i].get(symbol);
      const spread=q&&q.ask!==null?ceil((q.ask-q.bid)*2_000_000n,q.ask+q.bid):null;
      return {stamp:f.ticker,spread};
    });
    const values=series.filter(x=>x.spread!==null);
    const sorted=values.map(x=>x.spread).sort((a,b)=>a<b?-1:a>b?1:0);
    const n=sorted.length;
    const median=n?ceil(sorted[Math.floor((n-1)/2)]+sorted[Math.floor(n/2)],2n):null;
    const gaps=values.slice(1).map((x,i)=>x.stamp-values[i].stamp);
    return {symbol,series,quoted:n,rounds:frames.length,latest:series.at(-1).spread,
      median,p90:n?sorted[Math.ceil(n*.9)-1]:null,min:n?sorted[0]:null,max:n?sorted.at(-1):null,
      maxGap:gaps.length?Math.max(...gaps):null};
  });
}
export function syntheticMonitor(){
  const t=1767268800000;
  const base=["BTC-GBP","0.0000001","0.01","0.00001","100","0.1"];
  const eth=["ETH-GBP","0.0001","0.01","0.001","1000","0.1"];
  const values=[["49990","50000"],["49970","50000"],["49980","50000"],["49990","50010"]];
  const rounds=values.map(([bid,ask],i)=>{
    const ts=t+i*10000;
    return ["nanotrade-scan-v1","UK",ts,ts,[
      [...base,bid,ask,"10000",null],
      [...eth,...(i===1?[null,null,null]:["2497","2500","4200"]),null]
    ]];
  });
  return [SCHEMA,"UK",rounds];
}
export function initMonitor(){
  const el=id=>document.getElementById(id);
  let frames=parseMonitor(JSON.stringify(syntheticMonitor())),source="Synthetic example",generation=0;
  let summary=[];
  const msg=(str,error=false)=>{el("monitor-message").textContent=str;el("monitor-message").classList.toggle("error",error);};
  const add=(body,values)=>{
    const tr=document.createElement("tr");
    for(const value of values){const cell=document.createElement("td");cell.textContent=String(value);tr.append(cell);}
    body.append(tr);return tr;
  };
  const renderSeries=()=>{
    const row=summary.find(x=>x.symbol===el("monitor-market").value);
    const body=el("monitor-series");body.replaceChildren();
    if(!row)return;
    el("monitor-series-title").textContent=row.symbol+" · observed spreads";
    for(const point of row.series){
      const tr=add(body,[new Date(point.stamp).toISOString(),bps(point.spread)]);
      const td=document.createElement("td");
      if(point.spread!==null&&row.max!==null&&row.max>0n){
        const meter=document.createElement("meter");
        meter.min=0;meter.max=Number(row.max);meter.value=Number(point.spread);
        meter.setAttribute("aria-label",bps(point.spread)+" basis points, scaled to market maximum");
        td.append(meter);
      }else td.textContent="No quote";
      tr.append(td);
    }
  };
  const render=()=>{
    summary=summarizeMonitor(frames);
    el("monitor-source").textContent=source;
    el("monitor-rounds").textContent=String(frames.length);
    el("monitor-markets").textContent=String(summary.length);
    el("monitor-quotes").textContent=String(summary.reduce((n,r)=>n+r.quoted,0))+" / "+String(summary.length*frames.length);
    el("monitor-window").textContent=((frames.at(-1).ticker-frames[0].ticker)/1000).toFixed(1)+" s";
    el("monitor-dates").textContent=new Date(frames[0].ticker).toISOString()+" – "+new Date(frames.at(-1).ticker).toISOString();
    const prev=el("monitor-market").value;el("monitor-market").replaceChildren();
    const body=el("monitor-rows");body.replaceChildren();
    for(const r of summary){
      const opt=document.createElement("option");opt.value=r.symbol;opt.textContent=r.symbol;el("monitor-market").append(opt);
      add(body,[r.symbol,r.quoted+" / "+r.rounds,bps(r.latest),bps(r.median),bps(r.p90),bps(r.min),bps(r.max),r.maxGap===null?"—":(r.maxGap/1000).toFixed(1)]);
    }
    if(summary.some(r=>r.symbol===prev))el("monitor-market").value=prev;
    renderSeries();
    msg(source==="Synthetic example"?"Fabricated example, not market data.":"Imported recording; provenance is not independently verified. No data uploaded.");
  };
  el("monitor-market").addEventListener("change",renderSeries);
  el("monitor-sample").addEventListener("click",()=>{generation++;el("monitor-upload").value="";frames=parseMonitor(JSON.stringify(syntheticMonitor()));source="Synthetic example";render();});
  el("monitor-upload").addEventListener("change",async e=>{
    const file=e.target.files?.[0];if(!file)return;const token=++generation;
    try{
      if(file.size>MAX_BYTES)throw Error("Monitor file exceeds 2 MB.");
      const parsed=parseMonitor(await file.text());
      if(token!==generation)return;frames=parsed;source="Imported recorded monitor";render();
    }catch(err){if(token===generation)msg("Import rejected; previous dataset retained. "+err.message,true);}
    finally{if(token===generation)e.target.value="";}
  });
  render();
}
