import {sample,replay,strategies} from "./engine.mjs";
const invalid=()=>{throw Error("Malformed or internally inconsistent paper journal.");};
const num=(v,min=-1e50,max=1e50)=>{
  if((typeof v!=="string"&&typeof v!=="number")||(typeof v==="string"&&(v.length>256||!/^[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?$/.test(v))))invalid();
  const n=Number(v);if(!Number.isFinite(n)||n<min||n>max)invalid();return n;
};
const integer=(v,min,max)=>{if(!Number.isInteger(v)||v<min||v>max)invalid();return v;};
const near=(a,b)=>Math.abs(a-b)<=1e-9*Math.max(1,Math.abs(a),Math.abs(b));

export function parseJournal(raw){
  if(!raw||raw.mode!=="paper"||(raw.schema_version!==undefined&&raw.schema_version!==1)||!strategies.includes(raw.strategy)||!["completed","aborted","interrupted"].includes(raw.status))invalid();
  if(typeof raw.symbol!=="string"||!/^[A-Z0-9]{2,12}-[A-Z0-9]{2,12}$/.test(raw.symbol))invalid();
  const requested=integer(raw.requested,2,120),attempted=integer(raw.attempted,0,requested),observations=integer(raw.observations,0,attempted),duplicates=integer(raw.duplicates,0,attempted-observations);
  integer(raw.inserted,0,observations);integer(raw.interval_seconds,2,60);
  if(raw.status==="completed"&&(attempted!==requested||observations+duplicates!==attempted||raw.error!==null))invalid();
  if(raw.status!=="completed"&&typeof raw.error!=="string")invalid();
  if(!raw.assumptions)invalid();
  const initial=num(raw.assumptions.initial_cash,1e-8,1e12),feeBps=num(raw.assumptions.fee_bps,0,10000);
  num(raw.assumptions.quantity_step,1e-20,1e12);integer(raw.assumptions.max_execution_gap_ms,1,Number.MAX_SAFE_INTEGER);
  const data={symbol:raw.symbol,status:raw.status,error:raw.error,strategy:raw.strategy,requested,attempted,observations,duplicates,initial,feeBps,paper:null};
  const p=raw.paper;
  if(p===null){if(raw.status==="completed"&&observations>=2)invalid();return data;}
  if(!p||p.symbol!==raw.symbol||!Array.isArray(p.points)||!Array.isArray(p.fills)||p.points.length<2||p.points.length>observations||p.fills.length>=p.points.length||!near(num(p.initial_cash,0),initial))invalid();
  if(raw.status==="completed"&&p.points.length!==observations)invalid();
  let peak=initial,drawdown=0;
  const points=p.points.map((point,i)=>{
    if(!point)invalid();
    const row={timestamp:integer(point.timestamp_ms,1,253402300799999),cash:num(point.cash,0),units:num(point.units,0),equity:num(point.equity,0)};
    if(i&&row.timestamp<=p.points[i-1].timestamp_ms)invalid();
    if(!i&&(!near(row.cash,initial)||row.units!==0||!near(row.equity,initial)))invalid();
    if(row.equity<row.cash&&!near(row.equity,row.cash))invalid();
    peak=Math.max(peak,row.equity);drawdown=Math.max(drawdown,(peak-row.equity)/peak*100);return row;
  });
  const final=points.at(-1),returns=(final.equity-initial)/initial*100;
  if(!near(final.cash,num(p.final_cash,0))||!near(final.units,num(p.final_units,0))||!near(final.equity,num(p.final_equity,0))||!near(returns,num(p.return_pct))||!near(drawdown,num(p.max_drawdown_pct,0,100)))invalid();
  let fees=0,previous=points[0].timestamp;
  const fills=p.fills.map(fill=>{
    if(!fill||!["buy","sell"].includes(fill.side))invalid();
    const timestamp=integer(fill.timestamp_ms,1,253402300799999);
    if(timestamp<=previous||!points.some(point=>point.timestamp===timestamp))invalid();previous=timestamp;
    const row={timestamp,side:fill.side,quantity:num(fill.quantity,0),gross:num(fill.gross_quote,0),fee:num(fill.fee_quote,0)};
    if(row.quantity<=0||row.gross<=0)invalid();
    num(fill.remaining,0);fees+=row.fee;return row;
  });
  if(!near(fees,num(p.total_fees,0)))invalid();
  integer(p.expired_signals,0,points.length-1);integer(p.unfilled_signals,0,points.length-1);
  if(typeof p.terminal_signal_unexecuted!=="boolean")invalid();
  data.paper={points,fills,final:final.equity,returnPct:returns,drawdown,fees,cash:final.cash,units:final.units};
  return data;
}

export function sampleJournal(){
  const books=sample(),r=replay(books,{benchmark:"buy-hold",cash:100,feeBps:10,gapSeconds:300});
  return {symbol:books[0].symbol,status:"completed",error:null,strategy:"buy-hold",
    requested:books.length,attempted:books.length,observations:books.length,duplicates:0,initial:r.initial,feeBps:10,
    paper:{points:r.points,fills:r.fills.map(f=>({...f,side:f.side.toLowerCase()})),final:r.final,
      returnPct:r.returnPct,drawdown:r.drawdown,fees:r.fees,cash:r.points.at(-1).cash,units:r.points.at(-1).units}};
}
