// Browser demonstration only: approximate Number arithmetic. Python CLI is canonical.
const positive = n => Number.isFinite(n) && n > 0;
const finiteDecimal = value => {
  if (typeof value !== "string" && typeof value !== "number") throw Error("Invalid numeric field.");
  if (typeof value === "string" && (value.length > 80 || !/^[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?$/.test(value))) throw Error("Invalid numeric field.");
  const n = Number(value);
  if (!positive(n) || n < 1e-20 || n > 1e20) throw Error("Invalid price or quantity.");
  return n;
};
export function normalize(raw) {
  if (!Array.isArray(raw) || raw.length < 2 || raw.length > 1000) throw Error("Select JSON history with 2–1,000 observations.");
  const books = raw.map(row => {
    if (!row || typeof row.symbol !== "string" || !/^[A-Z0-9]{2,12}-[A-Z0-9]{2,12}$/.test(row.symbol) || row.region !== "UK") throw Error("Expected a UK NanoTrade history export.");
    if (typeof row.timestamp_utc !== "string" || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|\+00:00)$/.test(row.timestamp_utc)) throw Error("Expected an explicit UTC timestamp.");
    const timestamp = Date.parse(row.timestamp_utc);
    if (!Number.isFinite(timestamp) || timestamp <= 0 || new Date(timestamp).toISOString().slice(0,19) !== row.timestamp_utc.slice(0,19)) throw Error("Invalid timestamp.");
    const levels = (items, descending) => {
      if (!Array.isArray(items) || items.length < 1 || items.length > 50) throw Error("Invalid order-book depth.");
      const out = items.map(x => ({price: finiteDecimal(x?.price), quantity: finiteDecimal(x?.quantity)}));
      for (let i=1;i<out.length;i++) {
        if (descending ? out[i].price >= out[i-1].price : out[i].price <= out[i-1].price) throw Error("Invalid price ordering.");
      }
      return out;
    };
    const bids = levels(row.bids,true), asks = levels(row.asks,false);
    if (bids[0].price >= asks[0].price) throw Error("Crossed or locked book.");
    return {symbol:row.symbol, timestamp,bids,asks};
  }).sort((a,b)=>a.timestamp-b.timestamp);
  if (books.some((b,i)=>b.symbol !== books[0].symbol || (i && b.timestamp === books[i-1].timestamp))) throw Error("Mixed markets or duplicate timestamps.");
  return books;
}
export function sample() {
  return normalize(Array.from({length:48},(_,i)=>{
    const m=36200+i*9+440*Math.sin(i/5.5)-190*Math.sin(i/2.6);
    const t=Date.UTC(2026,0,1,12,i);
    const levels=(direction)=>Array.from({length:3},(_,j)=>({price:(m+direction*(4+j*11)).toFixed(2),quantity:[0.003,0.005,0.009][j].toFixed(8)}));
    return {symbol:"BTC-GBP",region:"UK",timestamp_utc:new Date(t).toISOString(), bids:levels(-1), asks:levels(1)};
  }));
}
export const strategies = ["cash","buy-hold","rebalance","trend","mean-reversion"];
export const comparisonMinimum = 13;
const mid = b => (b.bids[0].price+b.asks[0].price)/2;
function target(book,cash,units,exposure,tolerance=0) {
  const value=units*mid(book), total=cash+value;
  if(total<=0 || Math.abs(value/total-exposure)<=tolerance) return null;
  const difference=exposure*total-value;
  if(difference>0 && cash>0) return {side:"buy",fraction:Math.min(1,difference/cash)};
  if(difference<0 && value>0) return {side:"sell",fraction:Math.min(1,-difference/value)};
  return null;
}
function makePolicy(name) {
  const window=[];
  return (i,book,cash,units) => {
    if(name==="cash")return null;
    if(name==="buy-hold")return i===0?{side:"buy",fraction:1}:null;
    if(name==="rebalance")return target(book,cash,units,.5,.05);
    const current=mid(book);
    if(name==="trend"){
      window.push(current);if(window.length>12)window.shift();
      if(window.length<12)return null;
      const fast=window.slice(-5).reduce((a,b)=>a+b,0)/5;
      const slow=window.reduce((a,b)=>a+b,0)/12;
      return target(book,cash,units,fast>slow?1:0,.05);
    }
    if(window.length<10){window.push(current);return null;}
    const mean=window.reduce((a,b)=>a+b,0)/10;
    window.shift();window.push(current);
    const change=(current-mean)/mean;
    return change<=-.01?target(book,cash,units,.5,.05):change>=.01?target(book,cash,units,0,.05):null;
  };
}
export function replay(books,{benchmark,cash,feeBps,gapSeconds}) {
  if (!strategies.includes(benchmark) || !positive(cash) || cash>1e9 || !Number.isFinite(feeBps) || feeBps<0 || feeBps>10000 || !Number.isInteger(gapSeconds) || gapSeconds<=0 || gapSeconds>86400) throw Error("Check the experiment inputs.");
  const rate=feeBps/10000, initial=cash, step=1e-8, fills=[],points=[];
  let units=0, fees=0, peak=initial, drawdown=0, expired=0, unfilled=0, pending=null;
  const policy=makePolicy(benchmark);
  books.forEach((book,i)=>{
    if (pending) {
      if (book.timestamp-books[i-1].timestamp>gapSeconds*1000) expired++;
      else {
        const buy=pending.side==="buy", levels=buy?book.asks:book.bids;
        let remaining=(buy?cash:units)*pending.fraction,gross=0,cost=0,filled=0;
        for (const level of levels) {
          const capacity=buy?remaining/(level.price*(1+rate)):remaining;
          let qty=Math.floor(Math.min(level.quantity,Math.max(0,capacity))/step)*step;
          if ((buy?qty*level.price*(1+rate):qty)>remaining) qty=Math.max(0,qty-step);
          const value=qty*level.price,fee=value*rate;
          remaining-=buy?value+fee:qty;
          gross+=value;cost+=fee;filled+=qty;
        }
        if (filled>0) {
          cash=Math.max(0,buy?cash-gross-cost:cash+gross-cost);
          units=Math.max(0,buy?units+filled:units-filled);
          fees+=cost;
          fills.push({timestamp:book.timestamp,side:buy?"Buy":"Sell",quantity:filled,gross,fee:cost});
        } else unfilled++;
      }
    }
    const equity=cash+units*book.bids[0].price;
    peak=Math.max(peak,equity);drawdown=Math.max(drawdown,(peak-equity)/peak*100);
    points.push({timestamp:book.timestamp,equity,cash,units});
    pending=policy(i,book,cash,units);
  });
  const final=points.at(-1).equity;
  return {points,final,initial,returnPct:(final-initial)/initial*100,drawdown,fees,fills,expired,unfilled};
}
export function compare(books,options) {
  if(books.length<comparisonMinimum)throw Error("Comparison requires at least 13 observations.");
  return Object.fromEntries(strategies.map(benchmark=>[benchmark,replay(books,{...options,benchmark})]));
}
export function quality(books,gapSeconds){
  if(!books.length || !Number.isFinite(gapSeconds) || gapSeconds<=0)throw Error("Invalid quality inputs.");
  const gaps=books.slice(1).map((b,i)=>(b.timestamp-books[i].timestamp)/1000);
  if(gaps.some(x=>x<=0))throw Error("Nonchronological observations.");
  const median=values=>{const a=[...values].sort((x,y)=>x-y),i=Math.floor(a.length/2);return a.length%2?a[i]:(a[i-1]+a[i])/2};
  const spreads=books.map(b=>(b.asks[0].price-b.bids[0].price)/mid(b)*10000);
  return {observations:books.length,spanSeconds:(books.at(-1).timestamp-books[0].timestamp)/1000,
    medianGap:gaps.length?median(gaps):null,maxGap:gaps.length?Math.max(...gaps):null,
    gapsOver:gaps.filter(x=>x>gapSeconds).length,medianSpread:median(spreads),maxSpread:Math.max(...spreads)};
}
export function describe(result){
  const changes=[];
  let undefinedIntervals=0;
  for(let i=1;i<result.points.length;i++){
    const previous=result.points[i-1].equity;
    if(previous===0)undefinedIntervals++;
    else changes.push((result.points[i].equity-previous)/previous*100);
  }
  const mean=changes.length?changes.reduce((a,b)=>a+b,0)/changes.length:null;
  const volatility=changes.length>=2?Math.sqrt(changes.reduce((a,b)=>a+(b-mean)**2,0)/(changes.length-1)):null;
  let units=0,cost=0;const realized=[];
  for(const fill of result.fills){
    if(fill.side==="Buy"){units+=fill.quantity;cost+=fill.gross+fill.fee;}
    else{
      const qty=Math.min(units,fill.quantity);
      if(qty<=0||fill.quantity-units>Math.max(1e-12,units*1e-9))throw Error("Virtual inventory mismatch.");
      const basis=qty===units?cost:cost*qty/units;
      realized.push(fill.gross-fill.fee-basis);units-=qty;cost-=basis;
    }
  }
  return {meanObservationReturn:mean,observationVolatility:volatility,undefinedIntervals,
    realizedSellEvents:realized.length,meanRealizedSellPnl:realized.length?realized.reduce((a,b)=>a+b,0)/realized.length:null,
    positiveSellEventPct:realized.length?100*realized.filter(x=>x>0).length/realized.length:null};
}
export function holdout(books,options,splitPercent=70){
  if(!Number.isInteger(splitPercent)||splitPercent<50||splitPercent>80)throw Error("Development split must be 50–80%.");
  const cut=Math.floor(books.length*splitPercent/100),dev=books.slice(0,cut),test=books.slice(cut);
  if(dev.length<comparisonMinimum||test.length<comparisonMinimum)throw Error("At least 13 observations in each segment are required ("+dev.length+" / "+test.length+").");
  const segment=items=>{
    const results=compare(items,options);
    return {observations:items.length,first:items[0].timestamp,last:items.at(-1).timestamp,
      strategies:Object.fromEntries(Object.entries(results).map(([name,r])=>[name,{returnPct:r.returnPct,drawdown:r.drawdown,excessVsBuyHold:r.returnPct-results["buy-hold"].returnPct,excessVsCash:r.returnPct-results.cash.returnPct,...describe(r)}]))};
  };
  return {development:segment(dev),holdout:segment(test)};
}
