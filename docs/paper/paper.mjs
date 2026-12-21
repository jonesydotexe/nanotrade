const $ = id => document.getElementById(id);
const key = 'nanotrade.paper.pairs.v1';
const fields = {
  size:['Order lots',10], fee:['Fee (bps)',10,0],
  buy:['Buy limit (p)',100], sell:['Sell limit (p)',105,2],
  entry:['Volume at buy',10,0], exit:['Volume at sell',10,0],
  bidQ:['Ahead at buy',0,0], askQ:['Ahead at sell',0,0],
  minimum:['Minimum lots',1], value:['Minimum (p)',1]
};
const money = p => (p < 0 ? '−' : '') + '£' + (Math.abs(p)/100).toFixed(2);
const opening = {cash:2500,lots:0,cost:0,profit:0,fees:0};
for (const [id,[title,value,min=1]] of Object.entries(fields)) {
  const label = document.createElement('label');
  label.textContent = title;
  const input = document.createElement('input');
  Object.assign(input,{id,type:'number',value,min,max:10000,required:true});
  label.append(input);
  $('inputs').append(label);
}
$('mode').onchange = () => {
  for (const id of ['buy','entry','bidQ']) {
    $(id).parentElement.hidden = $(id).disabled = $('mode').value === 'close';
  }
};

function simulate(previous, t) {
  if (!['pair','close'].includes(t.mode)) throw Error('Invalid mode');
  for (const [id,[,,min=1]] of Object.entries(fields)) {
    if (!Number.isInteger(t[id]) || t[id]<min || t[id]>10000) throw Error('Invalid ticket');
  }
  const a = {...previous}, lines = [];
  function leg(side, size, price, volume, ahead) {
    const buying = side === 'Buy';
    const fee = n => Math.ceil(n * price * t.fee / 10000);
    const reject = reason => { lines.push(side + ' ' + reason); return 0; };
    if (size<t.minimum || size*price<t.value) return reject('below minimum');
    if (buying && size*price+fee(size)>a.cash) return reject('insufficient cash');
    if (!buying && size>a.lots) return reject('insufficient lots');
    const n = Math.min(size, Math.max(0,volume-ahead));
    lines.push(side+' '+n+'/'+size+' @ '+price+'p · fee '+money(fee(n))+
      ' · volume '+volume+' · ahead '+ahead);
    if (!n) return 0;
    a.fees += fee(n);
    if (buying) {
      const cost = n*price+fee(n);
      a.cash -= cost;
      a.cost += cost;
      a.lots += n;
    } else {
      const basis = Math.floor(a.cost*n/a.lots);
      const net = n*price-fee(n);
      a.cash += net;
      a.cost -= basis;
      a.lots -= n;
      a.profit += net-basis;
    }
    return n;
  }
  const n = t.mode==='pair' ? leg('Buy',t.size,t.buy,t.entry,t.bidQ) : t.size;
  if (n) leg('Sell',n,t.sell,t.exit,t.askQ);
  else lines.push('Sell skipped');
  return {a,lines,delta:a.profit-previous.profit};
}

function replay(tickets) {
  if (!Array.isArray(tickets) || tickets.length>1000) throw Error('Invalid journal');
  let a = opening;
  return tickets.map(t => {
    const result = simulate(a,t);
    a = result.a;
    return {...result,t};
  });
}

function draw(rows) {
  const ctx = document.querySelector('canvas').getContext('2d');
  const points = [0,...rows.map(r=>r.a.profit)];
  const lo = Math.min(-1,...points), hi = Math.max(1,...points);
  const y = p => 16+208*(hi-p)/(hi-lo);
  ctx.clearRect(0,0,900,240);
  ctx.fillStyle = '#527181';
  ctx.fillRect(0,y(0),900,2);
  ctx.beginPath();
  points.forEach((p,i)=>ctx.lineTo(10+880*i/Math.max(1,rows.length),y(p)));
  ctx.strokeStyle = '#64ebca';
  ctx.lineWidth = 5;
  ctx.stroke();
}

function render(rows) {
  const a = rows.at(-1)?.a ?? opening;
  for (const id of ['cash','profit','cost','fees']) $(id).textContent = money(a[id]);
  $('lots').textContent = a.lots;
  $('summary').textContent = rows.length+' / 1000 simulations · '+money(a.profit)+
    ' realised ('+(a.profit/25).toFixed(2)+'% of opening cash)';
  draw(rows);
  $('history').replaceChildren();
  rows.forEach(({t,a,lines,delta},i)=>{
    const item = document.createElement('details');
    const title = document.createElement('summary');
    const info = document.createElement('p');
    title.textContent = '#'+(i+1)+' · '+lines[0].split(' ·')[0]+
      (lines[1]?' → '+lines[1].split(' ·')[0]:'')+' · '+money(delta);
    info.textContent = [...lines,'Requested '+t.size+' lots · '+t.fee+' bps · minimum '+t.minimum+
      ' lots / '+t.value+'p','Cash '+money(a.cash)+' · '+a.lots+' lots costing '+money(a.cost),
      'Total fees '+money(a.fees)+' · cumulative P&L '+money(a.profit)].join('\n');
    item.append(title,info);
    $('history').prepend(item);
  });
  $('run').disabled = rows.length>=1000;
  $('reset').disabled = !rows.length;
}

let snapshot, tickets;
function stop(message) {
  $('run').disabled = $('reset').disabled = true;
  $('status').textContent = message;
}
async function save(next) {
  $('run').disabled = $('reset').disabled = true;
  try {
    await navigator.locks.request(key,()=>{
      if (localStorage.getItem(key)!==snapshot) return stop('Account changed elsewhere. Reload before continuing.');
      const rows = replay(next);
      const raw = JSON.stringify(next);
      localStorage.setItem(key,raw);
      snapshot = raw;
      tickets = next;
      render(rows);
      $('status').textContent = rows.length ? 'Saved · '+rows.at(-1).lines.join(' → ') : 'Account reset.';
    });
  } catch {
    stop('Could not confirm save. Reload to check the account.');
  }
}
$('ticket').onsubmit = event => {
  event.preventDefault();
  if ($('run').disabled) return;
  const t = {mode:$('mode').value};
  for (const [id,[,fallback]] of Object.entries(fields)) t[id] = $(id).disabled ? fallback : $(id).valueAsNumber;
  save([...tickets,t]);
};
$('reset').onclick = () => {
  if (confirm('Erase all paper history and restore £25?')) save([]);
};
addEventListener('storage',event=>{
  if (event.key===key || event.key===null) stop('Account changed elsewhere. Reload before continuing.');
});
try {
  snapshot = localStorage.getItem(key);
  tickets = snapshot===null ? [] : JSON.parse(snapshot);
  render(replay(tickets));
  $('status').textContent = tickets.length ? 'Restored local history.' : 'Ready for a synthetic simulation.';
  if (!navigator.locks) stop('Use HTTPS or localhost with browser locks enabled.');
} catch {
  stop('Cannot read local account. Existing data has been left untouched.');
}
