// Data, the control tower and the rescue inbox. All text that comes from a customer is set with textContent.
const $ = id => document.getElementById(id);
const REASON = { CUSTOMER_NOT_REACHABLE: 'Not reachable', ADDRESS_ISSUE: 'Address issue', FUTURE_DELIVERY_REQUESTED: 'Asked for later', CUSTOMER_REFUSED: 'Refused', COD_NOT_READY: 'Cash not ready' };
const LANG = { en: 'English', hinglish: 'Hinglish', hi: 'Hindi', ta: 'Tamil' };
const OUT = { reattempt: 'Re-attempt booked', address_update: 'Address updated', prepaid: 'Switched to prepaid', rto: 'Returned (RTO)', opt_out: 'Opted out', close_politely: 'Closed politely', no_reply: 'No reply' };
const ACT = { reattempt: 're-attempt', address: 'address update', prepaid: 'switch to prepaid', rto: 'RTO', opt_out: 'opt-out' };
const RESCUES = ['reattempt', 'address_update', 'prepaid'], K = City.kinds;
let current = null, metrics = null, drawn = '', page = '', pat = null, EX = null, auto = false, chosen = false;

function el(tag, props = {}, ...kids) { const n = Object.assign(document.createElement(tag), props); n.append(...kids.flat().filter(k => k != null && k !== '')); return n; }
const art = (html, tag = 'i', cls = '') => el(tag, { innerHTML: html, className: cls });
const when = s => new Date(s * 1000).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Kolkata' });
const inr = x => Math.round(x).toLocaleString('en-IN');
let toastTimer; function toast(t) { $('toast').hidden = true; $('toast').textContent = t; requestAnimationFrame(() => $('toast').hidden = false); clearTimeout(toastTimer); toastTimer = setTimeout(() => $('toast').hidden = true, 5000); }

// ---- data: the live API, or the recorded examples that have the same shape

async function live(path, body) {
  const r = await fetch('/api/console/' + path, body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  if (r.status === 401 && path !== 'login') { if (!$('login').open) $('login').showModal(); throw new Error('Sign in first'); }
  const d = await r.json().catch(() => ({})); if (!r.ok) throw new Error(typeof d.detail === 'string' ? d.detail : 'That did not work'); return d;
}
const isExample = () => $('source').value === 'example';
async function loadExamples() { if (!EX) { const r = await fetch('/static/examples.json?v=7'); if (!r.ok) throw new Error('The recorded examples did not load'); EX = await r.json(); EX.metrics.median_minutes_to_resolve = null; } return EX; }
async function example(path, body) {
  await loadExamples(); const [p, query] = path.split('?'), q = new URLSearchParams(query), [, id, what] = p.split('/');
  if (p === 'metrics' || p === 'patterns') return EX[p];
  if (p === 'conversations') { const s = (q.get('q') || '').toLowerCase(); return { conversations: EX.conversations.filter(c => ['status', 'reason', 'lang', 'brand'].every(k => !q.get(k) || c[k] === q.get(k)) && (!s || (c.awb + ' ' + c.name).toLowerCase().includes(s))) }; }
  const d = EX.chats[id.replace('example-', '')], row = EX.conversations.find(c => c.id === id), now = Date.now() / 1000, note = kind => d.events.push({ id: 0, kind, detail: '{}', created_at: now });
  if (!d) throw new Error('No such example');
  if (!what) return d;
  if (what === 'links') return d.links;
  if (what === 'takeover' || what === 'handback') { const human = what === 'takeover'; d.conversation.mode = row.mode = human ? 'human' : 'agent'; note(human ? 'human_took_over' : 'handed_back_to_agent'); toast('Practice only: this is a recorded example'); return { ok: true }; }
  if (what === 'send') { d.messages.push({ id: 0, sender: 'ops', text: body.text, created_at: now }); row.last_text = body.text; row.last_sender = 'ops'; note('message_ops'); return { ok: true }; }
  throw new Error('This is a recorded example, so nothing goes to the TMS');
}
const api = (path, body) => (/conversations\/example-/.test(path) || (isExample() && /^(metrics|patterns|conversations)/.test(path))) ? example(path, body) : live(path, body);
$('loginform').onsubmit = async e => { e.preventDefault(); try { await live('login', { password: $('pw').value }); $('login').close(); $('pw').value = ''; $('pwerr').hidden = true; refresh(); } catch (x) { $('pwerr').textContent = x.message; $('pwerr').hidden = false; $('pw').select(); } };

// With no live chats the page shows the recorded examples, says so, and goes back when live chats arrive.
let liveSeen = 0;
async function pickSource() {
  if (chosen && !isExample()) { ribbon(); return; }
  const m = await live('metrics'); liveSeen = m.contacted;
  if (!chosen && !m.contacted && !isExample()) { auto = true; $('source').value = 'example'; }
  else if (auto && m.contacted && isExample() && !window.touring && !current && page !== 'play') { auto = false; $('source').value = ''; toast('Live chats have arrived'); }
  ribbon(m);
}
function ribbon(m) {
  const r = $('ribbon'); r.hidden = !isExample(); if (r.hidden) { r.dataset.k = ''; return; }
  const down = m?.poll.last_poll_error, why = liveSeen ? 'Live chats are ready.' : down ? 'No live chats now, because the TMS sandbox is not answering.' : 'No live chats yet, the app is still reading the TMS.';
  const k = why + liveSeen; if (r.dataset.k === k) return; r.dataset.k = k;
  r.replaceChildren(el('span', {}, el('b', { textContent: 'Recorded examples. ' }), `${why} Made-up customers, real agent replies.`), liveSeen ? el('button', { textContent: 'Show live chats', onclick: () => setSource('') }) : '');
}
function setSource(v) { $('source').value = v; chosen = true; auto = false; closeChat(); refresh(); loadPatterns(); }

// ---- small pieces

// Where a chat comes from. Every row, chat and pin says it, so nobody takes a demo for a live result.
const SRC = { live: ['Live', 'Live NDRs', 'A failed delivery read from the TMS sandbox, messaged by the running agent.'], demo: ['Demo', 'Demo customers', 'The customer’s replies are scripted. The agent and its TMS writes are real.'], eval: ['Test', 'Test runs', 'Started through the test hooks.'], example: ['Recorded', 'Recorded examples', 'Made-up customers, recorded replies from the real agent.'] };
const src = k => { const [name, , why] = SRC[k] || [k, k, '']; return el('span', { className: 'src ' + k, textContent: name, title: why }); };

const kindOf = c => c.status === 'handoff' || c.mode === 'human' ? 'attention' : c.status === 'saving' ? 'saving' : c.status === 'active' ? 'open' : c.outcome === 'rto' ? 'returned' : c.status === 'resolved' ? 'rescued' : 'stopped';
function tag(c) {
  const t = (cls, textContent) => el('span', { className: 'tag ' + cls, textContent });
  if (c.mode === 'human') return t('wait', 'With desk'); if (c.status === 'handoff') return t('wait', 'Needs a person');
  if (c.status === 'saving') return t('save', 'Saving to TMS'); if (c.status === 'active') return t('open', 'Open');
  return t(RESCUES.includes(c.outcome) ? 'good' : c.outcome === 'rto' || c.outcome === 'opt_out' ? 'bad' : '', OUT[c.outcome] || c.status);
}
const PAINT = [['#dcefe4', '#0f5a45'], ['#e5edfb', '#365da8'], ['#fbead4', '#8f4f0c'], ['#ece6f8', '#6c469f'], ['#f8e2df', '#a13f38']];
function face(name, priority) {
  const [bg, ink] = PAINT[[...(name || '?')].reduce((a, c) => a + c.charCodeAt(0), 0) % 5], n = el('span', { className: 'face', textContent: (name || '?').split(' ').map(x => x[0]).slice(0, 2).join('') }); n.style.cssText = `background:${bg};color:${ink}`;
  if (priority != null) { n.title = `Rescue priority ${priority} of 100`; n.insertAdjacentHTML('beforeend', `<svg viewBox="0 0 52 52" aria-hidden="true"><rect x="2" y="2" width="48" height="48" rx="17" stroke="#ecebdc"/><rect x="2" y="2" width="48" height="48" rx="17" pathLength="100" stroke="#d98a2b" stroke-dasharray="${Number(priority)} 100"/></svg>`); }
  return n;
}
const seenRows = new Set();
function rowView(c) {
  const b = el('button', { className: 'row' + (seenRows.has(c.id) ? '' : ' fresh'), onclick: () => openChat(c.id) }, face(c.name || c.awb, c.priority),
    el('span', {}, el('span', { className: 'topline' }, el('b', { textContent: c.name || c.awb }), tag(c)), el('p', {}, src(c.source), ` Priority ${c.priority}, ${c.brand}, ${REASON[c.reason] || c.reason}, ${LANG[c.lang]}`), el('p', { textContent: (c.last_sender === 'customer' ? 'Customer: ' : '') + (c.last_text || '').replace(/\n+/g, ' ') })));
  b.setAttribute('aria-current', c.id === current); seenRows.add(c.id); return b;
}
const shown = new Map();
function countTo(node, key, value, show = inr) {  // rolls from the last value to the new one
  const from = shown.get(key) ?? 0; shown.set(key, value); if (from === value || document.body.classList.contains('still')) { node.textContent = show(value); return; }
  const t0 = performance.now(); (function f(t) { const u = Math.min(1, Math.max(0, (t - t0) / 900)), e = 1 - (1 - u) ** 4; if (shown.get(key) !== value) return; node.textContent = show(from + (value - from) * e); if (u < 1 && node.isConnected) requestAnimationFrame(f); else node.textContent = show(value); })(t0);
  setTimeout(() => { if (shown.get(key) === value) node.textContent = show(value); }, 1000);
}

// ---- control tower

const city = new City($('city'), { onPick: id => openChat(id), tip: $('citytip') });
$('citylegend').replaceChildren(...Object.values(K).map(k => { const i = el('i'); i.style.background = k.color; return el('li', {}, i, k.name); }));
const KPIS = [['contacted', 'Contacted', 'phone', '#e5edfb', '#365da8'], ['replied', 'Replied', 'inbox', '#dcefe4', '#0f5a45'], ['resolved', 'Resolved', 'check', '#ece6f8', '#6c469f'], ['time', 'Median time to resolve', 'wait', '#e5edfb', '#365da8'], ['person', 'Need a person', 'user', '#fbead4', '#8f4f0c'], ['cost', 'Cost per rescue', 'heart', '#dcefe4', '#0f5a45']];
function drawNumbers() {
  const m = metrics, box = $('numbers'), mins = m.median_minutes_to_resolve;
  if (!box.children.length) {
    box.append(el('div', { className: 'kpi wide', id: 'k-rescued' }, art('<svg class="ring" viewBox="0 0 80 80"><circle cx="40" cy="40" r="32" stroke="#fff"/><circle class="val" cx="40" cy="40" r="32" stroke="#2f8f6b" pathLength="100" stroke-dasharray="100 100" stroke-dashoffset="100"/></svg>', 'span'), el('div', {}, el('b', { id: 'v-rescued' }), el('span', { id: 'l-rescued' }))));
    for (const [k, label, icon, bg, ink] of KPIS) { const i = art(Art.icon[icon], 'i', 'ki'); i.style.cssText = `background:${bg};color:${ink}`; box.append(el('div', { className: 'kpi', id: 'k-' + k }, i, el('div', {}, el('b', { id: 'v-' + k }), el('span', { textContent: label, id: 'l-' + k })))); }
  }
  const none = (id, v, f) => { if (v == null) { shown.delete(id); $(id).textContent = '–'; } else countTo($(id), id, v, f); };
  none('v-rescued', m.rescued_pct, v => Math.round(v * 10) / 10 + '%'); $('l-rescued').textContent = `Rescued, ${m.rescued} of ${m.contacted} contacted`;
  document.querySelector('.ring .val').style.strokeDashoffset = 100 - (m.rescued_pct || 0); document.querySelector('.ring .val').style.opacity = m.rescued_pct ? 1 : 0;
  none('v-contacted', m.contacted); none('v-replied', m.replied); none('v-resolved', m.resolved); none('v-person', m.needs_human); none('v-cost', m.cost_per_rescue_inr, v => '₹' + v.toFixed(2));
  $('v-time').textContent = mins == null ? '–' : mins >= 120 ? (mins / 60).toFixed(1) + ' h' : mins < 1 ? '< 1 min' : Math.round(mins) + ' min'; $('l-time').textContent = isExample() ? 'Time to resolve, live chats only' : 'Median time to resolve';
  $('navcount').textContent = m.needs_human; $('navcount').hidden = !m.needs_human; $('navcount').title = `${m.needs_human} chats need a person`;
  $('poll').textContent = isExample() ? '' : m.poll.last_poll_error ? 'TMS polling is failing, retrying' : `${inr(m.shipments)} NDRs loaded` + (m.pending_writes ? `, ${m.pending_writes} writes waiting` : '');
}
const NODES = { loaded: ['Failures loaded', 'map', '#6f7f78', 13, 50], contacted: ['Contacted', 'phone', '#ffffff2e', 36, 50, 'core'], replied: ['Replied', 'inbox', '#5b83d6', 59, 50], open: ['Waiting for a reply', 'wait', '#5b83d6', 47, 13, '', 'active'], stopped: ['Opted out', 'stop', '#6f7f78', 47, 88, '', 'opted_out'],
  rescued: ['Rescued', 'check', '#2f8f6b', 85, 13, '', 'resolved'], saving: ['Saving to the TMS', 'wait', '#a06cc8', 85, 38, '', 'saving'], attention: ['Needs a person', 'user', '#b86d15', 85, 63, '', 'handoff'], returned: ['Going back', 'back', '#c4554d', 85, 88, '', 'resolved'] };
const SMALL = { loaded: [20, 9], contacted: [30, 32], replied: [30, 56], open: [73, 9], stopped: [25, 88], rescued: [74, 34], saving: [73, 53], attention: [74, 72], returned: [76, 91] };
const EDGES = [['loaded', 'contacted'], ['contacted', 'replied'], ['contacted', 'open'], ['contacted', 'stopped'], ['replied', 'rescued'], ['replied', 'saving'], ['replied', 'attention'], ['replied', 'returned']];
let flowN = {};
for (const [k, [label, icon, color, x, y, cls, status]] of Object.entries(NODES)) { const i = art(Art.icon[icon]); i.style.background = color; const n = el('button', { className: 'node ' + (cls || ''), id: 'n-' + k, onclick: () => go('inbox', '', status || '') }, i, el('span', {}, el('b', { id: 'c-' + k, textContent: '0' }), el('small', { textContent: label }))); n.style.left = x + '%'; n.style.top = y + '%'; $('flow').append(n); }
function drawFlow(chats) {
  const m = metrics, saving = chats.filter(c => c.status === 'saving').length; flowN = { loaded: m.shipments, contacted: m.contacted, replied: m.replied, open: Math.max(0, (m.outcomes.open || 0) - saving), stopped: m.opted_out, rescued: m.rescued, saving, attention: m.needs_human, returned: m.outcomes.rto || 0 };
  for (const [k, v] of Object.entries(flowN)) countTo($('c-' + k), 'c-' + k, v);
}
(function net() {
  const cv = $('net'), c = cv.getContext('2d'), dots = []; let last = 0, carry = {};
  function frame(now) {
    requestAnimationFrame(frame); if (page !== 'tower' || document.hidden || now - last < 30) return; const dt = Math.min(.06, (now - last) / 1000); last = now;
    const w = cv.clientWidth, h = cv.clientHeight, d = Math.min(2, devicePixelRatio || 1), small = w < 560; if (!w) return; if (cv.width !== Math.round(w * d)) { cv.width = Math.round(w * d); cv.height = h * d; }
    const at = k => { const [x, y] = small ? SMALL[k] : [NODES[k][3], NODES[k][4]]; const n = $('n-' + k); if (n.style.left !== x + '%') { n.style.left = x + '%'; n.style.top = y + '%'; } return [x / 100 * w, y / 100 * h]; };
    c.setTransform(d, 0, 0, d, 0, 0); c.clearRect(0, 0, w, h); c.lineCap = 'round'; const still = document.body.classList.contains('still');
    EDGES.forEach(([a, b], i) => {
      const [x1, y1] = at(a), [x2, y2] = at(b), n = flowN[b] || 0, bend = small ? [x1, (y1 + y2) / 2, x2, (y1 + y2) / 2] : a === 'contacted' && b !== 'replied' ? [x1 + 10, y2, x1 + 20, y2] : [(x1 + x2) / 2, y1, (x1 + x2) / 2, y2], col = b === 'contacted' ? '#7fb79b' : b === 'replied' ? '#8fabe6' : NODES[b][2];
      c.beginPath(); c.moveTo(x1, y1); c.bezierCurveTo(...bend, x2, y2); c.strokeStyle = col; c.globalAlpha = n ? .28 : .12; c.lineWidth = n ? Math.min(20, 5 + Math.sqrt(b === 'contacted' ? m0() : n) * 2) : 3; c.stroke(); c.globalAlpha = 1;
      if (n && !still) { carry[i] = (carry[i] ?? .7) + dt * Math.min(1.8, .28 + Math.sqrt(n) * .15); if (carry[i] > 1) { carry[i] = 0; dots.push({ i, u: 0, col }); } }
      for (const p of dots) if (p.i === i) { p.u += dt / 2.3; const u = p.u, v = 1 - u, [bx1, by1, bx2, by2] = bend; city.parcel(c, v ** 3 * x1 + 3 * v * v * u * bx1 + 3 * v * u * u * bx2 + u ** 3 * x2, v ** 3 * y1 + 3 * v * v * u * by1 + 3 * v * u * u * by2 + u ** 3 * y2, .62, Math.sin(u * 12) * .2); }
    });
    for (let i = dots.length; i--;) if (dots[i].u >= 1) dots.splice(i, 1);
  }
  const m0 = () => metrics?.contacted || 0; requestAnimationFrame(frame);
})();
function drawReasons() {
  const rows = Object.entries(metrics.by_reason).sort((a, b) => b[1].contacted - a[1].contacted), max = Math.max(1, ...rows.map(r => r[1].contacted)), box = $('reasons');
  if (!rows.length) { box.replaceChildren(el('p', { className: 'small', textContent: 'No chats yet.' })); return; }
  if (box.dataset.k !== rows.map(r => r[0]).join()) { box.dataset.k = rows.map(r => r[0]).join(); box.replaceChildren(...rows.map(([k]) => el('button', { className: 'barrow', onclick: () => go('inbox', '', '', k) }, el('span', { textContent: REASON[k] || k }), el('b'), el('span', { className: 'bar' }, el('i', { className: 'won', style: 'width:0' }), el('i', { className: 'rest', style: 'width:0' }))))); }
  requestAnimationFrame(() => rows.forEach(([, v], i) => { const r = box.children[i], p = Math.round(100 * v.rescued / v.contacted); if (!r?.children[2]) return; r.title = `${v.rescued} of ${v.contacted} rescued. Click to see these chats.`; r.children[1].textContent = `${v.rescued} of ${v.contacted} (${p}%)`; r.querySelector('.won').style.width = 100 * v.rescued / max + '%'; r.querySelector('.rest').style.width = 100 * (v.contacted - v.rescued) / max + '%'; }));
}
function drawOutcomes(saving) {
  const o = metrics.outcomes, n = k => o[k] || 0, list = [['rescued', 'Rescued', RESCUES.reduce((a, k) => a + n(k), 0), RESCUES.filter(n).map(k => `${n(k)} ${{ reattempt: 're-attempt', address_update: 'address', prepaid: 'prepaid' }[k]}`).join(', ')], ['open', 'Open', Math.max(0, n('open') - saving)], ['attention', 'Needs a person', n('handoff') + n('no_reply')], ['saving', 'Saving to the TMS', saving], ['returned', 'Going back', n('rto')], ['stopped', 'Closed or opted out', n('opt_out') + n('close_politely')]];
  const total = list.reduce((a, x) => a + x[2], 0), box = $('outcomes'), C = 2 * Math.PI * 58; if (!total) { box.dataset.k = ''; box.replaceChildren(el('p', { className: 'small', textContent: 'No chats yet.' })); return; }
  if (box.dataset.k !== 'on') { box.dataset.k = 'on'; box.innerHTML = `<svg class="donut" viewBox="0 0 150 150" role="img" aria-label="Outcomes, listed beside the chart"><g transform="rotate(-90 75 75)">${list.map(([k]) => `<circle data-k="${k}" cx="75" cy="75" r="58" stroke="${K[k].color}" stroke-dasharray="0 ${C}"/>`).join('')}</g><text x="75" y="80" font-size="33" font-weight="800"></text><text x="75" y="97" font-size="13" fill="#5d6f67">contacted</text></svg><div class="dlegend"></div>`; }
  box.querySelector('text').textContent = total; let at = 0; const svg = box.querySelector('svg');
  requestAnimationFrame(() => list.forEach(([k, , v]) => { const s = svg.querySelector(`[data-k=${k}]`), len = v / total * C; s.style.strokeDasharray = `${Math.max(0, len - (v && v < total ? 2.5 : 0))} ${C}`; s.style.strokeDashoffset = -at; at += len; }));
  box.querySelector('.dlegend').replaceChildren(...list.map(([k, label, v, sub]) => { const i = el('i'); i.style.background = K[k].color; const pick = on => { svg.classList.toggle('pick', on); svg.querySelector(`[data-k=${k}]`).classList.toggle('on', on); }; return el('div', { onmouseenter: () => pick(true), onmouseleave: () => pick(false) }, i, el('span', { textContent: label }, sub ? el('small', { textContent: sub }) : ''), el('b', { textContent: v })); }));
}
function drawPatterns() {
  const box = $('patterns'); if (!pat) return box.replaceChildren(el('p', { textContent: 'Counting' }));
  box.replaceChildren(...(pat.groups.length ? pat.groups.slice(0, 3).map(g => el('div', { className: 'finding', textContent: `${g.name}: ${REASON[g.reason] || g.reason} is ${g.share}% of failures, against ${g.usual}% elsewhere` }, el('time', { textContent: `${g.count} of ${g.total} failures` }))) : [el('p', { className: 'small', style: 'margin:0 0 8px', textContent: 'No city, brand or pincode has an unusual mix of failures.' })]),
    pat.pincodes.length ? el('table', {}, el('tr', {}, ['Pincode', 'Failures', 'Most common'].map(x => el('th', { textContent: x }))), pat.pincodes.map(p => el('tr', {}, el('td', { textContent: p.pincode }), el('td', { textContent: p.total }), el('td', { textContent: REASON[p.top] || p.top })))) : '');
}
const loadPatterns = () => api('patterns').then(p => { pat = p; drawPatterns(); }).catch(() => {});
async function loadMetrics() { metrics = await api('metrics' + (isExample() ? '' : '?source=' + $('source').value)); drawNumbers(); }
async function loadTower() {
  const { conversations: all } = await api('conversations?limit=300' + (isExample() ? '' : '&source=' + $('source').value)), saving = all.filter(c => c.status === 'saving').length;
  drawFlow(all); drawReasons(); drawOutcomes(saving); drawPatterns();
  const won = city.set(all.map(c => ({ id: c.id, row: c, kind: kindOf(c), label: `${SRC[c.source]?.[0] || c.source}: ${c.name || c.awb}, ${REASON[c.reason] || c.reason}: ${tag(c).textContent.toLowerCase()}` })));
  if (won?.length && !document.hidden) Fx.from($('hero'), 70, 520);
  if (won?.length && !document.hidden) toast(won.length === 1 ? `${all.find(c => c.id === won[0]).name || 'A customer'} is rescued: ${tag(all.find(c => c.id === won[0])).textContent.toLowerCase()}` : `${won.length} more customers are rescued`);
  $('herostat').textContent = metrics.contacted ? `${metrics.rescued} of ${metrics.contacted} contacted customers rescued so far. Each pin is one of them. Pick a pin to read the chat.` : 'Pins appear here as soon as the first customers are contacted.';
  drawMix(all); const daily = document.body.classList.contains('daily'), need = all.filter(c => kindOf(c) === 'attention').slice(0, daily ? 12 : 4), key = JSON.stringify(need);
  if ($('queue').dataset.k !== key) { $('queue').dataset.k = key; $('queue').replaceChildren(...(need.length ? need.map(rowView) : [el('div', { className: 'empty' }, art(Art.scene.person, 'div'), el('b', { textContent: 'Nobody is waiting' }), el('p', { textContent: 'Chats that need a person show up here.' }))])); }
  const wait = all.filter(c => kindOf(c) === 'saving').slice(0, 8), wkey = JSON.stringify(wait); if (daily && $('saveq').dataset.k !== wkey) { $('saveq').dataset.k = wkey; $('saveq').replaceChildren(...(wait.length ? wait.map(rowView) : [el('div', { className: 'empty', textContent: 'No booking is waiting on the TMS.' })])); }
}

// Says which chats the numbers cover, and filters by them.
function drawMix(all) {
  const by = {}; for (const c of all) by[c.source] = (by[c.source] || 0) + 1; const kinds = Object.keys(SRC).filter(k => by[k]), on = $('source').value, key = JSON.stringify(by) + on; if ($('mix').dataset.k === key) return; $('mix').dataset.k = key;
  $('mixtext').textContent = !kinds.length ? 'No chats to count yet.' : on === 'example' ? 'These numbers come from recorded examples, not live chats.' : on ? `These numbers cover ${SRC[on][1].toLowerCase().replace('ndrs', 'NDRs')} only.` : kinds.length > 1 ? 'These numbers mix different kinds of chats. Pick one to see it alone.' : `These numbers cover ${SRC[kinds[0]][1].toLowerCase().replace('ndrs', 'NDRs')} only.`;
  $('mixchips').replaceChildren(...kinds.map(k => { const b = el('button', { className: 'src ' + k, title: SRC[k][2], onclick: () => setSource(on === k ? '' : k) }, `${SRC[k][1]} `, el('b', { textContent: by[k] + (all.length >= 300 ? '+' : '') })); b.setAttribute('aria-pressed', on === k); return b; }), on && on !== 'example' ? el('button', { className: 'plain', textContent: 'Show all', onclick: () => setSource('') }) : '');
}
// The daily view drops the pictures and shows the work queue first.
function dailyView(on, keep = true) { window.landTown?.(); document.body.classList.toggle('daily', on); $('v-daily').setAttribute('aria-pressed', on); $('v-town').setAttribute('aria-pressed', !on); if (keep) store.set('daily', on ? 1 : 0); $('queue').dataset.k = $('saveq').dataset.k = ''; if (page === 'tower') refresh(); }
$('v-daily').onclick = () => dailyView(true); $('v-town').onclick = () => dailyView(false);

// ---- rescue inbox

async function loadList() {
  const p = new URLSearchParams(); for (const k of ['q', 'status', 'reason', 'lang', 'brand', 'source']) if ($(k).value) p.set(k, $(k).value);
  const { conversations } = await api('conversations?' + p), key = JSON.stringify(conversations) + current; if ($('list').dataset.k === key) return; $('list').dataset.k = key;
  $('list').replaceChildren(...conversations.map(rowView)); if (!conversations.length) $('list').append(el('div', { className: 'empty', textContent: 'No chats match these filters.' }));
}
function story(e) {
  const d = JSON.parse(e.detail), a = ACT[d.action] || d.action, vals = d.date ? `${d.date}, ${d.slot}` : d.line1 ? `${d.line1}, ${d.landmark ? d.landmark + ', ' : ''}${d.city} ${d.pincode}` : '';
  return { ndr_received: `Delivery failed: ${d.remark}`, conversation_started: `Chat started in ${LANG[d.lang]}`,
    customer_confirmed: `Customer confirmed: ${(d.summary || []).join('; ')}`, write_requested: `Sending ${a} to TMS${vals ? ': ' + vals : ''}`, write_done: `TMS saved the ${a}${d.reconciled ? ' (checked after a lost response)' : ''}`,
    write_waiting: `TMS did not answer for the ${a}, will retry`, write_rejected: `TMS refused the ${a}: ${d.message}`, pincode_checked: `Pincode ${d.pincode} ${d.serviceable ? 'is served' : 'is not served'}`, pincode_check_failed: 'Pincode check did not answer',
    handed_to_desk: `Passed to desk: ${d.reason}`, closed_politely: 'Closed politely', reminder_sent: 'Reminder sent', voice_call_ringing: 'Calling the customer', voice_call_answered: 'Customer answered the call', voice_call_declined: 'Customer declined the call', voice_call_missed: 'Call not answered', voice_call_ended: 'Call ended', opted_out: 'Customer opted out', opted_out_elsewhere: 'Opted out in another chat, so this one stops too', message_blocked: 'Message not sent, customer opted out', not_contacted_opted_out: 'Not contacted, opted out earlier', human_took_over: 'Desk took over', handed_back_to_agent: 'Handed back to agent', desk_action: `Desk asked for ${a}`, understood: `Understood as: ${d.meaning}`, model_labelled: `Model read it as: ${(d.intent || '').replaceAll('_', ' ')}` }[e.kind] || e.kind;
}
const dayName = iso => new Date(iso + 'T12:00:00+05:30').toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short', timeZone: 'Asia/Kolkata' });
function journeyView(d) {
  const c = d.conversation, has = (k, f = () => true) => d.events.some(e => e.kind === k && f(JSON.parse(e.detail))), saved = has('write_done', x => x.action !== 'opt_out');
  const steps = [['Failed', 'alert', true], ['Contacted', 'phone', has('conversation_started')], ['Replied', 'inbox', !!c.first_reply_at], ['Agreed', 'check', has('customer_confirmed') || has('desk_action')], [c.status === 'saving' ? 'Still saving' : c.outcome === 'rto' ? 'Return saved' : 'Saved in TMS', 'trust', saved]];
  if (c.status === 'opted_out' || c.status === 'closed') steps.splice(saved ? 5 : 3, 2, [c.status === 'closed' ? 'Closed politely' : 'Opted out', 'stop', false, 'off']);
  else if (c.status === 'handoff' || c.mode === 'human') { if (!saved) steps.splice(steps.findIndex(s => !s[2]), 9); steps.push([c.mode === 'human' ? 'With desk' : 'Needs a person', 'user', false, 'now']); }
  const next = steps.findIndex(s => !s[2]);
  $('journey').replaceChildren(...steps.map(([label, icon, done, cls], i) => el('li', { className: done ? 'done' : cls || (i === next ? (c.status === 'saving' ? 'now save' : 'now') : '') }, art(Art.icon[icon]), label)));
}
function briefView(b) {
  if (!b) return ''; const got = [b.day && dayName(b.day), b.slot, b.address, b.note, b.alt_phone && 'other phone ' + b.alt_phone].filter(Boolean).join(', ');
  return el('div', { className: 'brief', id: 'brief' }, el('b', { textContent: 'For the desk: ' + (b.why || 'needs a person') }), el('div', { textContent: b.next }), b.saved.length ? el('p', { textContent: 'Already saved in the TMS: ' + b.saved.map(a => ACT[a] || a).join(', ') }) : '', got ? el('p', { textContent: 'Customer mentioned: ' + got }) : '', b.last ? el('blockquote', { textContent: b.last }) : '');
}
function linkView(l, s) {
  const n = l.one_step_total + l.two_steps_total; if (!n) return [];
  const id = r => r.conversation_id, row = r => el('li', {}, id(r) ? el('button', { textContent: `${r.name || r.awb}, ${r.brand}`, onclick: () => openChat(id(r)) }) : el('span', { textContent: `${r.name || r.awb}, ${r.brand}` }), el('time', { textContent: `${r.link === 'next pincode' ? r.pincode : r.link}, ${REASON[r.reason] || r.reason}` + (r.booked ? `, booked ${dayName(r.booked.split(' ')[0])} ${r.booked.split(' ')[1]}` : r.outcome ? `, ${(OUT[r.outcome] || r.outcome).toLowerCase()}` : '') }));
  return [el('h2', { textContent: 'Linked failed deliveries' }), el('div', { style: 'font-size:14px', textContent: `${l.one_step_total} in ${s.pincode}, ${l.two_steps_total} in the pincodes next to it.` }),
    ...l.runs.map(r => el('div', { style: 'font-size:14px;color:var(--accent);margin-top:4px', textContent: `${r.count} already booked nearby on ${dayName(r.date)}, ${r.slot}. The same run could cover this one.` })), el('ol', {}, [...l.one_step, ...l.two_steps].slice(0, 6).map(row))];
}
// One write, from the customer's yes to the TMS's answer. The server has already hidden the personal details.
const TRAIL = { stored: 'Stored here first, then sent', no_answer: 'No clear answer, so it stays queued', refused: 'The TMS refused it', confirmed: 'The TMS confirmed it' };
const FINAL = { done: ['Confirmed by the TMS', 'ok'], pending: ['Still being saved', 'wait'], rejected: ['Refused by the TMS', 'no'] };
function proofView(writes, check, note) {
  if (!writes.length) return el('div', { className: 'proof' }, el('h2', { textContent: 'Transaction inspector' }), el('p', { className: 'small', textContent: 'Nothing has been sent to the TMS for this chat. A write needs a clear yes first.' }));
  const verdicts = {}, record = el('pre', { hidden: true }), part = (title, ...kids) => el('section', {}, el('h3', { textContent: title }), ...kids);
  const cards = writes.map((w, i) => {
    const [label, cls] = FINAL[w.status], a = w.agreed, verdict = verdicts[w.id] = el('p', { textContent: w.status === 'done' ? 'The TMS answered yes to this request.' + (check ? ' Read the shipment back to check it independently.' : '') : 'Nothing to compare yet, because the TMS has not confirmed it.' });
    return el('details', { className: 'tx ' + cls, open: i === writes.length - 1 }, el('summary', {}, el('b', { textContent: ACT[w.action] || w.action }), el('span', { className: 'txs', textContent: label })),
      part(a?.by === 'desk' ? 'What the desk asked for' : 'What the customer agreed to', a?.plan?.length ? el('p', { textContent: a.plan.join('; ') }) : '', a?.words ? el('blockquote', { textContent: a.words }) : '', el('time', { textContent: a ? when(a.at) : 'Not recorded' })),
      part('Request sent, personal details hidden', el('pre', { textContent: JSON.stringify(JSON.parse(w.payload), null, 2) })),
      part('Write identifier', el('p', {}, el('code', { textContent: w.key + '…' })), el('p', { className: 'small', textContent: 'Every retry reuses this key, so the TMS can tell a repeat from a new request.' })),
      part(`History, ${w.tries} ${w.tries === 1 ? 'round' : 'rounds'} of sending`, el('ol', {}, w.trail.map(t => el('li', { className: t.step }, el('span', { textContent: TRAIL[t.step] + (t.read_back ? ', found by reading the shipment back' : '') + (t.note ? `: ${t.note}` : '') }), el('time', { textContent: when(t.at) })))), el('p', { className: 'small', textContent: 'One round can hold several quick tries.' })),
      part('Outcome', el('p', { className: 'out', textContent: label + (w.status === 'rejected' && w.error ? `: ${w.error}` : '') })), part('Check against the TMS record', verdict));
  });
  const btn = el('button', { textContent: 'Read the shipment back from the TMS', hidden: !check, onclick: async () => {
    btn.disabled = true; record.hidden = false; record.textContent = 'Asking the TMS';
    try { const r = await check(); record.textContent = JSON.stringify(r.record, null, 2); for (const [id, same] of Object.entries(r.matches)) { verdicts[id].textContent = same ? 'Match: the TMS record holds exactly this change.' : 'Different: the TMS record does not show this change now. Someone may have changed it since.'; verdicts[id].className = same ? 'match' : 'differ'; } }
    catch (x) { record.textContent = x.message; } btn.disabled = false; } });
  return el('div', { className: 'proof' }, el('h2', { textContent: 'Transaction inspector' }), ...cards, note ? el('p', { className: 'small', textContent: note }) : '', btn, record);
}
function priorityView(p) {
  const g = art(`<svg class="gauge" viewBox="0 0 100 78" aria-hidden="true"><path d="M16 66a40 40 0 1 1 68 0" stroke="#eee0c2"/><path class="val" d="M16 66a40 40 0 1 1 68 0" pathLength="100" stroke="#d98a2b" stroke-dasharray="100 200" stroke-dashoffset="100"/><text x="50" y="56">${Number(p.score)}</text></svg>`, 'span');
  requestAnimationFrame(() => requestAnimationFrame(() => g.querySelector('.val').style.strokeDashoffset = 100 - p.score));
  return el('div', { className: 'prio', id: 'prio' }, el('div', { className: 'topline' }, g, el('b', { textContent: `Rescue priority ${p.score} of 100` })),
    el('ol', {}, p.parts.map(x => { const u = el('u'); u.style.width = 100 * x.points / x.of + '%'; return el('li', { className: 'pts' }, el('i', {}, u), el('span', { textContent: `${x.points} of ${x.of}: ${x.why}` })); })), el('p', { className: 'small', style: 'margin-top:6px', textContent: 'These points are set by hand, not learned from data. They only decide the order: who is contacted first, and which quiet chats the desk sees first.' }));
}
function closeChat() { current = null; drawn = ''; for (const x of ['head', 'stream', 'reply', 'journey']) $(x).hidden = true; $('none').hidden = false; $('side').replaceChildren(el('div', { className: 'empty' }, el('p', { textContent: 'Shipment, priority and timeline show here.' }))); }
async function openChat(id, quiet) {
  if (page !== 'inbox' && !quiet) go('inbox', id);
  const d = await api('conversations/' + id).catch(x => { toast(x.message); throw x; }); if (quiet && current !== id) return; const c = d.conversation, s = d.shipment, same = current === id; current = id;
  const key = id + d.messages.length + d.events.length + c.mode + c.status; if (quiet && key === drawn) return; const before = same ? $('stream').querySelectorAll('.bubble').length : -1; drawn = key;
  document.querySelectorAll('#list .row').forEach(r => r.setAttribute('aria-current', 'false')); $('list').dataset.k = '';
  $('none').hidden = true; for (const x of ['head', 'stream', 'journey']) $(x).hidden = false;
  const human = c.mode === 'human', out = c.status === 'opted_out', ex = c.source === 'example'; $('reply').hidden = !human || out;
  const act = (label, path, cls) => el('button', { textContent: label, className: cls || '', id: 'act-' + path, onclick: async e => { e.target.disabled = true; try { await api(`conversations/${id}/${path}`, {}); await refresh(); } catch (x) { toast(x.message); } e.target.disabled = false; } });
  $('head').replaceChildren(face(s.name || s.awb), el('div', {}, el('b', { textContent: `${s.name}, ${s.brand}` }), el('small', { textContent: c.handoff_reason ? `Needs a person: ${c.handoff_reason}` : `${s.awb}, attempt ${s.attempt_no}` })), src(c.source), tag(c),
    c.status === 'active' && c.call === 'ringing' ? el('button', { className: 'main', id: 'act-answer', title: 'It rings for one minute', textContent: 'Ringing: answer as the customer', onclick: () => window.open('/chat/' + c.token, '_blank') }) : c.status === 'active' && !human && !ex ? act(({ reminder: 'Skip wait: send reminder', call: 'Skip wait: ring customer', desk: 'Skip wait: hand to desk' })[c.next_step], 'skip-wait') : '', out ? '' : human ? act('Hand back to agent', 'handback') : act('Take over', 'takeover', 'main'));
  journeyView(d);
  $('stream').replaceChildren(...d.messages.map((m, i) => { const b = el('div', { className: 'bubble ' + m.sender + (i >= before ? ' new' : ''), textContent: m.text }, el('time', { textContent: ({ agent: 'Agent', ops: 'Desk', customer: 'Customer' })[m.sender] + ', ' + when(m.created_at) })); if (before < 0) b.style.animationDelay = Math.min(i * 70, 700) + 'ms'; return b; })); $('stream').scrollTop = $('stream').scrollHeight;
  const send = async (action, payload, b) => { b.disabled = true; if (!ex) toast('Sending to the TMS'); try { const r = await api(`conversations/${id}/action`, { action, payload }); toast(r.result === 'pending' ? 'The TMS is slow. This will keep retrying.' : 'Saved in the TMS'); await refresh(); } catch (x) { toast(x.message); } b.disabled = false; };
  const days = [0, 1, 2, 3].map(n => new Date(Date.now() + n * 864e5)).map(x => ({ iso: x.toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' }), name: x.toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short', timeZone: 'Asia/Kolkata' }) })).filter(x => !x.name.startsWith('Sun'));
  const day = el('select', { ariaLabel: 'Day' }, days.map(x => el('option', { value: x.iso, textContent: x.name }))), slot = el('select', { ariaLabel: 'Slot' }, ['morning', 'afternoon', 'evening'].map(x => el('option', { value: x, textContent: x })));
  const f = (ph, v = '') => el('input', { placeholder: ph, ariaLabel: ph, value: v }), l1 = f('House number, street', s.line1), lm = f('Landmark', s.landmark), ct = f('City', s.city), pin = f('Pincode', s.pincode), has = a => d.writes.some(w => w.action === a && w.status !== 'rejected');
  const linked = el('div', { className: 'linked' }); api(`conversations/${id}/links`).then(l => linked.replaceChildren(...linkView(l, s))).catch(() => {});
  const mark = k => /done|confirmed|started/.test(k) ? 'key' : /desk|waiting|rejected|opted|declined|missed/.test(k) ? 'warn' : '';
  $('side').replaceChildren(...[briefView(c.brief), el('h2', { textContent: 'Shipment' }), el('dl', {}, [['Reason', REASON[s.reason] || s.reason], ['Courier said', s.remark], ['Item', `${s.item}, ₹${s.cod_amount}`], ['Phone', s.phone], ['Address', `${s.line1}, ${s.city} ${s.pincode}`], ['Language', LANG[c.lang]]].flatMap(([k, v]) => [el('dt', { textContent: k }), el('dd', { textContent: v })])),
    c.token ? el('p', { style: 'margin-top:10px' }, el('a', { href: '/chat/' + c.token, target: '_blank', textContent: 'Open the customer’s chat' })) : '',
    human && !out ? el('div', {}, el('h2', { textContent: 'Write to the TMS' }), el('div', { className: 'form' },
      has('reattempt') ? el('span', { textContent: d.writes.some(w => w.action === 'reattempt' && w.status === 'done') ? 'A re-attempt is already booked.' : 'A re-attempt is still being saved in the TMS.' }) : el('div', { className: 'form' }, el('div', { className: 'two f' }, day, slot), el('button', { textContent: 'Book re-attempt', onclick: e => send('reattempt', { date: day.value, slot: slot.value }, e.target) })),
      has('address') ? el('span', { textContent: d.writes.some(w => w.action === 'address' && w.status === 'done') ? 'The address is already updated.' : 'The new address is still being saved in the TMS.' }) : el('details', {}, el('summary', { textContent: 'Update address' }), el('div', { className: 'form' }, l1, lm, el('div', { className: 'two f' }, ct, pin), el('button', { textContent: 'Save address', onclick: e => send('address', { line1: l1.value, landmark: lm.value, city: ct.value, pincode: pin.value }, e.target) }))),
      el('div', { className: 'two f' }, el('button', { textContent: 'Switch to prepaid', disabled: has('prepaid'), onclick: e => send('prepaid', {}, e.target) }), el('button', { textContent: 'Return (RTO)', disabled: has('rto'), onclick: e => confirm('Send this parcel back to the brand?') && send('rto', {}, e.target) })))) : '',
    proofView(d.writes, ex ? null : () => live(`conversations/${id}/tms`), ex ? 'A recording, so there is no TMS record to read back.' : ''), el('h2', { textContent: 'Timeline' }), el('ol', { className: 'line' }, d.events.filter(e => !e.kind.startsWith('message_') || e.kind === 'message_blocked').map(e => el('li', { textContent: story(e), className: mark(e.kind) }, el('time', { textContent: when(e.created_at) })))),
    priorityView(d.priority), linked].filter(Boolean));
  if (!quiet) { $('side').scrollTop = 0; loadList().catch(() => {}); }
}
$('reply').onsubmit = async e => { e.preventDefault(); const t = $('text').value.trim(); if (!t) return; try { await api(`conversations/${current}/send`, { text: t }); $('text').value = ''; await refresh(); } catch (x) { toast(x.message); } };
$('demo').onclick = async () => { try { const r = await live('demo', {}); if (r.started) setSource(''); toast(r.started ? `${r.started} demo customers are chatting now` : 'A demo is already running, or no shipments are left'); setTimeout(refresh, 1500); } catch (x) { toast(x.message.includes('still loading') && isExample() ? 'The TMS sandbox has not given us shipments yet. Try the Agent playground instead.' : x.message); } };

// ---- pages

const PAGES = [...document.querySelectorAll('.page')].map(p => p.id.slice(2)), onPage = {};
function go(name, arg = '', status, reason) {
  if (status !== undefined || reason !== undefined) { for (const k of ['q', 'lang', 'brand']) $(k).value = ''; $('status').value = status || ''; $('reason').value = reason || ''; }
  const h = '#' + name + (arg ? '/' + arg : ''); if (location.hash !== h) location.hash = h; else route();
}
const FIRST = location.hash;
function route() {
  const [name, arg] = location.hash.slice(1).split('/'), want = PAGES.includes(name) ? name : 'tower'; if (name === 'tour') { history.replaceState(null, '', '#tower'); setTimeout(() => window.startTour?.(), 700); } if (name === 'story') { history.replaceState(null, '', '#tower'); setTimeout(() => window.playStory?.(), 300); }
  if (want !== page) { page = document.body.dataset.page = want; for (const p of PAGES) $('p-' + p).hidden = p !== want; document.querySelectorAll('nav a').forEach(a => a.dataset.page === want ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current')); $('title').textContent = $('p-' + want).dataset.title; document.title = $('title').textContent + ', Rescue Studio'; $('main').scrollTop = 0; scrollTo(0, 0); refresh(); }
  if (want === 'inbox' && arg && arg !== current) openChat(arg).catch(() => {}); onPage[want]?.(arg);
}
addEventListener('hashchange', route);
document.querySelectorAll('[data-go]').forEach(b => b.onclick = () => go(b.dataset.go, b.dataset.arg));
let typing; $('q').oninput = () => { clearTimeout(typing); typing = setTimeout(refresh, 250); };
for (const k of ['status', 'reason', 'lang', 'brand']) $(k).onchange = () => refresh();
$('source').onchange = () => setSource($('source').value);
async function refresh() {
  try { await pickSource(); await loadMetrics(); if (page === 'tower') await loadTower(); if (page === 'inbox') { await loadList(); if (current && document.activeElement?.closest?.('.side') == null) await openChat(current, true); } if (page === 'trust') onPage.trust(); }
  catch (x) { if (x.message !== 'Sign in first') toast('Could not refresh: ' + x.message); }
}
function motion(off) { document.body.classList.toggle('still', off); city.still = off; city.dirty = true; $('motion').setAttribute('aria-pressed', off); $('motion').title = off ? 'Start the animations' : 'Stop the animations'; $('motion').setAttribute('aria-label', $('motion').title); }
const store = { get: k => { try { return localStorage.getItem(k); } catch { return null; } }, set: (k, v) => { try { localStorage.setItem(k, v); } catch { /* private window */ } } };
$('motion').onclick = () => { const off = !document.body.classList.contains('still'); motion(off); store.set('still', off ? 1 : 0); };
matchMedia('(prefers-reduced-motion: reduce)').addEventListener('change', e => { if (!store.get('still')) motion(e.matches); });
motion(store.get('still') ? store.get('still') === '1' : matchMedia('(prefers-reduced-motion: reduce)').matches);
if (store.get('daily') === '1') dailyView(true, false);
live('brands').then(() => $('brand').append(...['Bewakoof', 'Bombay Shaving Co', 'boAt', 'Lenskart Lite', 'Mamaearth', 'Plum', 'Snitch', 'Sugar Cosmetics', 'The Souled Store', 'Wakefit'].map(x => el('option', { textContent: x, value: x })))).catch(() => {});
