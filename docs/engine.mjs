// Browser demonstration only: approximate Number arithmetic. Python CLI is canonical.
const positive = n => Number.isFinite(n) && n > 0;
const finiteDecimal = value => {
  if (typeof value !== "string" && typeof value !== "number") throw Error("Invalid numeric field.");
  if (typeof value === "string" && !value.trim()) throw Error("Invalid numeric field.");
  const n = Number(value);
  if (!positive(n) || n < 1e-20 || n > 1e20) throw Error("Invalid price or quantity.");
  return n;
};
export function normalize(raw) {
  if (!Array.isArray(raw) || raw.length < 2 || raw.length > 1000) throw Error("Select JSON history with 2–1,000 observations.");
  const books = raw.map(row => {
    if (!row || typeof row.symbol !== "string" || !/^[A-Z0-9]{2,12}-[A-Z0-9]{2,12}$/.test(row.symbol) || row.region !== "UK") throw Error("Expected a UK NanoTrade history export.");
    if (typeof row.timestamp_utc !== "string") throw Error("Missing UTC timestamp.");
    const timestamp = Date.parse(row.timestamp_utc);
    if (!Number.isFinite(timestamp) || timestamp <= 0) throw Error("Invalid timestamp.");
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
export function replay(books,{benchmark,cash,feeBps,gapSeconds}) {
  if (!["cash","buy-hold"].includes(benchmark) || !positive(cash) || cash>1e9 || !Number.isFinite(feeBps) || feeBps<0 || feeBps>10000 || !Number.isInteger(gapSeconds) || gapSeconds<=0 || gapSeconds>86400) throw Error("Check the experiment inputs.");
  const rate=feeBps/10000, initial=cash, step=1e-8, fills=[],points=[];
  let units=0, fees=0, peak=initial, drawdown=0, expired=0, unfilled=0;
  books.forEach((book,i)=>{
    if (benchmark==="buy-hold" && i===1) {
      if (book.timestamp-books[0].timestamp>gapSeconds*1000) expired++;
      else {
        let gross=0, cost=0, bought=0;
        for (const level of book.asks) {
          const budget=Math.max(0,cash-gross-cost);
          let qty=Math.floor(Math.min(level.quantity,budget/(level.price*(1+rate)))/step)*step;
          if (qty*level.price*(1+rate)>budget) qty=Math.max(0,qty-step);
          const value=qty*level.price, fee=value*rate;
          gross+=value;cost+=fee;bought+=qty;
        }
        if (bought>0) {
          cash=Math.max(0,cash-gross-cost); units+=bought; fees+=cost;
          fills.push({timestamp:book.timestamp,side:"Buy",quantity:bought,gross,fee:cost});
        } else unfilled++;
      }
    }
    const equity=cash+units*book.bids[0].price;
    peak=Math.max(peak,equity);drawdown=Math.max(drawdown,(peak-equity)/peak*100);
    points.push({timestamp:book.timestamp,equity});
  });
  const final=points.at(-1).equity;
  return {points,final,initial,returnPct:(final-initial)/initial*100,drawdown,fees,fills,expired,unfilled};
}
