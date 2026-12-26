// The moving pictures on the plainer pages: the bridge to the TMS, the two roads, the town's weather and the scooters.

// ---- town: weather buttons

document.querySelectorAll('[data-sky]').forEach(b => { b.setAttribute('aria-pressed', 'false'); b.onclick = () => { const on = b.getAttribute('aria-pressed') !== 'true'; document.querySelectorAll('[data-sky]').forEach(x => x.setAttribute('aria-pressed', x === b && on)); city.sky(on ? b.dataset.sky : null); }; });

// ---- town: the camera. "Fly over" visits the pins one by one and shows the chat behind each.

(() => {
  let at = -1, timer = 0; const hero = $('hero'), home = { x: 0, y: 0, z: 1, f: 0 }, flying = () => at >= 0;
  city.onCamera = moved => { $('recentre').hidden = !moved || flying(); }; city.onDrag = () => { if (flying()) hold(); };
  const hold = () => { clearTimeout(timer); timer = 0; };
  function visit(i) {
    const pins = city.pins; if (!pins.length) return land(); at = (i + pins.length) % pins.length; const p = pins[at], c = p.chat.row; city.star = p.chat.id; city.goTo({ x: p.h.x + .5, y: p.h.y + .5, z: innerWidth <= 720 ? 1.7 : 2.1, f: 1 });
    const card = $('citycard'), line = el('p', { className: 'bubble ' + (c.last_sender || 'agent'), textContent: (c.last_text || '').replace(/\n+/g, ' ') });
    card.replaceChildren(el('div', { className: 'who' }, face(c.name || c.awb, c.priority), el('div', {}, el('b', { textContent: c.name || c.awb }), el('small', { textContent: `${c.brand}, ${LANG[c.lang]}` })), tag(c)), el('p', { className: 'why' }, src(c.source), ` Delivery failed: ${(REASON[c.reason] || c.reason).toLowerCase()}`), line, el('small', { textContent: 'The town is drawn. This is not the customer’s real location.' }),
      el('div', { className: 'steps' }, el('button', { innerHTML: Art.icon.left, ariaLabel: 'Previous customer', onclick: () => { hold(); visit(at - 1); } }), el('button', { innerHTML: Art.icon.right, ariaLabel: 'Next customer', onclick: () => { hold(); visit(at + 1); } }), el('button', { className: 'main', textContent: 'Read the chat', onclick: () => { land(); openChat(c.id); } }), el('button', { textContent: 'Land', onclick: land })));
    card.hidden = false; card.getAnimations().forEach(a => a.cancel()); if (!Fx.off()) card.animate([{ opacity: 0, transform: 'translateY(18px) scale(.94)' }, { opacity: 1, transform: 'none' }], { duration: 420, delay: 850, easing: 'cubic-bezier(.3,1.5,.5,1)', fill: 'backwards' });
    clearTimeout(timer); timer = Fx.off() ? 0 : setTimeout(() => flying() && page === 'tower' ? visit(at + 1) : 0, 6400);
  }
  function land() { hold(); at = -1; city.star = null; hero.classList.remove('flying'); $('citycard').hidden = true; $('flybtn').querySelector('span').textContent = 'Fly over'; city.goTo(home); }
  $('flybtn').onclick = () => { if (flying()) return land(); if (!city.pins.length) return toast('There are no chats to visit yet'); hero.classList.add('flying'); $('flybtn').querySelector('span').textContent = 'Land'; visit(0); };
  $('zoomin').onclick = () => { hold(); city.goTo({ z: city.cam.z * 1.4 }, 420); }; $('zoomout').onclick = () => { hold(); city.goTo({ z: city.cam.z / 1.4 }, 420); }; $('recentre').onclick = () => city.goTo(home, 900);
  $('fullbtn').hidden = !hero.requestFullscreen; $('fullbtn').onclick = () => document.fullscreenElement ? document.exitFullscreen() : hero.requestFullscreen().catch(() => {}); addEventListener('hashchange', () => { if (flying() && page !== 'tower') land(); }); window.landTown = () => flying() && land();
})();

// ---- reliability: the bridge is down when the TMS answers, and up when it does not

(() => {
  const waves = y => `<path d="M-120 ${y}${'q30-12 60 0t60 0'.repeat(13)}" fill="none" stroke="#fff" stroke-width="4" stroke-linecap="round" opacity=".5"/>`, tree = (x, s, c) => `<g transform="translate(${x} 200) scale(${s})"><path d="M0 0v-26" stroke="#9a744d" stroke-width="6"/><circle cy="-44" r="24" fill="${c}"/><circle cx="-13" cy="-32" r="15" fill="${c}"/><circle cx="14" cy="-31" r="14" fill="${c}"/></g>`;
  const cloud = (x, y, s, f) => `<g transform="translate(${x} ${y}) scale(${s})" fill="${f}"><ellipse rx="46" ry="19"/><ellipse cx="34" cy="-14" rx="34" ry="25"/><ellipse cx="70" rx="40" ry="17"/></g>`;
  const leaf = `<rect x="0" y="-7" width="132" height="14" rx="4" fill="#d98a2b"/><path d="M4 7 26 26 48 7 70 26 92 7 114 22 128 7" fill="none" stroke="#b86d15" stroke-width="5" stroke-linejoin="round"/>`;
  $('bridgepic').innerHTML = `<svg viewBox="0 0 1200 300" preserveAspectRatio="xMidYMid slice" role="img" aria-label="A drawbridge between the rescue app and the TMS. It is down when the TMS answers and up when it does not.">
    <defs><linearGradient id="bsky" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#cfe6f3"/><stop offset="1" stop-color="#f7f1dc"/></linearGradient><linearGradient id="bdark" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#56688a"/><stop offset="1" stop-color="#aab6c4"/></linearGradient></defs>
    <rect width="1200" height="300" fill="url(#bsky)"/><g class="b-sun"><circle cx="600" cy="74" r="58" fill="#ffd27a" opacity=".3"/><circle cx="600" cy="74" r="34" fill="#ffd27a"/></g><g class="b-fair">${cloud(200, 60, 1, '#fff')}${cloud(880, 50, 1.1, '#fff')}</g><path d="M0 170q150-60 300 0t300 0 300 0 300 0v60H0z" fill="#cfe0b4"/>
    <rect class="b-dark" width="1200" height="300" fill="url(#bdark)"/><g class="b-storm">${cloud(500, 58, 1.5, '#42536f')}${cloud(700, 44, 1.6, '#4a5c7b')}${cloud(880, 64, 1.2, '#42536f')}<path class="bolt" d="M706 74 682 128h22l-14 48 46-66h-25l18-36z" fill="#ffe08a"/></g>
    <rect y="214" width="1200" height="90" fill="#8fbfe0"/><g class="b-wave">${waves(238)}</g><g class="b-wave two">${waves(268)}</g><g class="b-boat"><path d="M-34 0h68l-12 18h-44z" fill="#c4554d"/><path d="M0-4v-44l28 40z" fill="#fffefb"/><path d="M-4-4v-36l-20 32z" fill="#fbead4"/></g>
    <path d="M0 200h470v100H0zM730 200h470v100H730z" fill="#a9c58f"/><path d="M0 200h470v14H0zM730 200h470v14H730z" fill="#c9cfca"/><path d="M470 200v100h-22V214zM730 200v100h22V214z" fill="#8a7f6b"/>${tree(30, 1.2, '#85c19a')}${tree(150, .9, '#6fae86')}${tree(1165, 1.2, '#6fae86')}${tree(1040, .9, '#85c19a')}
    <g transform="translate(330 200)"><rect x="-58" y="-128" width="116" height="128" rx="10" fill="#fffefb"/><rect x="-58" y="-128" width="116" height="30" rx="10" fill="#1c7a5e"/><text y="-107" text-anchor="middle" font-size="16" font-weight="800" fill="#fff">Rescue app</text>${[0, 1, 2, 3, 4, 5].map(i => `<rect x="${-44 + (i % 3) * 32}" y="${-86 + (i / 3 | 0) * 30}" width="22" height="20" rx="4" fill="#b9d4f0"/>`).join('')}</g>
    <g transform="translate(850 200)"><rect x="-52" y="-146" width="104" height="146" rx="10" fill="#536b80"/><text y="-122" text-anchor="middle" font-size="19" font-weight="800" fill="#fff">TMS</text>${[0, 1, 2, 3].map(i => `<rect x="-40" y="${-108 + i * 25}" width="80" height="18" rx="4" fill="#3f5468"/><circle class="b-lamp" cx="28" cy="${-99 + i * 25}" r="4.5"/>`).join('')}</g>
    <g id="b-go">${[0, 1, 2, 3].map(i => `<g class="b-van" style="animation-delay:${-i * 2.4}s">${Art.scooter(0, 0, 1.35)}</g>`).join('')}</g><g id="b-queue"></g>
    ${[470, 730].map(x => `<rect x="${x - 9}" y="118" width="18" height="84" rx="5" fill="#fffefb" stroke="#cfd6c8" stroke-width="2"/><circle class="b-lamp" cx="${x}" cy="132" r="6"/>`).join('')}<g transform="translate(470 207)"><g class="b-leaf l">${leaf}</g></g><g transform="translate(730 207) scale(-1 1)"><g class="b-leaf r">${leaf}</g></g></svg>`;
  let facts = null, show = false;
  function draw() {
    const T = facts?.tms, noWrite = T?.writes.state === 'failing' || setupBad(T), noRead = T?.reads.state === 'failing', down = noWrite || noRead, first = facts && !down && T?.writes.state !== 'ok', n = facts?.pending || 0, up = show || !!down, wait = show ? 4 : Math.min(5, n); $('bridgepic').classList.toggle('up', up); $('bridgepic').classList.toggle('unsure', !up && (!facts || first));
    $('b-queue').innerHTML = up || wait ? Array.from({ length: wait }, (_, i) => `<g class="b-wait" style="animation-delay:${i * .12}s"><g transform="translate(${432 - i * 62} 192)">${Art.scooter(0, 0, 1.35)}</g></g>`).join('') : ''; $('br-now').className = show ? '' : 'main'; $('br-out').className = show ? 'main' : '';
    $('br-src').className = 'src ' + (show ? 'sim' : 'live'); $('br-src').textContent = show ? 'Illustration' : 'Live'; $('br-title').textContent = show ? 'What an outage looks like' : 'The bridge to the TMS, right now'; const writes = `${inr(n)} ${n === 1 ? 'write' : 'writes'}`;
    $('br-text').textContent = show ? 'Writes queue on this side, stored in the app. Customers hear “still being saved”. Each one crosses with its own key when the bridge comes down.' : !facts ? 'The app is not answering.' : down ? `${noWrite && noRead ? 'Reads and writes are both failing' : noWrite ? 'Writes are failing, though reads are not' : 'Reads are failing, though writes are not'}. ${n ? `${writes} ${n === 1 ? 'waits' : 'wait'} here, and the app keeps trying.` : 'Nothing is waiting here, and the app keeps trying.'}` : first ? (n ? `${writes} waiting. No write has been answered recently.` : 'The app has not sent a write recently, so it cannot say if writes work.') : n ? `The TMS accepts writes, and ${writes} ${n === 1 ? 'is' : 'are'} on the way.` : 'The TMS accepts writes, and none are waiting.';
  }
  window.drawBridge = (h, m) => { facts = h && { tms: h.tms, pending: m?.pending_writes || 0 }; draw(); };
  $('br-now').onclick = () => { show = false; draw(); }; $('br-out').onclick = () => { show = true; draw(); }; draw();
})();

// ---- impact: two roads. Each road always has the same number of vans, and the red share is the rate, to the nearest van.

(() => {
  const cv = $('lanes'), c = cv.getContext('2d'); let rates = [31, 24], w = 0, h = 0, last = 0, seen = false, dirty = true, N = 20; const rows = [0, 1].map(() => ({ go: [], back: [], at: .4, ret: .4, ticks: [] })), off = () => document.body.classList.contains('still');
  const red = i => Math.round(rates[i] * N / 100);
  function words() { $('lanetext').textContent = `Each road has ${N} vans. Green ones reach a home, red ones come back, to the nearest whole van.`; cv.setAttribute('aria-label', `Two roads of ${N} vans. Today ${red(0)} come back. At the rate hoped for, ${red(1)} come back.`); dirty = true; }
  new IntersectionObserver(x => { seen = x[0].isIntersecting; }).observe(cv); new ResizeObserver(() => { const d = Math.min(2, devicePixelRatio || 1); w = cv.clientWidth; h = cv.clientHeight; cv.width = w * d; cv.height = h * d; c.setTransform(d, 0, 0, d, 0, 0); if (w) N = w < 700 ? 10 : 20; words(); }).observe(cv);
  window.drawLanes = (now, goal) => { rates = [now, goal]; words(); }; window.laneCount = () => rows.map(r => [r.go.length, r.back.length]);
  const rr = (x, y, a, b, r, f) => { c.fillStyle = f; c.beginPath(); c.roundRect(x, y, a, b, r); c.fill(); };
  function van(x, y, dir, col, t, s, alpha) {
    c.save(); c.globalAlpha = alpha; c.translate(x, y + (off() ? 0 : Math.sin(t * 16 + x) * .7)); c.scale(dir * s, s); rr(-24, -25, 32, 21, 4, col[0]); rr(-24, -25, 32, 5, 3, col[1]); rr(9, -19, 15, 15, [2, 8, 3, 2], col[1]); rr(13, -16, 8, 7, 2, '#d5e7f8'); rr(-14, -20, 12, 11, 2, '#e8c08a'); c.fillStyle = '#fbeccf'; c.fillRect(-10, -20, 4, 5);
    for (const q of [-14, 13]) { c.fillStyle = '#2c3431'; c.beginPath(); c.arc(q, -3, 5.5, 0, 7); c.fill(); c.fillStyle = '#cfd8d2'; c.beginPath(); c.arc(q, -3, 2.2, 0, 7); c.fill(); } c.restore();
  }
  function house(x, y, s, roof, lit) { c.save(); c.translate(x, y); c.scale(s, s); rr(-20, -24, 40, 24, 2, '#fff8ea'); c.fillStyle = roof; c.beginPath(); c.moveTo(-26, -22); c.lineTo(0, -44); c.lineTo(26, -22); c.closePath(); c.fill(); rr(-5, -15, 10, 15, 2, '#7c9f8d'); rr(-16, -18, 8, 8, 1.5, lit ? '#ffd98a' : '#b9d4f0'); rr(8, -18, 8, 8, 1.5, lit ? '#ffd98a' : '#b9d4f0'); c.restore(); }
  // Keeps n vans evenly spread on a road. When the slider moves, they slide apart or close up.
  function spread(list, n, dt, still) { while (list.length > n) list.pop(); while (list.length < n) list.push({ o: list.length / n, a: still ? 1 : 0 }); list.forEach((v, i) => { const to = i / n; v.o = still ? to : v.o + (to - v.o) * Math.min(1, dt * 5); v.a = still ? 1 : Math.min(1, v.a + dt * 3); }); }
  function frame(t) {
    requestAnimationFrame(frame); if (!seen || document.hidden || !w || t - last < 26) return; const still = off(), dt = still ? 0 : Math.min(.05, (t - last) / 1000); last = t; if (still && !dirty) return; dirty = false; c.clearRect(0, 0, w, h);
    const H = h / 2, tiny = w < 700, D = tiny ? 40 : 66, x0 = D + (tiny ? 12 : 18), x1 = w - (tiny ? 54 : 88), len = x1 - x0, speed = Math.max(34, w / 22);
    rows.forEach((r, i) => {
      const y = i * H, top = y + H * .56, low = y + H * .9, back = red(i), go = N - back, s = Math.min(.95, len / Math.max(go, back, 1) / 56); rr(0, y + 3, w, H - 8, 18, i ? '#eaf4e6' : '#f6efe2'); rr(40, top - 8, w - 100, 17, 8, '#aeb8b2'); rr(40, low - 8, w - 100, 17, 8, '#c5bcb4'); c.strokeStyle = '#fff'; c.lineWidth = 2; c.setLineDash([12, 12]); for (const yy of [top, low]) { c.beginPath(); c.moveTo(56, yy); c.lineTo(w - 70, yy); c.stroke(); } c.setLineDash([]);
      spread(r.go, go, dt, still); spread(r.back, back, dt, still); r.at = still ? .5 / Math.max(1, go) : r.at + dt * speed / len; r.ret = still ? .5 / Math.max(1, back) : r.ret + dt * speed / len;
      const ends = u => .25 + .75 * Math.min(1, u / .025, (1 - u) / .025);
      for (const v of r.go) { const u = (r.at + v.o) % 1; if (!still && v.u > .9 && u < .1) r.ticks.push(0); v.u = u; van(x0 + len * u, top, 1, ['#2f8f6b', '#1c7a5e'], t / 1000, s, v.a * ends(u)); }
      for (const v of r.back) van(x1 - len * ((r.ret + v.o) % 1), low, -1, ['#c4554d', '#a9443d'], t / 1000, s, v.a * ends((r.ret + v.o) % 1));
      r.ticks = r.ticks.map(a => a + dt).filter(a => a < .8); for (const a of r.ticks) { c.globalAlpha = 1 - a / .8; c.fillStyle = '#2f8f6b'; c.font = '700 20px system-ui'; c.textAlign = 'center'; c.fillText('✓', tiny ? w - 20 : w - 44, top - 40 - a * 9); c.globalAlpha = 1; }
      rr(8, y + H * .3, D, H * .62, 8, '#1c7a5e'); rr(8, y + H * .3, D, 12, 6, '#0f5a45'); rr(8 + D * .18, y + H * .56, D * .64, H * .36, 4, '#cfe0d6'); c.fillStyle = '#fff'; c.font = '700 11px system-ui'; c.textAlign = 'center'; c.fillText('Depot', 8 + D / 2, y + H * .3 + 27); if (!tiny) house(w - 26, top + 6, .82, '#5b83d6', i); house(tiny ? w - 32 : w - 58, top + 8, 1, '#e08a6b', i);
      c.textAlign = 'left'; c.fillStyle = '#1f332e'; c.font = '700 15px system-ui'; const tx = tiny ? 16 : 88; c.fillText(i ? 'Hoped for' : 'Today', tx, y + 25); c.fillStyle = '#5d6f67'; c.font = '14px system-ui'; c.fillText(tiny ? `${rates[i]}%, so ${back} of ${N} come back` : `${rates[i]}% come back, shown as ${back} of ${N} vans`, tx + (i ? 82 : 52), y + 25);
    });
  }
  requestAnimationFrame(frame); simulate();
})();

// ---- the judge's map: a scooter that rides the road as the page scrolls

(() => {
  const road = $('road'), bike = art(Art.zip, 'i', 'mapbike'); bike.setAttribute('aria-hidden', 'true'); road.append(bike);
  const place = () => { if (page !== 'map') return; const r = road.getBoundingClientRect(), y = Math.max(0, Math.min(r.height - 50, innerHeight * .5 - r.top)); bike.style.top = y + 'px'; const n = road.querySelector('.num').getBoundingClientRect(); bike.style.left = n.left + n.width / 2 - r.left + 'px'; road.querySelectorAll('.num').forEach(n => n.classList.toggle('passed', n.getBoundingClientRect().top - r.top < y)); };
  $('main').addEventListener('scroll', place, { passive: true }); addEventListener('scroll', place, { passive: true }); addEventListener('resize', place); const was = onPage.map; onPage.map = a => { was?.(a); requestAnimationFrame(place); };
})();

// ---- a scooter crosses the header when the page changes

addEventListener('hashchange', () => { if (Fx.off()) return; const z = $('zip'); z.getAnimations().forEach(a => a.cancel()); z.animate([{ transform: 'translateX(-70px)', opacity: 1 }, { transform: `translateX(${z.parentNode.clientWidth + 20}px)`, opacity: 1 }], { duration: 1100, easing: 'cubic-bezier(.45,.05,.45,1)' }); });
