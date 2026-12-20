import {normalize,sample,replay,compare,comparisonMinimum,quality,holdout} from "./engine.mjs";
import {parseJournal,sampleJournal} from "./journal.mjs";
import {initScannerAndTutorial} from "./workbench.mjs";
import {initMonitor} from "./monitor.mjs";
const byId=id=>document.getElementById(id);
const state={books:sample(),source:"Synthetic sample",result:null};
const fmt=(n,d=2)=>n.toLocaleString("en-GB",{minimumFractionDigits:d,maximumFractionDigits:d});
const date=n=>new Date(n).toISOString().slice(0,16).replace("T"," ")+" UTC";
function drawChart(canvas,ps,base){
  if (!ps || ps.length<2) return;
  const bounds=canvas.getBoundingClientRect(), ratio=window.devicePixelRatio||1;
  if(!bounds.width || !bounds.height) return;
  canvas.width=Math.round(bounds.width*ratio);canvas.height=Math.round(bounds.height*ratio);
  const c=canvas.getContext("2d");c.scale(ratio,ratio);
  const palette=getComputedStyle(document.documentElement);
  const color=name=>palette.getPropertyValue(name).trim();
  const w=bounds.width,h=bounds.height, pad={left:60,right:12,top:14,bottom:12};
  const vals=[...ps.map(p=>p.equity),base];
  const lo=Math.min(...vals),hi=Math.max(...vals),range=Math.max(hi-lo,Math.abs(base)*.01,.01);
  const min=lo-range*.12,max=hi+range*.12;
  const x=i=>pad.left+i/(ps.length-1)*(w-pad.left-pad.right);
  const y=v=>pad.top+(max-v)/(max-min)*(h-pad.top-pad.bottom);
  c.font="10px system-ui";c.textAlign="right";c.textBaseline="middle";
  for(let i=0;i<5;i++){const v=min+(max-min)*i/4;const yy=y(v);c.strokeStyle=color("--grid");c.lineWidth=1;c.beginPath();c.moveTo(pad.left,yy);c.lineTo(w-pad.right,yy);c.stroke();c.fillStyle=color("--muted");c.fillText(fmt(v,2),pad.left-8,yy);}
  c.strokeStyle=color("--cash");c.setLineDash([4,4]);c.beginPath();c.moveTo(pad.left,y(base));c.lineTo(w-pad.right,y(base));c.stroke();c.setLineDash([]);
  c.beginPath();ps.forEach((p,i)=>i?c.lineTo(x(i),y(p.equity)):c.moveTo(x(i),y(p.equity)));c.lineTo(x(ps.length-1),h-pad.bottom);c.lineTo(x(0),h-pad.bottom);c.closePath();
  const gradient=c.createLinearGradient(0,pad.top,0,h);gradient.addColorStop(0,color("--fill"));gradient.addColorStop(1,color("--fill-end"));c.fillStyle=gradient;c.fill();
  c.beginPath();ps.forEach((p,i)=>i?c.lineTo(x(i),y(p.equity)):c.moveTo(x(i),y(p.equity)));c.strokeStyle=color("--accent");c.lineWidth=2.2;c.stroke();
}
function chart(){ if(state.result)drawChart(byId("plot"),state.result.points,state.result.initial); }
function render(){
  try{
    const b=state.books, options={benchmark:byId("benchmark").value,cash:Number(byId("cash").value),feeBps:Number(byId("fee").value),gapSeconds:Number(byId("gap").value)};
    const r=replay(b,options);
    state.result=r;
    const symbol=b[0].symbol.replace("-","/"), quote=b[0].symbol.split("-")[1];
    byId("source-label").textContent=state.source+" · "+symbol;
    document.querySelector("#equity").textContent=fmt(r.final)+" "+quote;
    byId("returns").textContent=(r.returnPct>0?"+":"")+fmt(r.returnPct)+"%";
    byId("returns").className=r.returnPct>0?"positive":r.returnPct<0?"negative":"";
    byId("drawdown").textContent=fmt(r.drawdown)+"%";
    byId("fees").textContent=fmt(r.fees,4)+" "+quote;
    byId("fillcount").textContent=r.fills.length+" virtual fill"+(r.fills.length===1?"":"s");
    byId("observations").textContent=b.length+" observations";
    const q=quality(b,options.gapSeconds);
    byId("quality-span").textContent=fmt(q.spanSeconds/60,1)+" min";
    byId("quality-gap").textContent=q.medianGap===null?"—":fmt(q.medianGap,1)+" s";
    byId("quality-missing").textContent=String(q.gapsOver)+" > "+options.gapSeconds+" s";
    byId("quality-spread").textContent=fmt(q.medianSpread)+" bps";
    byId("window").textContent=date(b[0].timestamp)+" – "+date(b.at(-1).timestamp);
    byId("expiry").textContent=r.expired+" expired · "+r.unfilled+" unfilled";
    const tbody=byId("fills");tbody.replaceChildren();
    for(const fill of r.fills){const tr=document.createElement("tr");for(const value of [date(fill.timestamp),fill.side,fmt(fill.quantity,8),fmt(fill.gross,4),fmt(fill.fee,4)]){const td=document.createElement("td");td.textContent=value;tr.append(td);}tbody.append(tr);}
    if(!r.fills.length){const tr=document.createElement("tr"),td=document.createElement("td");td.colSpan=5;td.textContent="No virtual executions in this replay.";tr.append(td);tbody.append(tr);}
    const comparisonRows=byId("comparison-rows");comparisonRows.replaceChildren();
    const names={"cash":"Cash only","buy-hold":"Buy and hold","rebalance":"50/50 rebalance","trend":"Trend following","mean-reversion":"Mean reversion"};
    if(b.length>=comparisonMinimum){
      for(const [name,result] of Object.entries(compare(b,options))){
        const tr=document.createElement("tr");
        for(const value of [names[name],fmt(result.final)+" "+quote,fmt(result.returnPct)+"%",fmt(result.drawdown)+"%",fmt(result.fees,4),String(result.fills.length)]){
          const td=document.createElement("td");td.textContent=value;tr.append(td);
        }comparisonRows.append(tr);
      }
      byId("comparison-note").textContent="Fixed illustrative rules; not a ranking or proof of a profitable edge.";
    }else{
      const tr=document.createElement("tr"),td=document.createElement("td");td.colSpan=6;td.textContent="At least 13 observations are required for full comparison.";tr.append(td);comparisonRows.append(tr);
      byId("comparison-note").textContent="Short histories are insufficient for comparative evaluation.";
    }
    const holdRows=byId("holdout-rows");holdRows.replaceChildren();
    try{
      const evaluation=holdout(b,options,Number(byId("holdout-split").value));
      byId("holdout-count").textContent=evaluation.development.observations+" development / "+evaluation.holdout.observations+" holdout";
      for(const [name,d] of Object.entries(evaluation.development.strategies)){
        const h=evaluation.holdout.strategies[name],tr=document.createElement("tr");
        for(const value of [names[name],fmt(d.returnPct)+"%",fmt(h.returnPct)+"%",fmt(h.drawdown)+"%",h.observationVolatility===null?"n/a":fmt(h.observationVolatility,4)+"%",fmt(h.excessVsBuyHold)+" pp",h.meanRealizedSellPnl===null?"n/a":fmt(h.meanRealizedSellPnl,4)+" "+quote]){
          const td=document.createElement("td");td.textContent=value;tr.append(td);
        }holdRows.append(tr);
      }
    }catch(err){
      byId("holdout-count").textContent="Insufficient observations";
      const tr=document.createElement("tr"),td=document.createElement("td");td.colSpan=7;td.textContent=err.message;tr.append(td);holdRows.append(tr);
    }
    byId("message").classList.remove("error");
    byId("message").textContent=(state.source==="Synthetic sample"?"Synthetic data for demonstration.":"Imported local observations. No data was uploaded.")+" Fee and quantity-step assumptions are illustrative.";
    chart();
  }catch(e){error(e.message);}
}
function error(msg){const m=byId("message");m.textContent=msg;m.classList.add("error");}
byId("config").addEventListener("submit",e=>{e.preventDefault();render();});
byId("holdout-split").addEventListener("change",render);
let historyImport=0;
byId("reset-sample").addEventListener("click",()=>{historyImport++;byId("upload").value="";state.books=sample();state.source="Synthetic sample";byId("config").reset();byId("holdout-split").value="70";render();});
byId("upload").addEventListener("change",async e=>{const file=e.target.files?.[0];if(!file)return;const token=++historyImport;try{if(file.size>2_000_000)throw Error("History file exceeds the 2 MB demo limit.");const books=normalize(JSON.parse(await file.text()));if(token!==historyImport)return;state.books=books;state.source="Imported history";render();}catch(err){if(token===historyImport)error("Import rejected; previous dataset retained. "+(err.message||"Invalid history JSON."));}finally{if(token===historyImport)e.target.value="";}});
const journalState={data:sampleJournal(),source:"Synthetic browser example"};
function renderJournal(){
  const j=journalState.data,p=j.paper,quote=j.symbol.split("-")[1];
  byId("journal-source").textContent=journalState.source;
  byId("journal-status").textContent=j.status;
  byId("journal-strategy").textContent=j.strategy;
  byId("journal-count").textContent=j.observations+" / "+j.requested;
  byId("journal-fee-bps").textContent=fmt(j.feeBps,1)+" bps";
  byId("journal-equity").textContent=p?fmt(p.final)+" "+quote:"—";
  byId("journal-return").textContent=p?(p.returnPct>0?"+":"")+fmt(p.returnPct)+"%":"—";
  byId("journal-drawdown").textContent=p?fmt(p.drawdown)+"%":"—";
  byId("journal-fees").textContent=p?fmt(p.fees,4)+" "+quote:"—";
  byId("journal-fillcount").textContent=p?p.fills.length+" virtual fills":"No result";
  byId("journal-window").textContent=p?date(p.points[0].timestamp)+" – "+date(p.points.at(-1).timestamp):"—";
  byId("journal-chart-shell").hidden=!p;
  byId("journal-no-result").hidden=!!p;
  byId("journal-holdings").textContent=p?fmt(p.cash,2)+" "+quote+" · "+fmt(p.units,8)+" units":"—";
  const tbody=byId("journal-fills");tbody.replaceChildren();
  if(p)for(const fill of p.fills){const tr=document.createElement("tr");for(const value of [date(fill.timestamp),fill.side,fmt(fill.quantity,8),fmt(fill.gross,4),fmt(fill.fee,4)]){const td=document.createElement("td");td.textContent=value;tr.append(td);}tbody.append(tr);}
  if(!p||!p.fills.length){const tr=document.createElement("tr"),td=document.createElement("td");td.colSpan=5;td.textContent="No virtual fills.";tr.append(td);tbody.append(tr);}
  const message=byId("journal-message");message.classList.remove("error");
  message.textContent=j.status!=="completed"?"Session "+j.status+": "+j.error+" · Partial results only.":journalState.source==="Synthetic browser example"?"Synthetic browser example, not a captured paper session.":"Local journal passed browser consistency checks. No data was uploaded.";
  if(p)drawChart(byId("journal-plot"),p.points,j.initial);
}
function selectView(view){
  for(const name of ["replay","journal","scanner","monitor","tutorial"]){
    byId(name+"-view").hidden=name!==view;
    byId("show-"+name).setAttribute("aria-pressed",String(name===view));
  }
  if(view==="journal")renderJournal();else if(view==="replay")chart();
}
for(const name of ["replay","journal","scanner","monitor","tutorial"])byId("show-"+name).addEventListener("click",()=>selectView(name));
initScannerAndTutorial(selectView);
initMonitor();
let journalImport=0;
byId("journal-sample").addEventListener("click",()=>{journalImport++;byId("journal-upload").value="";journalState.data=sampleJournal();journalState.source="Synthetic browser example";renderJournal();});
byId("journal-upload").addEventListener("change",async e=>{const file=e.target.files?.[0];if(!file)return;const token=++journalImport;try{if(file.size>2_000_000)throw Error("Journal exceeds the 2 MB limit.");const data=parseJournal(JSON.parse(await file.text()));if(token!==journalImport)return;journalState.data=data;journalState.source="Imported local journal";renderJournal();}catch(err){if(token===journalImport){const message=byId("journal-message");message.classList.add("error");message.textContent="Import rejected; previous journal retained. "+(err.message||"Invalid journal file.");}}finally{if(token===journalImport)e.target.value="";}});
function redrawCharts(){
  chart();
  if(!byId("journal-view").hidden&&journalState.data.paper)drawChart(byId("journal-plot"),journalState.data.paper.points,journalState.data.initial);
}
const theme=byId("theme");
theme.addEventListener("change",()=>{
  if(theme.value==="system")delete document.documentElement.dataset.theme;
  else document.documentElement.dataset.theme=theme.value;
  redrawCharts();
});
window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change",redrawCharts);
window.addEventListener("resize",redrawCharts);
render();
