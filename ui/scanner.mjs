/* Array-only scan format and exact fixed-point integer affordability estimates. */
const S=10n**18n;
const dec=/^(?:0|[1-9][0-9]{0,23})(?:\.[0-9]{1,18})?$/;
const sym=/^[A-Z0-9]{1,12}-GBP$/;
function fixed(value,zero=false){
  if(typeof value!=="string"||!dec.test(value))throw Error("Invalid decimal field.");
  const [a,b=""]=value.split(".");
  const n=BigInt(a)*S+BigInt(b.padEnd(18,"0"));
  if(n===0n&&!zero)throw Error("Nonpositive decimal field.");
  return n;
}
const ceil=(a,b)=>(a+b-1n)/b;
const max=(a,b)=>a>b?a:b;
export function formatFixed(n){
  const a=n/S,b=(n%S).toString().padStart(18,"0").replace(/0+$/,"");
  return a.toString()+(b?"."+b:"");
}
function stamp(t){if(!Number.isSafeInteger(t)||t<1||t>253402300799999)throw Error("Invalid timestamp.");return t;}
export function parseScan(raw,now=Date.now()){
  if(typeof raw!=="string"||raw.length>2_000_000)throw Error("Scan exceeds size limit.");
  // Only arrays/scalars are part of this format. Reject all object forms,
  // including duplicate object keys, before decoding. Bound nesting first.
  let depth=0,quoted=false,escaped=false;
  for(const c of raw){
    if(quoted){if(escaped)escaped=false;else if(c==="\\")escaped=true;else if(c==='"')quoted=false;continue;}
    if(c==='"')quoted=true;
    else if(c==="{"||c==="}")throw Error("Object keys are not allowed in scan files.");
    else if(c==="["){if(++depth>8)throw Error("Scan nested too deeply.");}
    else if(c==="]"){if(--depth<0)throw Error("Invalid scan array.");}
  }
  const data=JSON.parse(raw);
  return normalizeScan(data,now);
}
export function normalizeScan(data,now=Date.now()){
  if(!Array.isArray(data)||data.length!==5||data[0]!=="nanotrade-scan-v1"||data[1]!=="UK")throw Error("Unsupported UK scan format.");
  const captured=stamp(data[2]),ticker=stamp(data[3]);
  if(captured>now+5000||ticker>captured+5000||captured-ticker>60000)throw Error("Inconsistent scan timestamps.");
  if(!Array.isArray(data[4])||data[4].length<1||data[4].length>500)throw Error("Invalid scan row count.");
  const seen=new Set();
  const rows=data[4].map(row=>{
    if(!Array.isArray(row)||row.length!==10||typeof row[0]!=="string"||!sym.test(row[0])||seen.has(row[0]))throw Error("Invalid or duplicate GBP pair.");
    const [symbol,bs,qs,mb,xb,mq,bid,ask,vol,depth]=row;seen.add(symbol);
    const baseStep=fixed(bs),quoteStep=fixed(qs),minBase=fixed(mb),maxBase=fixed(xb),minQuote=fixed(mq);
    if(minBase>maxBase||baseStep>maxBase)throw Error("Invalid minimum/maximum constraint.");
    let b=null,a=null,v=null,d=null;
    if(bid!==null||ask!==null){b=fixed(bid);a=fixed(ask);if(b>=a)throw Error("Crossed quote.");}
    if(vol!==null){if(b===null)throw Error("Volume without quote.");v=fixed(vol,true);}
    if(depth!==null){
      if(b===null||!Array.isArray(depth)||depth.length!==3||Math.abs(stamp(depth[0])-ticker)>60000||depth[0]>captured+5000)throw Error("Invalid depth timestamp.");
      d={timestamp:depth[0],bid:fixed(depth[1],true),ask:fixed(depth[2],true)};
    }
    return {symbol,baseStep,quoteStep,minBase,maxBase,minQuote,bid:b,ask:a,volume:v,depth:d};
  });
  return {captured,ticker,rows};
}
export function estimate(row,budget,bankroll,feeBps){
  const cash=fixed(bankroll),allocation=fixed(budget),fee=fixed(feeBps,true);
  if(cash>1_000_000_000n*S||allocation>cash||fee>10_000n*S)throw Error("Budget must not exceed virtual bankroll; fee must be 0–10000 bps.");
  if(row.ask===null)return {status:"No quote",cost:null,spread:null,units:null};
  // Minimum whole base increments satisfying both minima. All amounts are
  // 18-place integers; quote notional and fee rounded up to quote increment.
  const units=max(ceil(row.minBase,row.baseStep),ceil(row.minQuote*S,row.ask*row.baseStep))*row.baseStep;
  const spread=ceil((row.ask-row.bid)*20000n*100n,row.ask+row.bid); // hundredths of a bp
  if(units>row.maxBase)return {status:"Constraints incompatible",cost:null,spread,units:null};
  const notional=ceil(units*row.ask,S*row.quoteStep)*row.quoteStep;
  const charge=ceil(notional*fee,10000n*S*row.quoteStep)*row.quoteStep;
  const cost=notional+charge;
  return {status:cost<=allocation?"Within budget":"Above budget",cost,spread,units,notional,charge};
}
export function sampleScan(){
  // Fabricated figures and labels: not a current exchange listing.
  const t=1767268800000;
  const rows=[
    ["BTC-GBP","0.0000001","0.01","0.00001","100","0.1","49990","50000","120000", [t,"800","900"]],
    ["ETH-GBP","0.0001","0.01","0.001","1000","0.1","2497","2500","42000",[t,"300","400"]],
    ["SOL-GBP","0.001","0.01","0.01","10000","0.1","99.9","100","10000",null],
    ["ADA-GBP","0.1","0.01","10","100000","0.1","0.49","0.5","2000",null],
    ["XRP-GBP","0.1","0.01","1","100000","0.1",null,null,null,null]
  ];
  return normalizeScan(["nanotrade-scan-v1","UK",t,t,rows]);
}
