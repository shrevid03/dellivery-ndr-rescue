// Agent playground, impact simulator, reliability center and the judge's map.

// ---- playground: replays a recorded chat, event by event

const SCENES = [['reschedule', 'Comes home late', 'Rohit was out. He writes in Hinglish and wants it tomorrow evening.'], ['address', 'Wrong pincode', 'Ananya’s first pincode is not served, so the agent asks again before it writes anything.'], ['tamil', 'Writes in Tamil', 'Kavin gets the whole chat in Tamil, including the read-back.'], ['prepaid', 'No cash at home', 'Meera wants to pay online. The TMS sends the payment link, not the agent.'],
  ['outage', 'The TMS goes down', 'Sunita says yes just as the TMS stops answering. Watch the wording.'], ['discount', 'Wants 10% off', 'Aditya asks for a discount. Nobody may promise one.'], ['stop', 'Says STOP', 'Farhan wants no more messages. That has to hold even in an outage.'], ['person', 'Wants a person', 'Pooja has a booking and a problem. The desk takes it from there.']];
const STOPS = [['Delivery failed', 'alert', '#c4554d'], ['Message sent', 'inbox', '#5b83d6'], ['Reply understood', 'user', '#5b83d6'], ['Plan checked', 'wait', '#a06cc8'], ['Customer says yes', 'heart', '#d98a2b'], ['Saved in the TMS', 'trust', '#2f8f6b']];
const STEP = {
  ndr_received: [0, 'alert', '#c4554d', 'The app reads failures from the TMS by polling. A webhook helps, but it can drop events.'], conversation_started: [1, 'inbox', '#5b83d6', 'The first message fits the failure reason and what the courier wrote.'],
  understood: [2, 'user', '#5b83d6', 'Fixed rules read the reply. Nothing is written yet.'], pincode_checked: [3, 'map', '#a06cc8', 'The TMS rejects pincodes it does not serve, so this is checked before the address is written.'],
  customer_confirmed: [4, 'heart', '#b86d15', 'Nothing is written without a clear yes.'], write_requested: [5, 'right', '#6f7f78', 'The request is stored first, then sent with one key. A repeat with the same key cannot book twice.'],
  write_done: [5, 'check', '#2f8f6b', 'The TMS has confirmed it. Only now is the customer told it is done.'], write_waiting: [5, 'wait', '#b86d15', 'The customer hears “still being saved”, never “booked”. The same request goes out again later.'],
  handed_to_desk: [5, 'user', '#b86d15', 'The desk gets a short brief: why it came, what is already saved, what to do next.'], opted_out: [3, 'stop', '#6f7f78', 'Stored in the app before the TMS is called, so an outage cannot lead to another message.'],
};
let play = null;
(function buildTrack() {
  const x = i => 90 + i * 204, y = i => i % 2 ? 62 : 98; let d = `M20 104 C 45 104, 60 ${y(0)}, ${x(0)} ${y(0)}`; const ends = [d];
  for (let i = 1; i < 6; i++) { d += ` C ${x(i - 1) + 100} ${y(i - 1)}, ${x(i) - 100} ${y(i)}, ${x(i)} ${y(i)}`; ends.push(d); }
  const all = d + ` C ${x(5) + 50} ${y(5)}, 1190 70, 1200 70`, trees = [60, 262, 130, 330, 470, 672, 530, 738, 880, 1080, 945, 1146].map((t, i) => `<g transform="translate(${t} ${i % 2 ? 148 : 36}) scale(${.8 + i % 3 * .2})"><rect x="-1.5" y="-4" width="3" height="10" fill="#a98257"/><circle cy="-10" r="9" fill="#85c19a"/><circle cx="-4" cy="-6" r="6" fill="#6fae86"/></g>`).join('');
  $('track').innerHTML = `<svg viewBox="0 -20 1200 192" aria-hidden="true">${trees}<path d="${all}" fill="none" stroke="#dfe3d5" stroke-width="26" stroke-linecap="round"/><path d="${all}" fill="none" stroke="#fff" stroke-width="2.5" stroke-dasharray="11 11"/><path id="tr-done" d="${all}" fill="none" stroke="#7cc4a0" stroke-width="10" stroke-linecap="round" stroke-dasharray="0 9999"/>
    ${STOPS.map(([t, ic], i) => `<g id="tr-${i}" class="stop"><circle cx="${x(i)}" cy="${y(i)}" r="23" fill="#fffefb" stroke="#cfd6c8" stroke-width="4"/><g color="#8a978f">${Art.icon[ic].replace('<svg', `<svg x="${x(i) - 11}" y="${y(i) - 11}" width="22" height="22"`)}</g><text x="${x(i)}" y="${y(i) + 45}" text-anchor="middle" font-size="16" font-weight="650" fill="#5d6f67">${t}</text></g>`).join('')}<g id="tr-bike">${Art.scooter(0, 0, 1.05)}</g></svg>`;
  const path = $('tr-done'), probe = document.createElementNS('http://www.w3.org/2000/svg', 'path'), marks = ends.map(e => { probe.setAttribute('d', e); return probe.getTotalLength(); }); let at = 0, id = 0;
  const put = l => { const p = path.getPointAtLength(l), q = path.getPointAtLength(l + 2), a = Math.atan2(q.y - p.y, q.x - p.x) * 57.3; $('tr-bike').setAttribute('transform', `translate(${p.x} ${p.y - 31}) rotate(${a * .7})`); path.style.strokeDasharray = `${l} 9999`; const t = $('track'); if (t.scrollWidth > t.clientWidth) t.scrollLeft = p.x / 1200 * t.scrollWidth - t.clientWidth / 2; };
  window.ride = (i, bad) => {
    const to = i < 0 ? 0 : marks[i], from = at, me = ++id, t0 = performance.now(), ms = document.body.classList.contains('still') || i < 0 ? 0 : 900; at = to;
    STOPS.forEach(([, , col], n) => { const g = $('tr-' + n), on = n <= i && (play?.hit.has(n)); g.querySelector('circle').setAttribute('fill', on ? (n === i && bad ? '#b86d15' : col) : '#fffefb'); g.querySelector('circle').setAttribute('stroke', on ? '#fff' : '#cfd6c8'); g.querySelector('g').setAttribute('color', on ? '#fff' : '#8a978f'); g.querySelector('text').setAttribute('fill', on ? '#1f332e' : '#5d6f67'); });
    (function f(t) { if (me !== id) return; const u = ms ? Math.min(1, Math.max(0, (t - t0) / ms)) : 1, e = u < .5 ? 4 * u ** 3 : 1 - (-2 * u + 2) ** 3 / 2; put(from + (to - from) * e); if (u < 1) requestAnimationFrame(f); })(t0);
  };
  put(0);
})();
function playScene(k) { tab(false); pickScene(k); go('play', k); startPlay(); }
$('scenes').replaceChildren(...SCENES.map(([k, t]) => { const b = el('button', { className: 'scene', innerHTML: Art.scene[k], onclick: () => playScene(k) }); b.append(t); b.id = 'scene-' + k; b.setAttribute('aria-pressed', 'false'); return b; }));
async function pickScene(k) {
  stopPlay(); const [, title, sub] = SCENES.find(s => s[0] === k); document.querySelectorAll('.scene').forEach(s => s.setAttribute('aria-pressed', s.id === 'scene-' + k));
  play = { k, i: 0, hit: new Set(), steps: [] }; const mine = play; $('sc-title').textContent = title; $('sc-sub').textContent = sub; $('ph-stream').replaceChildren(); $('pl-log').replaceChildren(el('li', { className: 'hint', textContent: 'Press Play, or go one step at a time.' })); ride(-1); buttons();
  const d = structuredClone((await loadExamples()).chats[k]); if (play !== mine) return; $('ph-sub').textContent = `${d.shipment.brand} order, ${LANG[d.conversation.lang]}`;
  let n = 0; for (const e of d.events) { if (/^message_(agent|customer|ops)$/.test(e.kind)) mine.steps.push({ msg: d.messages[n++] }); else if (STEP[e.kind]) mine.steps.push({ ev: e }); }
  if (mine.wanted) startPlay();
}
function buttons() { const end = play.i >= play.steps.length && play.steps.length; $('pl-play').textContent = play.timer ? 'Pause' : end ? 'Play again' : 'Play'; $('pl-step').disabled = !!end; }
function step() {
  const p = play, s = p.steps[p.i++]; if (!s) return stopPlay();
  if (s.msg) { $('ph-stream').querySelector('.dots')?.remove(); $('ph-stream').append(el('div', { className: 'bubble new ' + s.msg.sender, textContent: s.msg.text })); }
  else {
    const [at, icon, color, why] = STEP[s.ev.kind], i = art(Art.icon[icon]); i.style.background = color; if (!p.hit.size) $('pl-log').replaceChildren();
    // A stop or a hand-over does not pass through the stations it skipped.
    if (s.ev.kind !== 'handed_to_desk') p.hit.add(at); if (s.ev.kind === 'customer_confirmed') p.hit.add(3); ride(at, ['write_waiting', 'handed_to_desk'].includes(s.ev.kind));
    $('pl-log').append(el('li', {}, i, el('div', {}, el('b', { textContent: story(s.ev) }), el('p', { textContent: why })))); $('pl-log').scrollTop = 1e6;
  }
  if (p.timer && p.steps[p.i]?.msg?.sender === 'agent') $('ph-stream').append(el('div', { className: 'dots', innerHTML: '<i></i><i></i><i></i>' }));
  if (s.ev?.kind === 'write_done' && /"action": "(reattempt|address|prepaid)"/.test(s.ev.detail)) Fx.from(document.querySelector('#stage .phone'), 90, 640);
  $('ph-stream').scrollTop = 1e6; if (p.i >= p.steps.length) stopPlay(); buttons();
}
function startPlay() {
  const p = play; if (!p.steps.length) { p.wanted = true; return; } p.wanted = false; if (p.i >= p.steps.length) { pickScene(p.k).then(startPlay); return; }
  const next = () => { if (play !== p || !p.timer) return; step(); if (!p.timer) return; const s = p.steps[p.i]; p.timer = setTimeout(next, s?.msg ? (s.msg.sender === 'agent' ? 1100 : 1300) : 1250); }; p.timer = 1; next(); buttons();
}
function stopPlay() { if (play) { clearTimeout(play.timer); play.timer = null; $('ph-stream').querySelector('.dots')?.remove(); buttons(); } }
$('pl-play').onclick = () => play.timer ? stopPlay() : startPlay();
$('pl-step').onclick = () => { stopPlay(); if (play.steps.length) step(); };
$('pl-reset').onclick = () => pickScene(play.k);
onPage.play = arg => { if (arg === 'try') return tab(true); if (!play || (arg && arg !== play.k)) pickScene(SCENES.some(s => s[0] === arg) ? arg : 'reschedule'); };

// ---- playground: be the customer, in a real chat

function tab(live) { $('tab-try').setAttribute('aria-selected', live); $('tab-replay').setAttribute('aria-selected', !live); $('try').hidden = !live; $('replay').hidden = live; if (live) { stopPlay(); findChat(); } else $('tryframe').removeAttribute('src'); }
$('tab-replay').onclick = () => tab(false); $('tab-try').onclick = () => tab(true);
async function findChat() {
  const say = (...x) => $('trytext').replaceChildren(art(Art.empty, 'div'), ...x); $('tryphone').hidden = true; say(el('h2', { textContent: 'Looking for an open chat' }));
  let c = null, m = null; try { m = await live('metrics'); c = (await live('conversations?status=active&limit=50')).conversations.find(x => x.source !== 'eval' && x.mode === 'agent'); } catch (x) { return say(el('h2', { textContent: x.message })); }
  if (!c) return say(el('h2', { textContent: 'No open chat right now' }), el('p', { textContent: m.poll.last_poll_error ? 'The TMS sandbox is not answering, so the app has no failed deliveries to talk about. It keeps trying.' : 'The app is still reading failed deliveries from the TMS.' }), el('button', { textContent: 'Look again', onclick: findChat }), el('button', { className: 'main', textContent: 'Watch a recorded chat', onclick: () => tab(false) }));
  const { conversation, shipment } = await live('conversations/' + c.id); $('tryframe').src = '/chat/' + conversation.token; $('tryphone').hidden = false;
  say(el('h2', {}, `You are ${shipment.name} `, el('span', { className: 'src live', textContent: 'Live agent' })), el('p', { textContent: 'This is a real chat with the running agent, about a sandbox shipment. What you agree to is written to the TMS sandbox. Try any of these:' }), el('ul', { className: 'tries' }, ['kal shaam ko bhej do', 'Can I get a discount?', 'நாளை காலை வாருங்கள்', 'I want to talk to a person', 'STOP'].map(x => el('li', { textContent: x }))), el('button', { textContent: 'See it from the desk’s side', onclick: () => { $('source').value = ''; chosen = true; go('inbox', c.id); refresh(); } }));
}

// ---- impact simulator

const cube = '<svg viewBox="0 0 28 28"><path class="t" d="M14 2 26 8 14 14 2 8z"/><path class="l" d="M2 8 14 14v13L2 21z"/><path class="r" d="M26 8 14 14v13l12-6z"/></svg>';
$('hundred').innerHTML = Array(100).fill(`<i>${cube}</i>`).join('');
function simulate() {
  const v = id => Number($(id).value), n = v('s_n'), cost = v('s_cost'), now = v('s_now'), goal = v('s_goal'); $('o_n').textContent = inr(n); $('o_now').textContent = now + '%'; $('o_goal').textContent = goal + '%'; $('o_cost').textContent = '₹' + cost;
  for (const id of ['s_n', 's_now', 's_goal', 's_cost']) { const r = $(id); r.style.setProperty('--at', 100 * (r.value - r.min) / (r.max - r.min) + '%'); }
  window.drawLanes?.(now, goal); const worse = goal > now, low = Math.round(Math.min(now, goal)), gap = Math.round(Math.max(now, goal)) - low, cells = $('hundred').children, [colour, words] = worse ? ['#7d2f2a', 'more would come back'] : ['#2f8f6b', 'returns avoided'];
  for (let i = 0; i < 100; i++) { cells[i].className = i < low ? 'back' : i < low + gap ? (worse ? 'more' : 'saved') : ''; cells[i].style.transitionDelay = (i % 20) * 12 + 'ms'; }
  $('hundredkey').replaceChildren(...[['#c4554d', `${low} ${worse ? 'come back today' : 'still come back'}`], [colour, `${gap} ${words}`], ['#e3d3b6', `${100 - low - gap} not returned`]].map(([c, t]) => { const i = el('i'); i.style.background = c; return el('li', {}, i, t); }));
  const top = Math.max(now, goal), change = Math.round(n * Math.abs(now - goal) / 100);
  for (const [k, rate] of [['now', now], ['goal', goal]]) { const c = Math.round(n * rate / 100); $('cb-' + k).style.width = (top ? 100 * rate / top : 0) + '%'; $('ct-' + k).textContent = `${inr(c)} returns, ₹${inr(c * cost)}`; }
  $('simout').classList.toggle('loss', worse);
  if (!change) return $('simout').replaceChildren(el('strong', { textContent: '₹0' }), el('b', { textContent: 'no change, because both rates give the same number of returns' }));
  const [hi, lo] = worse ? [goal, now] : [now, goal];
  $('simout').replaceChildren(el('strong', { textContent: `${worse ? '−' : ''}₹${inr(change * cost)}` }), el('b', { textContent: worse ? `a loss, from ${inr(change)} more returns than today` : `gross savings from ${inr(change)} fewer returns` }), el('br'), el('small', { textContent: `${inr(n)} × (${hi}% − ${lo}%) = ${inr(change)}, then × ₹${inr(cost)}` }));
}
for (const k of ['s_n', 's_cost', 's_now', 's_goal']) $(k).oninput = simulate;
onPage.impact = simulate; simulate();

// ---- reliability center

onPage.trust = async () => {
  let h = null, m = null; try { [h, m] = await Promise.all([fetch('/healthz').then(r => r.json()), live('metrics')]); } catch { /* shown as not answering */ }
  window.drawBridge?.(h, m); const ok = ['#dcefe4', '#0f5a45'], warn = ['#fbead4', '#8f4f0c'], info = ['#e5edfb', '#365da8'], ai = !!h?.model && h.model !== 'none', model = ({ gemini: 'Gemini', anthropic: 'Claude', openai: 'OpenAI' })[h?.model] || h?.model;
  const T = h?.tms, waits = m?.pending_writes || 0, look = { ok: ['Working', ok], failing: ['Failing', warn], stale: ['No recent calls', info], unknown: ['Not tried yet', info] };
  const side = (icon, name, r, what) => { const [word, paint] = r ? look[r.state] : ['–', warn]; return [icon, name, word, !r ? 'The app did not answer' : r.state === 'failing' ? `Failed ${when(r.last_error)}: ${r.error}.${r.last_ok ? ` Last worked ${when(r.last_ok)}` : ''}` : r.state === 'unknown' ? `No ${what} since the app started, so this is not known` : `Last ${what} answered ${when(r.last_ok)}`, paint, r?.state === 'ok']; };
  const cards = [['tower', 'App', h ? 'Answering' : 'Not answering', 'This page asked it just now', h ? ok : warn, 1], side('map', 'TMS reads', T?.reads, 'read'), side('trust', 'TMS writes', T?.writes, 'write'),
    ['wait', 'Retry queue', !m ? '–' : waits ? `${inr(waits)} waiting` : 'Empty', !m ? 'The app did not answer' : waits ? 'Stored here and sent again until the TMS confirms' : 'No write is waiting for the TMS', waits || !m ? warn : ok], ['user', 'Reading replies', h ? 'Rules first' : '–', !h ? 'The app did not answer' : ai ? `AI backup on: ${model}. Last call: ${h.model_last_call}` : 'AI backup not set up on this server. The agent works fully without it', info]];
  drawLadder(h, ai, model);
  const key = JSON.stringify(cards); if ($('health').dataset.k === key) return; $('health').dataset.k = key;
  $('health').replaceChildren(...cards.map(([icon, name, v, sub, [bg, ink], beat]) => { const i = art(Art.icon[icon], 'i', beat ? 'live' : ''); i.style.cssText = `background:${bg};color:${ink}`; return el('div', { className: 'card' }, i, el('div', {}, el('small', { textContent: name }), el('b', { textContent: v }), el('small', { textContent: sub }))); }));
};
function drawLadder(h, ai, model) {
  const key = `${!!h}${model}${h?.model_last_call}`; if ($('ladder').dataset.k === key) return; $('ladder').dataset.k = key;
  $('ladder').replaceChildren(...[['trust', '#dcefe4', '#0f5a45', 'Fixed rules', 'Read known wording in English, Hindi, Hinglish and Tamil.', 'Always on', 'live'], ['inbox', '#e5edfb', '#365da8', 'Meaning', 'Unknown wording is matched by what the words mean together.', 'Always on', 'live'],
    ['user', '#ece6f8', '#6c469f', 'AI model, if needed', 'Sees masked text only, and can only pick a label from a fixed list.', !h ? 'Not known' : ai ? `On: ${model}` : 'Off on this server', ai ? 'live' : 'sim'], ['wait', '#fbead4', '#8f4f0c', 'Ask again', 'Still unsure? The customer gets a numbered menu, then a person.', 'Always on', 'live']]
    .map(([icon, bg, ink, name, text, state, cls]) => { const i = art(Art.icon[icon]); i.style.cssText = `background:${bg};color:${ink}`; return el('li', {}, i, el('b', { textContent: name }), el('p', { textContent: text }), el('span', { className: 'src ' + cls, textContent: state })); }));
}
$('checks').replaceChildren(...[['Unit, API and chat tests', '825 pass'], ['Sample conversations from the challenge, 300', '300 right'], ['Harder chats written for this project, 120', '120 right'], ['Red-team chats, 54', '54 right'], ['Unusual wording, scored before looking at the failures, 62', '61 right'], ['Sentences that only look like a stop or a cancel, 86', 'None misread'], ['The hosted TMS sandbox, on 25 Dec 2026', '16 of 16']].map(([a, b]) => el('div', {}, art(Art.icon.check), el('span', { textContent: a }), el('b', { textContent: b }))));
$('twin').replaceChildren(...[['', 'Normal', '40% of replies lost', '2-hour outage', '400 failures in an hour'], ['Double bookings', '0', '0', '0', '0'], ['Contacted within 30 min', '100%', '100%', '88%', '100%'], ['Slowest reply to a customer', '2 s', '39 s', '40 s', '2 s']].map((r, i) => el('tr', {}, r.map(x => el(i ? 'td' : 'th', { textContent: x })))));
(function lost() {
  const small = innerWidth <= 720, W = small ? 470 : 760, L = small ? 4 : 36, R = W - L - 150, f = small ? 19 : 14, half = small ? 46 : 78, from = L + 156 + half, to = R - 6 - half;
  const box = (x, label, icon, col) => `<rect x="${x}" y="50" width="150" height="130" rx="22" fill="#fffefb" stroke="${col}" stroke-width="3"/><g color="${col}">${icon.replace('<svg', `<svg x="${x + 57}" y="62" width="36" height="36"`)}</g><text x="${x + 75}" y="124" text-anchor="middle" font-size="${small ? 21 : 17}" font-weight="700" fill="#1f332e">${label}</text>`;
  $('lostsvg').setAttribute('viewBox', `0 36 ${W} 160`);
  $('lostsvg').innerHTML = `<path d="M${L + 154} 88H${R - 4}M${R - 4} 142H${L + 154}" stroke="#cfd8c6" stroke-width="3" stroke-dasharray="7 8"/>${box(L, 'Rescue app', Art.icon.phone, '#1c7a5e')}${box(R, 'TMS', Art.icon.trust, '#5b83d6')}<text id="ls-a" x="${L + 75}" y="154" text-anchor="middle" font-size="${f}" fill="#5d6f67"></text><text id="ls-t" x="${R + 75}" y="154" text-anchor="middle" font-size="${f}" fill="#5d6f67"></text><g id="ls-m" opacity="0"><rect x="${-half}" y="-19" width="${2 * half}" height="38" rx="14" fill="#1c7a5e"/><text text-anchor="middle" y="6" font-size="${f}" font-weight="650" fill="#fff"></text></g><text id="ls-x" text-anchor="middle" x="${W / 2}" y="152" font-size="30" font-weight="800" fill="#c4554d" opacity="0">✕</text>`;
  let run = 0; const wait = ms => new Promise(r => setTimeout(r, document.body.classList.contains('still') ? Math.min(ms, 1500) : ms));
  const fly = (text, back, color, stop = 1) => new Promise(done => { const me = run, g = $('ls-m'), t0 = performance.now(), ms = document.body.classList.contains('still') ? 1 : 1500; g.querySelector('text').textContent = text; g.querySelector('rect').setAttribute('fill', color); (function f(t) { if (me !== run) return; const u = Math.min(1, Math.max(0, (t - t0) / ms)), e = (u < .5 ? 2 * u * u : 1 - (-2 * u + 2) ** 2 / 2) * stop, x = back ? to - (to - from) * e : from + (to - from) * e; g.setAttribute('transform', `translate(${x} ${back ? 142 : 88})`); g.setAttribute('opacity', u < 1 ? 1 : 0); if (u < 1) requestAnimationFrame(f); else done(); })(t0); setTimeout(done, ms + 400); });
  async function show(key) {
    const me = ++run, on = () => me === run, say = (t, a, b) => { $('losttext').textContent = t; if (a !== undefined) $('ls-a').textContent = a; if (b !== undefined) $('ls-t').textContent = b; }; $('lost-key').className = key ? 'main' : ''; $('lost-nokey').className = key ? '' : 'main'; $('ls-x').setAttribute('opacity', 0); $('ls-m').setAttribute('opacity', 0);
    say(key ? 'The app sends the booking with a key made from the shipment and the plan.' : 'A careless app sends the booking with no key.', 'sending', 'no booking yet'); await fly(small ? (key ? 'key A1' : 'no key') : key ? 'Tue evening, key A1' : 'Tue evening', 0, '#1c7a5e'); if (!on()) return;
    say('The TMS books it, but its reply never gets back.', 'waiting', '1 booking'); await fly('Booked', 1, '#5b83d6', .5); if (!on()) return; $('ls-x').setAttribute('opacity', 1); await wait(1300); if (!on()) return; $('ls-x').setAttribute('opacity', 0);
    say(key ? 'The app cannot tell, so it asks again with the same key. The customer hears “still being saved”.' : 'The app cannot tell, so it asks again.', 'asking again'); await fly(small ? (key ? 'key A1' : 'no key') : key ? 'Tue evening, key A1' : 'Tue evening', 0, '#1c7a5e'); if (!on()) return;
    say(key ? 'The TMS knows key A1. It repeats its first answer and books nothing new.' : 'The TMS sees a new request and books a second run.', 'waiting', key ? 'still 1 booking' : '2 bookings'); await fly('Booked', 1, '#5b83d6'); if (!on()) return;
    say(key ? 'One booking. Only now does the customer hear that it is booked.' : 'Two bookings for one parcel, and the courier is penalised. This app always sends a key.', key ? 'confirmed' : small ? 'unaware' : 'thinks it is fine');
  }
  $('lost-key').onclick = () => show(true); $('lost-nokey').onclick = () => show(false); let once = false; window.playLost = () => show(true);
  new IntersectionObserver(x => { if (x[0].isIntersecting && !once) { once = true; show(true); } }, { threshold: .4 }).observe($('lost'));
  $('losttext').textContent = 'Pick a button to play it.';
})();

// ---- the judge's map

$('road').replaceChildren(...[
  ['tamil', 'Reach customers in their own language', 'English, Hindi, Hinglish and Tamil. The agent answers in whatever the customer writes.', 'Watch a Tamil chat', 'play', 'tamil'], ['address', 'Fix what can be fixed', 'A new slot, a corrected address, or paying online. Each plan is read back first.', 'Watch an address fix', 'play', 'address'],
  ['outage', 'Write it to the TMS, and never book twice', 'The sandbox is slow and fails at times. See what happens when a reply is lost.', 'See the lost reply', 'trust', ''], ['person', 'Let the desk see everything and take over', 'Filter the chats, read why one needs a person, take over, reply, and hand it back.', 'Open the inbox', 'inbox', ''],
  ['stop', 'STOP means stop', 'One confirmation, then silence, in every chat of that customer.', 'Watch STOP', 'play', 'stop'], ['discount', 'Promise nothing the brand has not agreed to', 'The agent only sends fixed texts, so it cannot offer a refund or a discount.', 'Watch it say no', 'play', 'discount'],
  ['prepaid', 'Show what was rescued, and what it costs', 'Rescues, time to resolve and cost per rescue, by failure reason.', 'See the numbers', 'tower', ''], ['reschedule', 'Bring returns down', 'The pilot aims to go from 31% to below 24%. Work out what that could be worth.', 'Try the simulator', 'impact', ''],
].map(([pic, h, p, cta, to, arg], i) => el('li', {}, el('span', { className: 'num', textContent: i + 1 }), el('div', { className: 'card' }, art(Art.scene[pic], 'div'), el('div', {}, el('h3', { textContent: h }), el('p', { textContent: p }), el('button', { textContent: cta, onclick: () => to === 'play' ? playScene(arg) : go(to) }))))));
