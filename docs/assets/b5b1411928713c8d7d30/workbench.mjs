import {parseScan,sampleScan,estimate,formatFixed} from "./scanner.mjs";
const el=id=>document.getElementById(id);
const money=n=>n===null?"—":"£"+formatFixed(n);
const lessons=[
  {title:"Choose a virtual budget",text:"Keep research money separate from real money. The scanner example starts with a £7 virtual bankroll and £0.70 virtual order budget. No funds are moved.",question:"What happens when you change the virtual bankroll?",answers:["Your real account balance changes","Only hypothetical calculations change","An order is placed"],correct:1,explain:"The bankroll is a local simulation input.",view:"scanner"},
  {title:"Understand bid, ask and spread",text:"A bid is a quoted buying price; an ask is a quoted selling price. For an illustrative £99 bid and £100 ask, the gap is £1. The spread is a cost of immediacy, not guaranteed profit.",question:"Would buying at £100 and immediately selling at £99 create a profit before fees?",answers:["Yes","No — a £1 loss per unit","It is guaranteed to break even"],correct:1,explain:"The quoted spread creates a £1 loss per unit in this example, before fees and execution uncertainty.",view:"scanner"},
  {title:"Check minimum order constraints",text:"The scanner estimates the smallest quantity satisfying base and quote minima and increments, plus a fee assumption. Data may be historical; the estimate is not an exchange order check.",question:"A hypothetical minimum including fees is £0.80 and the virtual order budget is £0.70. Does it fit?",answers:["Yes","No","Only if leverage is used"],correct:1,explain:"Do not assume an order can be placed below the venue's constraints or above the budget.",view:"scanner"},
  {title:"Compare data quality and costs",text:"Imported snapshots have limited observations. Look at spread, sample coverage, gaps and fee assumptions. Quoted volume and depth describe recorded liquidity; neither proves a fill.",question:"What does a low recorded spread establish?",answers:["A profitable strategy","A smaller quoted gap at that observation","A guaranteed future fill"],correct:1,explain:"It describes a historical quote, not profitability or future liquidity.",view:"scanner"},
  {title:"Replay and compare strategies",text:"Compare the same historical observations and cost assumptions against cash and buy-and-hold benchmarks. Observe drawdown and separate chronological holdout results.",question:"One simulated strategy has the highest return on a tiny sample. What does that establish?",answers:["Nothing conclusive about a repeatable edge","Guaranteed future returns","It should be traded immediately"],correct:0,explain:"Sparse data and simplified fills are not evidence of an edge. Evaluate further without risking funds.",view:"replay"},
  {title:"Review the paper journal",text:"Inspect virtual fills, fees, balance and drawdown. A paper session is not a brokerage statement. Record why an assumption or result was misleading.",question:"Can a paper journal confirm real execution or actual account balances?",answers:["Yes","No, it contains simulated results only"],correct:1,explain:"Keep account data and execution outside this research lab.",view:"journal"}
];
export function initScannerAndTutorial(openView){
  let data=sampleScan(),source="Synthetic example",generation=0;
  const message=(text,error=false)=>{el("scan-message").textContent=text;el("scan-message").classList.toggle("error",error);};
  const render=()=>{
    try{
      const budget=el("scan-budget").value,bank=el("scan-bankroll").value,fee=el("scan-fee").value;
      const items=data.rows.map(row=>({row,result:estimate(row,budget,bank,fee)}));
      const sort=el("scan-sort").value;
      const by=(a,b)=>a===null?b===null?0:1:b===null?-1:a<b?-1:a>b?1:0;
      items.sort((a,b)=>(sort==="cost"?by(a.result.cost,b.result.cost):sort==="spread"?by(a.result.spread,b.result.spread):sort==="volume"?a.row.volume===null?b.row.volume===null?0:1:b.row.volume===null?-1:by(b.row.volume,a.row.volume):0)||a.row.symbol.localeCompare(b.row.symbol));
      const fits=items.filter(x=>x.result.status==="Within budget");
      el("scan-count").textContent=String(items.length);
      el("scan-fits").textContent=String(fits.length);
      el("scan-order").textContent="£"+budget;
      el("scan-depth-count").textContent=String(items.filter(x=>x.row.depth).length);
      el("scan-source").textContent=source;
      el("scan-age").textContent=source==="Synthetic example"?"Fabricated data":new Date(data.ticker).toISOString()+" · recorded only";
      const tbody=el("scan-rows");tbody.replaceChildren();
      for(const {row,result} of el("scan-affordable").checked?fits:items){
        const tr=document.createElement("tr");
        const spread=result.spread===null?"—":(result.spread/100n).toString()+"."+(result.spread%100n).toString().padStart(2,"0");
        for(const v of [row.symbol,formatFixed(row.minBase),money(row.minQuote),money(result.cost),spread,money(row.volume),row.depth?money(row.depth.bid)+" / "+money(row.depth.ask):"Not sampled",result.status]){
          const cell=document.createElement("td");cell.textContent=v;tr.append(cell);
        }
        tbody.append(tr);
      }
      if(!tbody.children.length){const tr=document.createElement("tr"),td=document.createElement("td");td.colSpan=8;td.textContent="No markets match the selected budget filter.";tr.append(td);tbody.append(tr);}
      message(source==="Synthetic example"?"Fabricated sample, not exchange data.":"Imported local recording; origin is not independently verified. No data uploaded.");
    }catch(e){
      el("scan-rows").replaceChildren();for(const id of ["scan-count","scan-fits","scan-order","scan-depth-count"])el(id).textContent="—";
      message(e.message||"Invalid budget.",true);
    }
  };
  el("scan-form").addEventListener("submit",e=>{e.preventDefault();render();});
  for(const id of ["scan-sort","scan-affordable","scan-bankroll","scan-budget","scan-fee"])el(id).addEventListener("change",render);
  el("scan-sample").addEventListener("click",()=>{generation++;el("scan-upload").value="";data=sampleScan();source="Synthetic example";el("scan-form").reset();render();});
  el("scan-upload").addEventListener("change",async e=>{
    const f=e.target.files?.[0];if(!f)return;const token=++generation;
    try{if(f.size>2_000_000)throw Error("Scan file exceeds 2 MB.");
      const parsed=parseScan(await f.text());if(token!==generation)return;
      data=parsed;source="Imported recorded scan";render();
    }catch(err){if(token===generation)message("Import rejected; previous dataset retained. "+err.message,true);}
    finally{if(token===generation)e.target.value="";}
  });
  let step=0,completed=new Set(),chosen=null;
  const renderLesson=()=>{
    const lesson=lessons[step];chosen=null;
    el("lesson-progress").textContent="Lesson "+(step+1)+" / "+lessons.length+" · "+completed.size+" correct";
    el("lesson-meter").value=step+1;
    el("lesson-title").textContent=lesson.title;el("lesson-text").textContent=lesson.text;el("lesson-question").textContent=lesson.question;
    el("lesson-answers").replaceChildren();
    for(const [i,answer] of lesson.answers.entries()){
      const label=document.createElement("label");label.className="lesson-option";
      const input=document.createElement("input");input.type="radio";input.name="lesson-choice";input.value=String(i);
      input.addEventListener("change",()=>{chosen=i;el("lesson-check").disabled=false;el("lesson-feedback").textContent="";});
      const text=document.createElement("span");text.textContent=answer;label.append(input,text);el("lesson-answers").append(label);
    }
    el("lesson-check").disabled=true;el("lesson-feedback").textContent="";
    el("lesson-prev").disabled=step===0;el("lesson-next").disabled=step===lessons.length-1;
    el("lesson-open").textContent="Open "+({replay:"market replay",scanner:"market scanner",journal:"paper journal"}[lesson.view]);
  };
  el("lesson-form").addEventListener("submit",e=>{e.preventDefault();if(chosen===null)return;
    if(chosen===lessons[step].correct){completed.add(step);el("lesson-feedback").textContent="Correct. "+lessons[step].explain;}
    else el("lesson-feedback").textContent="Not quite. "+lessons[step].explain+" Try again.";
    el("lesson-progress").textContent="Lesson "+(step+1)+" / "+lessons.length+" · "+completed.size+" correct";
  });
  el("lesson-prev").addEventListener("click",()=>{if(step>0){step--;renderLesson();}});
  el("lesson-next").addEventListener("click",()=>{if(step<lessons.length-1){step++;renderLesson();}});
  el("lesson-open").addEventListener("click",()=>openView(lessons[step].view));
  el("lesson-reset").addEventListener("click",()=>{step=0;completed.clear();renderLesson();});
  render();renderLesson();
}
