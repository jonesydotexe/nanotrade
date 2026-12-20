import {normalize,sample,replay,compare,comparisonMinimum} from "./engine.mjs";
const byId=id=>document.getElementById(id);
const state={books:sample(),source:"Synthetic sample",result:null};
const fmt=(n,d=2)=>n.toLocaleString("en-GB",{minimumFractionDigits:d,maximumFractionDigits:d});
const date=n=>new Date(n).toISOString().slice(0,16).replace("T"," ")+" UTC";
function chart(){
  if (!state.result) return;
  const canvas=byId("plot"), bounds=canvas.getBoundingClientRect(), ratio=window.devicePixelRatio||1;
  if(!bounds.width || !bounds.height) return;
  canvas.width=Math.round(bounds.width*ratio);canvas.height=Math.round(bounds.height*ratio);
  const c=canvas.getContext("2d");c.scale(ratio,ratio);
  const w=bounds.width,h=bounds.height, pad={left:60,right:12,top:14,bottom:12};
  const ps=state.result.points, base=state.result.initial, vals=[...ps.map(p=>p.equity),base];
  const lo=Math.min(...vals),hi=Math.max(...vals),range=Math.max(hi-lo,Math.abs(base)*.01,.01);
  const min=lo-range*.12,max=hi+range*.12;
  const x=i=>pad.left+i/(ps.length-1)*(w-pad.left-pad.right);
  const y=v=>pad.top+(max-v)/(max-min)*(h-pad.top-pad.bottom);
  c.font="10px system-ui";c.textAlign="right";c.textBaseline="middle";
  for(let i=0;i<5;i++){const v=min+(max-min)*i/4;const yy=y(v);c.strokeStyle="#e3eaea";c.lineWidth=1;c.beginPath();c.moveTo(pad.left,yy);c.lineTo(w-pad.right,yy);c.stroke();c.fillStyle="#63767b";c.fillText(fmt(v,2),pad.left-8,yy);}
  c.strokeStyle="#84989b";c.setLineDash([4,4]);c.beginPath();c.moveTo(pad.left,y(base));c.lineTo(w-pad.right,y(base));c.stroke();c.setLineDash([]);
  c.beginPath();ps.forEach((p,i)=>i?c.lineTo(x(i),y(p.equity)):c.moveTo(x(i),y(p.equity)));c.lineTo(x(ps.length-1),h-pad.bottom);c.lineTo(x(0),h-pad.bottom);c.closePath();
  const gradient=c.createLinearGradient(0,pad.top,0,h);gradient.addColorStop(0,"#9acfc05e");gradient.addColorStop(1,"#9acfc005");c.fillStyle=gradient;c.fill();
  c.beginPath();ps.forEach((p,i)=>i?c.lineTo(x(i),y(p.equity)):c.moveTo(x(i),y(p.equity)));c.strokeStyle="#176c63";c.lineWidth=2.2;c.stroke();
}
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
    byId("message").classList.remove("error");
    byId("message").textContent=(state.source==="Synthetic sample"?"Synthetic data for demonstration.":"Imported local observations. No data was uploaded.")+" Fee and quantity-step assumptions are illustrative.";
    chart();
  }catch(e){error(e.message);}
}
function error(msg){const m=byId("message");m.textContent=msg;m.classList.add("error");}
byId("config").addEventListener("submit",e=>{e.preventDefault();render();});
byId("reset-sample").addEventListener("click",()=>{state.books=sample();state.source="Synthetic sample";byId("config").reset();render();});
byId("upload").addEventListener("change",async e=>{const file=e.target.files?.[0];if(!file)return;try{if(file.size>2_000_000)throw Error("History file exceeds the 2 MB demo limit.");state.books=normalize(JSON.parse(await file.text()));state.source="Imported history";render();}catch(err){error(err.message||"Invalid history JSON.");}finally{e.target.value="";}});
window.addEventListener("resize",chart);
render();
