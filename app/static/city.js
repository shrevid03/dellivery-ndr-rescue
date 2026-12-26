// The town on the control tower. Each pin is one chat from the console's own data, coloured by its status.
// The streets, riders and flying parcels are decoration.
class City {
  constructor(canvas, { onPick, tip }) {
    Object.assign(this, { canvas, onPick, tip, c: canvas.getContext('2d'), pins: [], flights: [], bursts: [], sprites: {}, mx: 0, my: 0, cx: 0, cy: 0, t: 0, still: false, cam: { x: 0, y: 0, z: 1, f: 0 }, flown: null, grip: null });
    canvas.addEventListener('pointermove', e => this.move(e));
    canvas.addEventListener('pointerleave', () => { this.hover = null; this.mx = this.my = 0; tip.hidden = true; });
    canvas.addEventListener('click', e => { if (this.dragged) { this.dragged = false; return; } this.move(e); if (this.hover?.chat) onPick(this.hover.chat.id); });
    canvas.addEventListener('pointerdown', e => { this.dragged = false; if (e.button === 0) this.grip = [e.clientX, e.clientY]; });
    for (const x of ['pointerup', 'pointercancel']) addEventListener(x, () => { this.grip = null; canvas.classList.remove('held'); });
    canvas.addEventListener('wheel', e => { if (!e.ctrlKey && !e.metaKey) return; e.preventDefault(); this.goTo({ z: this.cam.z * Math.exp(-e.deltaY * .01) }, 0); }, { passive: false });
    new ResizeObserver(() => this.layout()).observe(canvas);
    new IntersectionObserver(x => { this.seen = x[0].isIntersecting; }).observe(canvas);
    this.layout();
    const loop = now => { requestAnimationFrame(loop); if (!this.seen || document.hidden || now - (this.last || 0) < 28) return; const dt = Math.min(.06, (now - (this.last || now)) / 1000); this.last = now; if (this.still && !this.dirty) return; this.dirty = false; if (!this.still) this.t += dt; this.draw(dt); };
    requestAnimationFrame(loop);
  }
  static hash(x, y) { let h = (x * 374761393 + y * 668265263) | 0; h = Math.imul(h ^ (h >>> 13), 1274126177); return ((h ^ (h >>> 16)) >>> 0) / 4294967296; }
  P(x, y, z = 0) { return [this.ox + (x - y) * this.T, this.oy + (x + y) * this.T / 2 - z * this.k]; }

  layout() {
    const w = this.canvas.clientWidth, h = this.canvas.clientHeight; if (!w || !h) return;
    const d = this.d = Math.min(2, devicePixelRatio || 1);
    this.w = w; this.h = h; this.canvas.width = w * d; this.canvas.height = h * d;
    this.T0 = w < 700 ? 27 : 36; this.k0 = this.T0 / 36; this.sprites = {};
    const hour = Number(new Date().toLocaleString('en-US', { hour: 'numeric', hourCycle: 'h23', timeZone: 'Asia/Kolkata' }));
    this.night = this.mode ? this.mode === 'night' : hour >= 18 || hour < 6;
    // Homes for the pins are picked in the first view, so moving the camera does not move a customer.
    const cam = this.cam; this.cam = { x: 0, y: 0, z: 1, f: 0 }; this.view(); this.homes = this.tiles.filter(t => t.kind === 'house' || t.kind === 'flat').map(t => { const [px, py] = this.P(t.x, t.y); return { ...t, px, py, r: City.hash(t.x + 7, t.y * 3) }; }); this.hubAt = this.P(2.5, 2); this.cam = cam; this.view();
    this.cars = [];
    const kinds = ['van', 'auto', 'scooter', 'scooter', 'van', 'auto', 'scooter', 'car'];
    for (let i = 0; i < Math.round(w / 26); i++) { const r = Math.random(); this.cars.push({ kind: kinds[i % 8], axis: i % 2 ? 'x' : 'y', lane: (Math.floor(Math.random() * 5) - 2) * 5, dir: r > .5 ? 1 : -1, at: Math.random() * 40 - 20, speed: (kinds[i % 8] === 'scooter' ? 1.25 : .85) + r * .5, tint: ['#e98d6c', '#7f9fe0', '#b594dc', '#f0bd62'][i % 4] }); }
    this.place(); this.dirty = true;
  }

  // What the camera sees: cam.x and cam.y are the tile in focus, cam.z the zoom, cam.f how far the focus has moved to the middle.
  view() {
    const { w, h, cam } = this, narrow = w < 700, fx = w * (narrow ? .5 : .66 - .24 * cam.f), fy = h * (narrow ? .62 - .2 * cam.f : .5 + .06 * cam.f);
    this.T = this.T0 * cam.z; this.k = this.k0 * cam.z; this.ox = fx - (cam.x - cam.y) * this.T; this.oy = fy - (cam.x + cam.y) * this.T / 2;
    const mod = (a, n) => ((a % n) + n) % n, inHub = (x, y) => x >= 1 && x <= 3 && y >= 1 && y <= 2;
    this.tiles = []; const R = 44, X = Math.round(cam.x), Y = Math.round(cam.y), edge = 90 * Math.max(1, cam.z);
    for (let x = X - R; x <= X + R; x++) for (let y = Y - R; y <= Y + R; y++) {
      const [sx, sy] = this.P(x, y); if (sx < -edge || sx > w + edge || sy < -edge || sy > h + edge * 1.5) continue;
      const rx = mod(x, 5) === 0, ry = mod(y, 5) === 0, r = City.hash(x, y), r2 = City.hash(y + 91, x - 17);
      let kind = rx && ry ? 'cross' : rx ? 'roadY' : ry ? 'roadX' : inHub(x, y) ? 'hubland' : r < .36 ? 'house' : r < .45 ? 'flat' : r < .56 ? 'shop' : r < .82 ? 'trees' : r < .93 ? 'meadow' : 'pond';
      this.tiles.push({ x, y, kind, v: Math.floor(r2 * 5), r2 });
    }
    this.things = this.tiles.filter(t => ['house', 'flat', 'shop', 'trees'].includes(t.kind)).map(t => ({ ...t, z: t.x + t.y + 1 }));
    this.things.push({ kind: 'hub', x: 1, y: 1, z: 4.4 });
    this.ground();
  }

  // Moves the camera, over ms milliseconds, or at once.
  goTo(to, ms = 1300) {
    const lim = v => Math.max(-12, Math.min(12, v)), end = { ...this.cam, ...to }; end.x = lim(end.x); end.y = lim(end.y); end.z = Math.max(.8, Math.min(2.8, end.z)); this.dirty = true;
    if (this.still || !ms) { this.cam = end; this.flown = null; this.view(); } else this.flown = { from: { ...this.cam }, to: end, u: 0, ms };
    this.onCamera?.(Math.abs(end.x) + Math.abs(end.y) + Math.abs(end.z - 1) > .05);
  }
  travel(dt) {
    const f = this.flown; f.u = Math.min(1, f.u + dt * 1000 / f.ms); const e = f.u < .5 ? 4 * f.u ** 3 : 1 - (-2 * f.u + 2) ** 3 / 2, far = Math.hypot(f.to.x - f.from.x, f.to.y - f.from.y);
    for (const k of ['x', 'y', 'z', 'f']) this.cam[k] = f.from[k] + (f.to[k] - f.from[k]) * e; this.cam.z *= 1 - Math.min(.3, far * .035) * Math.sin(Math.PI * e); if (f.u === 1) { this.cam = f.to; this.flown = null; } this.view();
  }

  poly(c, pts, fill, stroke) { c.beginPath(); pts.forEach((p, i) => i ? c.lineTo(p[0], p[1]) : c.moveTo(p[0], p[1])); c.closePath(); if (fill) { c.fillStyle = fill; c.fill(); } if (stroke) { c.strokeStyle = stroke; c.stroke(); } }
  box(c, P, x, y, w, d, z, h, [top, left, right]) {
    this.poly(c, [P(x, y + d, z), P(x + w, y + d, z), P(x + w, y + d, z + h), P(x, y + d, z + h)], left);
    this.poly(c, [P(x + w, y, z), P(x + w, y + d, z), P(x + w, y + d, z + h), P(x + w, y, z + h)], right);
    this.poly(c, [P(x, y, z + h), P(x + w, y, z + h), P(x + w, y + d, z + h), P(x, y + d, z + h)], top);
  }
  // A window on the left (y = side) or right (x = side) face.
  pane(c, P, face, side, a, b, z1, z2, fill) { const q = face === 'l' ? (u, z) => P(u, side, z) : (u, z) => P(side, u, z); this.poly(c, [q(a, z1), q(b, z1), q(b, z2), q(a, z2)], fill); }

  ground() {
    const g = this.base ||= document.createElement('canvas'); const m = 30; g.width = (this.w + 2 * m) * this.d; g.height = (this.h + 2 * m) * this.d;
    const c = g.getContext('2d'); c.scale(this.d, this.d); c.translate(m, m); c.fillStyle = '#e6efd8'; c.fillRect(-m, -m, this.w + 2 * m, this.h + 2 * m);
    const P = this.P.bind(this), tile = (x, y, f, i = 0) => this.poly(c, [P(x + i, y + i), P(x + 1 - i, y + i), P(x + 1 - i, y + 1 - i), P(x + i, y + 1 - i)], f, i ? null : f);
    for (const { x, y, kind } of this.tiles) {
      const road = kind === 'cross' || kind.startsWith('road');
      tile(x, y, road ? '#c9cfca' : kind === 'hubland' ? '#e9e6da' : (x + y) % 2 ? '#dfebcf' : '#e5efd7');
      if (kind === 'pond') { tile(x, y, '#c9e0ef', .1); tile(x, y, '#b4d3ea', .2); }
      c.strokeStyle = '#f7f8f1'; c.lineWidth = 1.6 * this.k;
      if (kind === 'roadX' || kind === 'roadY') {
        const q = (u, v) => kind === 'roadX' ? P(x + u, y + v) : P(x + v, y + u);
        for (const u of [.12, .62]) { c.beginPath(); c.moveTo(...q(u, .5)); c.lineTo(...q(u + .26, .5)); c.stroke(); }
        c.strokeStyle = '#eeeee2'; c.lineWidth = 3 * this.k; for (const v of [.02, .98]) { c.beginPath(); c.moveTo(...q(0, v)); c.lineTo(...q(1, v)); c.stroke(); }
      }
      if (['house', 'flat', 'shop'].includes(kind)) tile(x, y, '#edf2e0', .06);
    }
  }

  sprite(kind, v) {
    const level = this.cam.z > 1.15 ? 2 : 1, key = kind + v + level; if (this.sprites[key]) return this.sprites[key];
    const k = this.k0 * level, W = (kind === 'hub' ? 230 : 84) * k, H = (kind === 'hub' ? 210 : 150) * k, s = document.createElement('canvas'); s.width = W * this.d; s.height = H * this.d;
    const c = s.getContext('2d'); c.scale(this.d, this.d); c.lineJoin = 'round';
    const ax = kind === 'hub' ? 95 * k : W / 2, ay = kind === 'hub' ? 95 * k : H - 42 * k, T = this.T0 * level, P = (x, y, z = 0) => [ax + (x - y) * T, ay + (x + y) * T / 2 - z * k];
    const glow = this.night ? '#ffd98a' : '#b5d0ef', glow2 = this.night ? '#f8c566' : '#9dbde6';
    if (kind === 'house') {
      const roof = [['#e58e6d', '#c9704f'], ['#7fb79b', '#5d987b'], ['#8ea9e2', '#6c89c9'], ['#b99ade', '#987ac2'], ['#efb865', '#d59a42']][v], wall = ['#fff8ea', '#f3ead6', '#e4d8bf'];
      this.box(c, P, .16, .16, .68, .68, 0, 24, wall);
      this.pane(c, P, 'l', .84, .26, .42, 9, 18, glow); this.pane(c, P, 'l', .84, .56, .72, 0, 16, '#8a6a4c'); this.pane(c, P, 'r', .84, .27, .44, 9, 18, glow2); this.pane(c, P, 'r', .84, .56, .73, 9, 18, glow2);
      this.poly(c, [P(.16, .84, 24), P(.84, .84, 24), P(.5, .84, 42)], '#f3ead6');
      this.poly(c, [P(.88, .1, 22), P(.88, .9, 22), P(.5, .9, 44), P(.5, .1, 44)], roof[1]);
      this.poly(c, [P(.12, .1, 22), P(.12, .9, 22), P(.5, .9, 44), P(.5, .1, 44)], roof[0]);
      c.strokeStyle = '#ffffff66'; c.lineWidth = 1.2; c.beginPath(); c.moveTo(...P(.5, .1, 44)); c.lineTo(...P(.5, .9, 44)); c.stroke();
    } else if (kind === 'flat') {
      const h = 38 + v * 7, col = [['#fffaf0', '#f0dccb', '#dfc3ad'], ['#fdfdf8', '#d9e4f5', '#bccfeb'], ['#fffdf6', '#e6def4', '#cfc2e8'], ['#fffef8', '#d8ebdf', '#b9d9c6'], ['#fffaf0', '#f7e3bd', '#e8cc98']][v];
      this.box(c, P, .12, .12, .76, .76, 0, h, col);
      for (let z = 8; z < h - 8; z += 13) for (const u of [.2, .43, .66]) { const lit = (z * 7 + u * 100 + v) % 3 > 1; this.pane(c, P, 'l', .88, u, u + .14, z, z + 7.5, this.night && !lit ? '#8d95b5' : glow); this.pane(c, P, 'r', .88, u, u + .14, z, z + 7.5, this.night && lit ? '#8089ad' : glow2); }
      this.box(c, P, .18, .18, .3, .3, h, 5, ['#efe9da', '#dcd5c2', '#cbc3ae']);
      const [tx, ty] = P(.62, .4, h); c.fillStyle = '#3c4a48'; c.fillRect(tx - 6 * k, ty - 11 * k, 12 * k, 10 * k); c.beginPath(); c.ellipse(tx, ty - 1 * k, 6 * k, 3 * k, 0, 0, 7); c.fill(); c.fillStyle = '#57665f'; c.beginPath(); c.ellipse(tx, ty - 11 * k, 6 * k, 3 * k, 0, 0, 7); c.fill();
    } else if (kind === 'shop') {
      const a = ['#d8655a', '#5b83d6', '#2f8f6b', '#a06cc8', '#d98a2b'][v];
      this.box(c, P, .1, .12, .8, .74, 0, 24, ['#f6eedd', '#fdf5e4', '#ebdfc8']);
      this.pane(c, P, 'l', .86, .2, .8, 2, 14, this.night ? '#ffe2a3' : '#c4daf0'); this.pane(c, P, 'r', .9, .24, .74, 2, 14, this.night ? '#ffd488' : '#aecbea');
      for (let i = 0; i < 6; i++) { this.poly(c, [P(.1 + i * .134, .86, 20), P(.1 + (i + 1) * .134, .86, 20), P(.1 + (i + 1) * .134, 1.04, 13), P(.1 + i * .134, 1.04, 13)], i % 2 ? '#fff' : a); this.poly(c, [P(.9, .12 + i * .123, 20), P(.9, .12 + (i + 1) * .123, 20), P(1.06, .12 + (i + 1) * .123, 13), P(1.06, .12 + i * .123, 13)], i % 2 ? '#f1f1ec' : a); }
    } else if (kind === 'trees') {
      const spots = [[[.3, .35, 1], [.7, .65, .8]], [[.5, .5, 1.2]], [[.25, .7, .8], [.7, .3, 1], [.7, .75, .65]], [[.4, .6, 1]], [[.6, .4, .9], [.3, .75, .7]]][v];
      for (const [x, y, z] of spots) { const [a, b] = P(x, y), r = 11 * k * z; c.fillStyle = '#1f332e18'; c.beginPath(); c.ellipse(a, b, r, r / 2, 0, 0, 7); c.fill(); c.fillStyle = '#a98257'; c.fillRect(a - 1.6 * k, b - 12 * k * z, 3.2 * k, 12 * k * z); for (const [dx, dy, rr, f] of [[0, -18, 1, '#6fae86'], [-4, -20, .72, '#85c19a'], [3, -25, .62, '#9ad0ab']]) { c.fillStyle = f; c.beginPath(); c.arc(a + dx * k * z, b + dy * k * z, r * rr, 0, 7); c.fill(); } }
    } else {
      this.box(c, P, 0, 0, 3, 2, 0, 6, ['#ecebdf', '#d6d6c7', '#c6c7b8']);
      this.box(c, P, .15, .15, 2.7, 1.7, 6, 42, ['#2f8b6d', '#1c7a5e', '#136049']);
      for (const x of [.45, 1.25, 2.05]) { this.pane(c, P, 'l', 1.85, x, x + .55, 6, 27, '#f8e6c6'); for (const z of [11, 16, 21]) this.pane(c, P, 'l', 1.85, x, x + .55, z, z + 1, '#d9bd8c'); }
      for (const y of [.4, .95, 1.4]) this.pane(c, P, 'r', 2.85, y, y + .3, 22, 34, this.night ? '#ffd98a' : '#bfe3d2');
      for (const x of [.4, 1.2, 2]) this.box(c, P, x, .5, .5, .8, 48, 5, ['#d5f0e2', '#9fd0b8', '#7fb99e']);
      const [a, b] = P(.42, 1.85, 41); c.save(); c.transform(1, .5, 0, 1, a, b); c.fillStyle = '#fff'; c.font = `700 ${15 * k}px "Baloo 2",system-ui`; c.fillText('Dellivery', 0, 6 * k); c.restore();
    }
    return this.sprites[key] = { s, ax, ay, W, H, k };
  }

  place() {
    if (!this.chats || !this.homes) return;
    const narrow = this.w < 700, ok = this.homes.filter(h => h.px > (narrow ? 26 : this.w * .4) && h.px < this.w - 34 && h.py > (narrow ? this.h * .42 : 62) && h.py < this.h - 34 && !(Math.abs(h.px - this.hubAt[0]) < 105 * this.k0 && Math.abs(h.py - this.hubAt[1]) < 80 * this.k0)).sort((a, b) => a.r - b.r);
    const used = [], old = new Map(this.pins.map(p => [p.chat.id, p]));
    for (const h of ok) { if (used.every(u => Math.hypot(u.px - h.px, (u.py - h.py) * 1.6) > (narrow ? 50 : 66))) used.push(h); if (used.length >= 26) break; }
    const rank = { attention: 0, saving: 1, rescued: 2, open: 3, returned: 4, stopped: 5 }, by = {};
    for (const x of this.chats) (by[x.kind] ||= []).push(x);
    // Take turns between the statuses, so a small town still shows each kind.
    const order = [], lists = Object.keys(by).sort((a, b) => rank[a] - rank[b]).map(k => [...by[k]]);
    while (lists.some(l => l.length)) lists.forEach(l => l.length && order.push(l.shift()));
    this.pins = used.slice(0, order.length).map((h, i) => ({ h, chat: order[i], born: old.get(order[i].id)?.born ?? this.t + i * .07, z: h.x + h.y + 1.05 }));
  }
  sky(mode) { this.mode = mode; this.layout(); }
  // A chat that has just been rescued gets a delivery and fireworks of its own.
  cheer(ids) { for (const id of ids) { const p = this.pins.find(x => x.chat.id === id); if (p && !this.still) for (let i = 0; i < 3; i++) this.flights.push({ p, u: -i * .22, big: true }); } }
  set(chats) { const key = chats.map(c => c.id + c.kind).join(); if (key === this.key) return; this.key = key; const was = new Map((this.chats || []).map(c => [c.id, c.kind])); this.chats = chats; this.place(); this.dirty = true; const won = chats.filter(c => c.kind === 'rescued' && was.has(c.id) && was.get(c.id) !== 'rescued').map(c => c.id); this.cheer(won); return won; }

  move(e) {
    if (this.grip) {
      const dx = (e.clientX - this.grip[0]) / this.T, dy = 2 * (e.clientY - this.grip[1]) / this.T; if (!this.dragged && Math.hypot(e.clientX - this.grip[0], e.clientY - this.grip[1]) < 5) return;
      this.dragged = true; this.grip = [e.clientX, e.clientY]; this.canvas.classList.add('held'); this.tip.hidden = true; this.onDrag?.(); this.goTo({ x: this.cam.x - (dx + dy) / 2, y: this.cam.y - (dy - dx) / 2 }, 0); return;
    }
    const r = this.canvas.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top; this.mx = (x / r.width - .5) * -22; this.my = (y / r.height - .5) * -14;
    this.hover = [...this.pins].reverse().find(p => p.sx && Math.hypot(p.sx - x, p.sy - y) < 19) || null; this.canvas.style.cursor = this.hover ? 'pointer' : 'grab'; this.dirty = true;
    if (this.hover) { this.tip.textContent = this.hover.chat.label; this.tip.hidden = false; this.tip.style.left = Math.max(110, Math.min(this.w - 110, this.hover.sx)) + 'px'; this.tip.style.top = this.hover.sy - 26 + 'px'; } else this.tip.hidden = true;
  }

  vehicle(c, v) {
    const P = this.P.bind(this), a = v.at, off = v.dir > 0 ? .56 : .2, X = v.axis === 'x', dims = { van: [.62, .26], car: [.44, .24], auto: [.36, .22], scooter: [.3, .1] }[v.kind];
    const x = X ? a : v.lane + off, y = X ? v.lane + off : a, w = X ? dims[0] : dims[1], d = X ? dims[1] : dims[0], b = (u, s, uw, sw, z, h, col) => X ? this.box(c, P, x + u, y + s, uw, sw, z, h, col) : this.box(c, P, x + s, y + u, sw, uw, z, h, col);
    c.fillStyle = '#1f332e22'; const [gx, gy] = P(x + w / 2, y + d / 2); c.beginPath(); c.ellipse(gx, gy, 15 * this.k * (dims[0] + .3), 6 * this.k * (dims[0] + .5), X ? .46 : -.46, 0, 7); c.fill();
    const L = dims[0], S = dims[1], front = v.dir > 0;
    if (v.kind === 'van') { b(0, 0, L, S, 2, 6, ['#fff', '#eef4ef', '#dbe6df']); b(front ? 0 : L * .3, 0, L * .7, S, 8, 9, ['#2f8b6d', '#1c7a5e', '#136049']); b(front ? L * .72 : 0, 0, L * .28, S, 8, 6, ['#fff', '#a9c8ee', '#8fb4e4']); }
    else if (v.kind === 'car') { b(0, 0, L, S, 2, 5, [v.tint, v.tint, '#0002']); b(0, 0, L, S, 2, 5, ['#fff3', '#fff2', '#0001']); b(L * .2, .02, L * .55, S - .04, 7, 5, [v.tint, '#d4e4f8', '#b5cdef']); }
    else if (v.kind === 'auto') { b(0, 0, L, S, 2, 6, ['#2f8f6b', '#2f8f6b', '#247656']); b(.02, .01, L - .05, S - .02, 8, 8, ['#f6cb55', '#4d5d57', '#3f4e49']); b(0, 0, L, S, 15, 3, ['#f6cb55', '#eebb3c', '#d9a52b']); }
    else { b(0, 0, L, S, 2, 4, ['#33433d', '#33433d', '#26332e']); b(front ? 0 : L * .6, -.02, L * .42, S + .05, 7, 8, ['#efc88f', '#d9a261', '#c48a48']); const [px, py] = P(x + w / 2, y + d / 2, 6); c.fillStyle = v.tint; c.beginPath(); c.ellipse(px, py - 6 * this.k, 3.6 * this.k, 6 * this.k, 0, 0, 7); c.fill(); c.fillStyle = '#0f5a45'; c.beginPath(); c.arc(px, py - 14 * this.k, 3.8 * this.k, 0, 7); c.fill(); }
  }

  parcel(c, x, y, s, a = 0) { c.save(); c.translate(x, y); c.rotate(a); c.scale(s, s); this.poly(c, [[0, -9], [11, -3.5], [11, 7], [0, 12.500], [-11, 7], [-11, -3.5]], '#d9a261'); this.poly(c, [[0, -9], [11, -3.5], [0, 2], [-11, -3.5]], '#efc88f'); this.poly(c, [[0, 2], [11, -3.5], [11, 7], [0, 12.5]], '#c48a48'); this.poly(c, [[-5.5, -6.2], [5.5, -.7], [5.5, 3], [2.5, 4.3], [2.5, .8], [-8.5, -4.8]], '#fbeccf'); c.restore(); }

  pin(c, p) {
    const [x, y0] = this.P(p.h.x + .5, p.h.y + .5, p.h.kind === 'flat' ? 50 + p.h.v * 7 : 48), age = this.t - p.born; if (age < 0 && !this.still) return;
    const grow = this.still ? 1 : age > .6 ? 1 : 1 + 2.2 * (age / .6 - 1) ** 3 + 1.2 * (age / .6 - 1) ** 2, C = City.kinds[p.chat.kind], urgent = p.chat.kind === 'attention', y = y0 - (urgent ? Math.abs(Math.sin(this.t * 3.4)) * 7 : Math.sin(this.t * 1.7 + p.h.r * 9) * 2);
    p.sx = x + this.cx; p.sy = y - 15 * this.k + this.cy; const s = Math.max(0.01, grow) * (this.hover?.chat.id === p.chat.id || this.star === p.chat.id ? 1.25 : 1) * Math.min(1.45, Math.max(.85, this.k));
    if (urgent) { const q = (this.t * .8 + p.h.r) % 1; c.strokeStyle = C.color; c.globalAlpha = 1 - q; c.lineWidth = 2; c.beginPath(); c.ellipse(x, y0 + 4, 8 + 22 * q, 4 + 11 * q, 0, 0, 7); c.stroke(); c.globalAlpha = 1; }
    c.save(); c.translate(x, y); c.scale(s, s); c.fillStyle = C.color; c.strokeStyle = '#fff'; c.lineWidth = 2.4; c.beginPath(); c.moveTo(0, 0); c.bezierCurveTo(-5, -6, -12.5, -9, -12.5, -17); c.arc(0, -17, 12.5, Math.PI, 0); c.bezierCurveTo(12.5, -9, 5, -6, 0, 0); c.closePath(); c.stroke(); c.fill();
    c.strokeStyle = '#fff'; c.lineWidth = 2.6; c.lineCap = c.lineJoin = 'round'; c.beginPath(); for (const seg of C.glyph) seg.forEach((q, i) => i ? c.lineTo(...q) : c.moveTo(...q)); c.stroke(); c.restore();
  }

  draw(dt) {
    const c = this.c; if (!this.w) return; if (this.flown) this.travel(dt); const k = this.still ? 1 : .07; this.cx += (this.mx - this.cx) * k; this.cy += (this.my - this.cy) * k;
    c.setTransform(this.d, 0, 0, this.d, 0, 0); c.drawImage(this.base, this.cx - 30, this.cy - 30, this.w + 60, this.h + 60); c.save(); c.translate(this.cx, this.cy);
    const R = 21; for (const v of this.cars) { if (!this.still) v.at += v.dir * v.speed * dt; if (v.at > R) v.at = -R; if (v.at < -R) v.at = R; }
    const list = [...this.things, ...this.cars.map(v => ({ car: v, z: v.lane + v.at + .7 }))].sort((a, b) => a.z - b.z);
    for (const o of list) {
      if (o.car) { const [x, y] = o.car.axis === 'x' ? this.P(o.car.at, o.car.lane) : this.P(o.car.lane, o.car.at); if (x > -60 && x < this.w + 60 && y > -40 && y < this.h + 60) this.vehicle(c, o.car); continue; }
      const s = this.sprite(o.kind, o.v ?? 0), [x, y] = this.P(o.x, o.y); const f = this.k / s.k; c.drawImage(s.s, x - s.ax * f, y - s.ay * f, s.W * f, s.H * f);
    }
    if (this.night) { c.save(); c.globalCompositeOperation = 'multiply'; c.fillStyle = '#aeaadf'; c.fillRect(-40, -40, this.w + 80, this.h + 80); c.restore(); }
    const homes = this.pins.filter(p => p.chat.kind === 'rescued');
    if (!this.still && homes.length && this.t > (this.next || .8)) { this.next = this.t + 1.5; const p = homes[Math.floor(Math.random() * homes.length)]; this.flights.push({ p, u: 0 }); }
    for (const p of [...this.pins].sort((a, b) => a.z - b.z)) this.pin(c, p);
    const [hx, hy] = this.P(2, 1.4, 60);
    this.flights = this.flights.filter(f => {
      f.u += dt / 1.7; if (f.u < 0) return true; const [tx, ty] = this.P(f.p.h.x + .5, f.p.h.y + .5, 34), mxx = (hx + tx) / 2, my = Math.min(hy, ty) - 95 * this.k, at = u => [(1 - u) ** 2 * hx + 2 * u * (1 - u) * mxx + u * u * tx, (1 - u) ** 2 * hy + 2 * u * (1 - u) * my + u * u * ty];
      c.fillStyle = '#2f8f6b'; for (let i = 1; i < 9; i++) { const u = f.u - i * .035; if (u > 0) { const [a, b] = at(u); c.globalAlpha = .55 - i * .055; c.beginPath(); c.arc(a, b, 2.6 - i * .2, 0, 7); c.fill(); } } c.globalAlpha = 1;
      if (f.u < 1) { const [a, b] = at(f.u); this.parcel(c, a, b, .95 * Math.max(.8, this.k), Math.sin(f.u * 9) * .3); return true; } this.bursts.push({ h: f.p.h, dx: 0, dy: 0, u: 0 }); if (f.big) for (let i = 0; i < 4; i++) this.bursts.push({ h: f.p.h, dx: (Math.random() - .5) * 130, dy: -40 - Math.random() * 90, u: -i * .3, big: 1 }); return false; });
    this.bursts = this.bursts.filter(b => { b.u += dt / .8; if (b.u >= 1) return false; if (b.u < 0) return true; const [bx, by] = this.P(b.h.x + .5, b.h.y + .5, 34), many = b.big ? 22 : 12; for (let i = 0; i < many; i++) { const a = i / many * 6.283, r = (b.big ? 62 : 34) * (1 - (1 - b.u) ** 3); c.globalAlpha = 1 - b.u; c.fillStyle = ['#2f8f6b', '#5b83d6', '#f0bd62', '#a06cc8'][i % 4]; c.beginPath(); c.arc(bx + b.dx + Math.cos(a) * r, by + b.dy + Math.sin(a) * r * .8 + b.u * b.u * 16, (b.big ? 4.6 : 3.2) * (1 - b.u * .5), 0, 7); c.fill(); } c.globalAlpha = 1; return true; });
    c.fillStyle = '#fff'; for (let i = 0; i < 3; i++) { const x = ((this.t * (7 + i * 3) + i * this.w * .4) % (this.w + 320)) - 160, y = 24 + i * 34; c.globalAlpha = this.night ? .22 : .5; for (const [dx, dy, r] of [[0, 0, 20], [24, -8, 25], [52, 0, 19], [26, 6, 22]]) { c.beginPath(); c.ellipse(x + dx, y + dy, r, r * .62, 0, 0, 7); c.fill(); } } c.globalAlpha = 1; this.air(c, dt); c.restore();
  }

  // A balloon, a few birds, and rain when it is switched on.
  air(c) {
    const W = this.w, H = this.h, x = ((this.t * 9 + W * .75) % (W + 260)) - 130, y = 66 + Math.sin(this.t * .5) * 12, s = Math.max(.75, this.k0);
    if (this.mode !== 'rain') {
      c.save(); c.translate(x, y); c.scale(s, s); const cols = ['#e2675c', '#fbead4', '#5b83d6', '#fbead4', '#2f8f6b']; for (let i = 0; i < 5; i++) { const a = 30 * (1 - i * .4), b = 30 * (1 - (i + 1) * .4); c.fillStyle = cols[i]; c.beginPath(); c.moveTo(0, -32); c.bezierCurveTo(a * 1.25, -32, a * 1.25, 6, a * .28, 24); c.lineTo(b * .28, 24); c.bezierCurveTo(b * 1.25, 6, b * 1.25, -32, 0, -32); c.fill(); }
      c.strokeStyle = '#8a6a45'; c.lineWidth = 1.2; c.beginPath(); c.moveTo(-7, 24); c.lineTo(-5, 34); c.moveTo(7, 24); c.lineTo(5, 34); c.stroke(); this.parcel(c, 0, 40, .62); c.restore();
      if (!this.night) { c.strokeStyle = '#4d5d57'; c.lineWidth = 1.8; c.lineCap = 'round'; for (let i = 0; i < 5; i++) { const bx = W + 60 - ((this.t * 34 + i * 26) % (W + 240)), by = 44 + Math.abs(i - 2) * 13 + Math.sin(this.t + i) * 5, f = 4 + Math.sin(this.t * 9 + i) * 3; c.beginPath(); c.moveTo(bx - 8, by - f); c.quadraticCurveTo(bx - 3, by - f - 1, bx, by); c.quadraticCurveTo(bx + 3, by - f - 1, bx + 8, by - f); c.stroke(); } }
      return;
    }
    c.fillStyle = '#5b708f3d'; c.fillRect(-40, -40, W + 80, H + 80); c.strokeStyle = '#f2f7fcc9'; c.lineWidth = 1.5; c.lineCap = 'round'; c.beginPath();
    for (let i = 0; i < W / 7; i++) { const u = (this.t * (1.5 + (i % 5) * .12) + City.hash(i, 3)) % 1, rx = City.hash(i, 9) * (W + 80) - u * 34, ry = u * (H + 60) - 30; c.moveTo(rx, ry); c.lineTo(rx - 3, ry + 13); } c.stroke();
    c.strokeStyle = '#ffffffa8'; c.lineWidth = 1; for (let i = 0; i < W / 22; i++) { const u = (this.t * 1.3 + City.hash(i, 21)) % 1, n = Math.floor(this.t * 1.3 + City.hash(i, 21)); c.globalAlpha = 1 - u; c.beginPath(); c.ellipse(City.hash(i, n) * W, City.hash(n, i + 5) * H, 9 * u, 4.500 * u, 0, 0, 7); c.stroke(); } c.globalAlpha = 1;
  }
}
City.kinds = {
  rescued: { color: '#2f8f6b', name: 'Rescued', glyph: [[[-5, -17], [-1.5, -13], [5.5, -21]]] }, open: { color: '#5b83d6', name: 'Waiting for the customer', glyph: [[[-5, -17], [-5, -17]], [[0, -17], [0, -17]], [[5, -17], [5, -17]]] },
  attention: { color: '#d98a2b', name: 'Needs a person', glyph: [[[0, -23], [0, -16]], [[0, -11.5], [0, -11.5]]] }, saving: { color: '#a06cc8', name: 'Saving to the TMS', glyph: [[[0, -23], [0, -17], [4, -14]]] },
  returned: { color: '#c4554d', name: 'Going back', glyph: [[[5, -17], [-5, -17]], [[-1.5, -21], [-5, -17], [-1.5, -13]]] }, stopped: { color: '#6f7f78', name: 'Closed or opted out', glyph: [[[-4, -21], [4, -13]], [[4, -21], [-4, -13]]] },
};
