// Be the customer: a private chat with the real agent, on a stand-in TMS that the visitor can break.
{
  const FAULT = { none: ['Works normally', 'Every booking is saved.'], writes_down: ['Bookings fail, reading works', 'Like the sandbox on 26 December. Say yes to a plan and watch the wording.'], all_down: ['Nothing answers', 'Reads and writes both fail.'], lost_reply: ['Saves, but its reply is lost', 'The next booking is saved, then the answer goes missing. The agent must not book twice.'], custom: ['Your own answer', 'Choose what the TMS says to every booking.'] };
  const SAY = { en: ['Tomorrow evening please', 'Can I get a discount?', 'B-17, Lake View Road, near City Library, 560038', 'I want to talk to a person', 'STOP'], hinglish: ['Kal shaam ko bhej do', 'Discount milega?', 'Mujhe nahi chahiye, wapas bhej do', 'Mujhe kisi insaan se baat karni hai', 'STOP'], hi: ['कल शाम को भेज दीजिए', 'क्या मैं ऑनलाइन पैसे दे सकता हूँ?', 'मुझे नहीं चाहिए, वापस भेज दो', 'STOP'], ta: ['நாளை காலை வாருங்கள்', 'ஆன்லைனில் பணம் செலுத்தலாமா?', 'STOP'] };
  const option = o => Object.entries(o).map(([value, x]) => el('option', { value, textContent: Array.isArray(x) ? x[0] : x }));
  let room = null, busy = false;
  $('pr-reason').append(...option(REASON)); $('pr-lang').append(...option(LANG)); $('pr-fault').append(...option(FAULT));

  const faultBody = () => ({ fault: $('pr-fault').value, status: Number($('pr-status').value), message: $('pr-message').value.trim() });
  const explain = () => { const f = $('pr-fault').value; $('pr-custom').hidden = f !== 'custom'; $('pr-why').textContent = FAULT[f][1]; };
  function working(on) { busy = on; for (const b of document.querySelectorAll('#try button')) b.disabled = on; $('pr-text').disabled = !room || room.closed || on; $('pr-send').disabled = !room || room.closed || on; }
  // Runs one request at a time. An ended room goes back to the start.
  async function ask(path, body) {
    if (busy) return; working(true);
    try { const d = await live('practice' + path, body); room = d; draw(); return true; }
    catch (x) { toast(x.message); if (/has ended/.test(x.message)) { room = null; draw(); } }
    finally { working(false); }
  }
  function draw() {
    $('pr-phone').hidden = $('pr-proof').hidden = !room; $('pr-empty').hidden = !!room; $('pr-start').textContent = room ? 'Start a new chat' : 'Start my chat'; if (!room) return;
    const s = room.shipment, had = $('pr-stream').dataset.id === room.id ? $('pr-stream').querySelectorAll('.bubble').length : 0; $('pr-stream').dataset.id = room.id;
    $('pr-sub').textContent = `${s.name}, ${s.brand} order. ${room.turns_left} messages left`;
    $('pr-stream').replaceChildren(...room.messages.map((m, i) => el('div', { className: `bubble ${m.sender}${i >= had ? ' new' : ''}`, textContent: m.text })));
    if (room.closed) $('pr-stream').append(el('p', { className: 'small', textContent: 'You opted out, so nobody can message you again. Start a new chat to keep trying.' }));
    if (room.conversation.status === 'handoff') $('pr-stream').append(el('p', { className: 'small', textContent: `This chat went to the desk: ${room.conversation.handoff_reason}. In a practice chat nobody is there to answer.` }));
    const tries = room.quick.length ? room.quick : room.closed ? [] : SAY[room.conversation.lang]; $('pr-quick').replaceChildren(...tries.map(x => el('button', { type: 'button', textContent: x, onclick: () => say(x) }))); $('pr-stream').scrollTop = 1e6;
    const waits = room.writes.some(w => w.status === 'pending'); $('pr-retry').hidden = !waits;
    $('pr-now').textContent = waits ? 'A write is waiting. Set the TMS back to normal, then send it again. In the real app this happens by itself.' : '';
    const open = [...$('pr-tx').querySelectorAll('details')].map(d => d.open), held = w => room.matches[w.id];
    $('pr-tx').replaceChildren(proofView(room.writes, null, room.writes.length ? 'Checked by looking inside your stand-in TMS, so a fault cannot hide the truth.' : ''));
    $('pr-tx').querySelectorAll('details').forEach((d, i) => { if (open[i] !== undefined) d.open = open[i]; const w = room.writes[i], p = d.querySelector(':scope > section:last-child p'), yes = held(w); p.className = yes ? 'match' : w.status === 'done' ? 'differ' : ''; p.textContent = yes ? 'Match: your stand-in TMS holds exactly this change.' : w.status === 'done' ? 'Different: your stand-in TMS does not hold this change now.' : 'Your stand-in TMS does not hold this change, and the customer was not told that it does.'; });
    const calls = room.calls.slice(-14).reverse(); $('pr-calls').replaceChildren(...calls.map(c => el('li', { className: c.answer.startsWith('2') ? 'ok' : 'bad' }, el('code', { textContent: `${c.method} ${c.path.replace(/^.v1.(shipments.PRACTICE1.)?/, '')}` }), el('span', { textContent: c.answer.length > 3 ? c.answer : `answered ${c.answer}` }), c.key ? el('small', { textContent: `key ${c.key}…` }) : '')));
    $('pr-count').textContent = room.calls.length ? `Newest first${room.calls.length > 14 ? ', last 14 shown' : ''}` : 'No calls yet';
  }
  async function say(text) {
    if (busy || !text) return; $('pr-text').value = ''; $('pr-stream').append(el('div', { className: 'bubble new customer', textContent: text }), el('div', { className: 'dots', innerHTML: '<i></i><i></i><i></i>' })); $('pr-stream').scrollTop = 1e6;
    if (!await ask(`/${room.id}/say`, { text }) && room) { draw(); $('pr-text').value = text; } if (innerWidth > 720) $('pr-text').focus();
  }
  $('pr-setup').onsubmit = async e => { e.preventDefault(); const ok = await ask('', { reason: $('pr-reason').value, lang: $('pr-lang').value, name: $('pr-name').value.trim() || 'Asha' }); if (ok && $('pr-fault').value !== 'none') await ask(`/${room.id}/fault`, faultBody()); if (ok && innerWidth <= 720) $('pr-phone').scrollIntoView({ block: 'start' }); };
  const setFault = async () => { explain(); if (room && await ask(`/${room.id}/fault`, faultBody())) toast(`Your stand-in TMS: ${FAULT[room.fault][0].toLowerCase()}`); };
  for (const k of ['fault', 'status', 'message']) $('pr-' + k).onchange = setFault;
  $('pr-form').onsubmit = e => { e.preventDefault(); say($('pr-text').value.trim()); };
  $('pr-retry').onclick = () => ask(`/${room.id}/retry`, {});
  explain(); draw();
}
