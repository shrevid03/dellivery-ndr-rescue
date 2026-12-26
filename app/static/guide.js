// Pip, the narrator: walks a visitor through the app, points at things and can read the words aloud.
(() => {
  const STEPS = [
    ['tower', '#hero', 'Hi, I’m Pip', 'I am a parcel nobody was home for. About 18 in 100 cash-on-delivery parcels fail on the first try, like me. Sending me back costs the brand ₹150 to ₹200. Let me show you how this app gets us home.'],
    ['tower', '#hero', 'One pin, one customer', () => isExample() ? 'Each pin is a customer the agent has contacted. Green is rescued, amber needs a person. Right now you see recorded examples: made-up customers, with the real agent’s replies.' : 'Each pin is a customer the agent has contacted. Green is rescued, amber needs a person. Pick any pin to read that chat. The town is only a drawing, so a pin’s place is not an address.'],
    ['tower', '#numbers', 'What the desk gets', 'These are the results: how many were rescued, how fast, and what each rescue costs. The client asked for less than ten rupees per rescue.'],
    ['tower', '#flowcard', 'Where everyone is now', 'Follow the parcels. Every customer ends up rescued, waiting, going back, or with a person. Pick a stop to open those chats.'],
    ['inbox', '#listpane', 'The rescue inbox', 'The desk sees every chat here. People waiting for a human come first. You can filter by status, reason, language and brand.', () => { for (const k of ['q', 'status', 'reason', 'lang', 'brand']) $(k).value = ''; refresh(); }],
    ['inbox', '#middle', 'Step in at any time', 'Here is a full chat, with the customer’s journey on top. Take over stops the agent, so the two never talk over each other. Then you reply, and hand it back when you are done.', openOne],
    ['inbox', '#side', 'No mystery scores', 'This side says why the chat came to the desk and what to do next. The rescue priority shows a reason for every point, and the transaction inspector shows each booking: what the customer agreed to, what was sent, and what the delivery system answered.', openOne],
    ['play', '#stage', 'Now the hard part', 'Watch Sunita say yes just as the delivery system goes down. She is told it is still being saved. She only hears “booked” once the system confirms it.', () => { tab(false); pickScene('outage').then(startPlay); }],
    ['trust', '#lost', 'Never booked twice', 'Sometimes the system saves a booking but its reply gets lost. The app asks again with the same key, so the courier never gets the same parcel twice.', () => window.playLost()],
    ['impact', '#impactout', 'What it could be worth', 'Move the sliders to see what fewer returns would save. These are assumptions, not results, and the page says so.'],
    ['map', '.maphead', 'Your turn', 'This map lists what the client asked for and where to see each one. You can also be the customer: chat in private, where you decide how the delivery system behaves, or let the agent ring you. Thanks for walking me home!'],
  ];
  async function openOne() { const { conversations } = await api('conversations?status=handoff'); const c = conversations[0] || (await api('conversations')).conversations[0]; if (c && c.id !== current) await openChat(c.id, page !== 'inbox' ? undefined : false); }

  let at = -1, box, spot, last = null, voice = store.get('voice') === '1', speakId = 0;
  const canTalk = 'speechSynthesis' in window;
  window.pip = { canTalk, on: () => voice, toggle: () => { voice = !voice; store.set('voice', voice ? 1 : 0); }, speak: (...a) => speak(...a), hush: () => hush() };
  function hush() { speakId++; if (canTalk) speechSynthesis.cancel(); document.body.classList.remove('talking'); }
  function speak(text, done) {
    hush(); if (!canTalk || !voice) { document.body.classList.add('talking'); const me = speakId; setTimeout(() => { if (me === speakId) { document.body.classList.remove('talking'); done?.(); } }, Math.min(4500, text.length * 24)); return; }
    const me = speakId, u = new SpeechSynthesisUtterance(text.replace('₹150 to ₹200', '150 to 200 rupees')), all = speechSynthesis.getVoices(); u.voice = all.find(v => /en[-_]IN/i.test(v.lang)) || all.find(v => /^en/i.test(v.lang)) || null; u.lang = u.voice?.lang || 'en-IN'; u.rate = 1.02; u.pitch = 1.15;
    u.onstart = () => me === speakId && document.body.classList.add('talking'); u.onend = u.onerror = () => { if (me === speakId) { document.body.classList.remove('talking'); done?.(); } }; speechSynthesis.speak(u);
  }
  function start(e) {
    if (at >= 0) return; last = e?.currentTarget || document.activeElement; $('invite').hidden = true; $('buddy').hidden = true; store.set('met', 1); if (document.body.classList.contains('daily')) dailyView(false, false); else window.landTown?.(); window.touring = true; document.body.classList.add('touring'); $('toast').hidden = true;
    spot = el('div', { id: 'spot' }); box = el('section', { className: 'guide' }); box.setAttribute('role', 'dialog'); box.setAttribute('aria-label', 'Guided tour');
    box.innerHTML = `<div class="gpip">${Art.pip()}</div><div class="cap"><span id="g-n"></span><span>Pip, your guide</span></div><h2 id="g-t" tabindex="-1"></h2><p id="g-p"></p><div class="gbar" id="g-bar"></div><div class="gbtn"><button id="g-end">End tour</button><button class="round" id="g-voice"></button><button class="round" id="g-back" aria-label="Back">${Art.icon.left}</button><button class="main" id="g-next">Next</button></div>`;
    document.body.append(spot, box);
    $('g-bar').replaceChildren(...STEPS.map(([, , t], i) => el('button', { title: t, ariaLabel: `Step ${i + 1}: ${t}`, onclick: () => show(i) })));
    $('g-end').onclick = end; $('g-back').onclick = () => show(at - 1); $('g-next').onclick = () => at === STEPS.length - 1 ? end() : show(at + 1); $('g-voice').hidden = !canTalk;
    $('g-voice').onclick = () => { voice = !voice; store.set('voice', voice ? 1 : 0); voiceIcon(); voice ? speak($('g-p').textContent) : hush(); }; voiceIcon(); show(0); requestAnimationFrame(follow);
  }
  function voiceIcon() { $('g-voice').innerHTML = voice ? Art.icon.voice : Art.icon.mute + (at <= 0 ? '<span>Let Pip talk</span>' : ''); $('g-voice').className = voice || at > 0 ? 'round' : 'ask'; $('g-voice').title = voice ? 'Turn the voice off' : 'Turn the voice on'; $('g-voice').setAttribute('aria-label', $('g-voice').title); }
  async function show(i) {
    if (i < 0 || i >= STEPS.length) return; at = i; const [where, sel, title, text, run] = STEPS[i]; if (page !== where) go(where); if (where !== 'play') stopPlay();
    const words = typeof text === 'function' ? text() : text; $('g-n').textContent = `${i + 1} of ${STEPS.length}`; $('g-t').textContent = title;
    $('g-p').replaceChildren(...words.split(' ').map((w, n) => { const s = el('span', { textContent: w + ' ' }); s.style.display = 'inline-block'; s.style.whiteSpace = 'pre'; s.style.animationDelay = n * 45 + 'ms'; return s; }));
    voiceIcon(); [...$('g-bar').children].forEach((b, n) => b.className = n < i ? 'on' : n === i ? 'now' : ''); $('g-back').hidden = !i; $('g-next').textContent = i === STEPS.length - 1 ? 'Finish' : 'Next'; $('g-t').focus({ preventScroll: true }); speak(words);
    if (run) setTimeout(async () => { if (at === i) try { await run(); } catch { /* the page already says what failed */ } }, 60);
    setTimeout(() => { if (at === i) bring(sel); }, 120);
  }
  function bring(sel) { const n = document.querySelector(sel), m = $('main'); if (!n) return; if (innerWidth <= 720) (n.querySelector('.phone:not(.live)') || n).scrollIntoView({ block: 'start' }); else { const r = n.getBoundingClientRect(), b = m.getBoundingClientRect(); m.scrollTo({ top: m.scrollTop + r.top - b.top - (r.height + box.offsetHeight + 100 > b.height ? 16 : (b.height - r.height) / 2) }); } }
  // Runs while the tour is open, so the light stays on its target when the page scrolls or changes size.
  function follow() {
    if (at < 0) return; requestAnimationFrame(follow); const n = document.querySelector(STEPS[at][1]), r = n?.getBoundingClientRect(); if (!r || !r.width) { spot.className = 'none'; return; } spot.className = '';
    const top = Math.max(6, r.top - 6), bottom = Math.min(innerHeight - 6, r.bottom + 6); Object.assign(spot.style, { left: r.left - 6 + 'px', top: top + 'px', width: r.width + 12 + 'px', height: Math.max(0, bottom - top) + 'px' });
    if (innerWidth <= 720) return; const w = box.offsetWidth, h = box.offsetHeight, clampX = x => Math.max(48, Math.min(innerWidth - w - 16, x)), clampY = y => Math.max(76, Math.min(innerHeight - h - 16, y)); let x, y;
    if (innerHeight - bottom > h + 84) { x = clampX(r.right - w); y = bottom + 74; } else if (innerWidth - r.right > w + 60) { x = r.right + 50; y = clampY(r.top + 60); } else if (r.left > w + 60) { x = r.left - w - 26; y = clampY(r.top + 60); } else if (top > h + 90) { x = clampX(r.right - w); y = top - h - 16; } else { x = innerWidth - w - 24; y = innerHeight - h - 20; }
    box.style.left = x + 'px'; box.style.top = y + 'px';
  }
  function end() { at = -1; window.touring = false; document.body.classList.remove('touring'); hush(); spot.remove(); box.remove(); $('buddy').hidden = false; last?.focus?.({ preventScroll: true }); }
  addEventListener('keydown', e => { if (at < 0 || /^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName)) return; if (e.key === 'Escape') end(); if (e.key === 'ArrowRight' && at < STEPS.length - 1) show(at + 1); if (e.key === 'ArrowLeft') show(at - 1); });
  addEventListener('pagehide', hush);
  document.querySelectorAll('[data-tour]').forEach(b => b.onclick = start); $('buddy').onclick = start; window.startTour = start; window.endTour = end;
  $('nothanks').onclick = () => { $('invite').hidden = true; store.set('met', 1); };
  // The welcome box would cover the private chat's buttons on a phone, so it stays away from that page.
  const trying = () => /^#play\/try/.test(location.hash);
  if (!store.get('met') && !/^#(tour|story)$/.test(FIRST) && !trying()) $('invite').hidden = false;
  addEventListener('hashchange', () => { if (trying()) $('invite').hidden = true; });
  $('herotry').onclick = () => go('play', 'try');
})();
route(); loadPatterns(); setInterval(loadPatterns, 60000); setInterval(() => { if (!document.hidden && !$('login').open) refresh(); }, 5000);
