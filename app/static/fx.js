// Confetti for good news. Shared by the console and the customer chat. It draws nothing when animations are off.
const Fx = (() => {
  const colors = ['#2f8f6b', '#5b83d6', '#f0bd62', '#a06cc8', '#f0876a', '#7cc4a0']; let cv = null, bits = [], last = 0;
  const off = () => document.body.classList.contains('still') || (!document.getElementById('motion') && matchMedia('(prefers-reduced-motion: reduce)').matches);
  function loop(t) {
    const dt = Math.min(.04, (t - last) / 1000), c = cv.getContext('2d'), d = devicePixelRatio || 1; last = t; c.setTransform(d, 0, 0, d, 0, 0); c.clearRect(0, 0, innerWidth, innerHeight);
    bits = bits.filter(b => {
      b.t += dt; if (b.t > b.life || b.y > innerHeight + 40) return false; b.vy += 640 * dt; b.vx *= 1 - .9 * dt; b.vy *= 1 - .7 * dt; b.x += (b.vx + Math.sin(b.t * 5 + b.a) * 26) * dt; b.y += b.vy * dt; b.a += b.spin * dt;
      c.save(); c.globalAlpha = Math.min(1, (b.life - b.t) * 2); c.translate(b.x, b.y); c.rotate(b.a); c.fillStyle = b.color;
      if (b.kind === 0) c.fillRect(-b.r, -b.r * .5 * Math.cos(b.t * 9 + b.r), b.r * 2, b.r * Math.cos(b.t * 9 + b.r)); else if (b.kind === 1) { c.beginPath(); c.arc(0, 0, b.r * .7, 0, 7); c.fill(); }
      else { c.scale(b.r / 9, b.r / 9); for (const [f, p] of [['#d9a261', 'M0-11 12-5V8L0 14-12 8V-5z'], ['#efc88f', 'M0-11 12-5 0 1-12-5z'], ['#c48a48', 'M0 1v13L12 8V-5z']]) { c.fillStyle = f; c.fill(new Path2D(p)); } }
      c.restore(); return true;
    });
    if (bits.length) requestAnimationFrame(loop); else { cv.remove(); cv = null; }
  }
  return {
    off,
    burst(x, y, n = 90, power = 620) {
      if (off()) return;
      for (let i = 0; i < n; i++) { const a = -Math.PI / 2 + (Math.random() - .5) * 2.5, v = power * (.35 + Math.random() * .75); bits.push({ x, y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, a: Math.random() * 6, spin: (Math.random() - .5) * 12, r: 4 + Math.random() * 6, color: colors[i % colors.length], kind: i % 9 === 0 ? 2 : i % 3 ? 0 : 1, t: 0, life: 1.8 + Math.random() * 1.2 }); }
      if (cv) return; cv = document.createElement('canvas'); cv.setAttribute('aria-hidden', 'true'); cv.style.cssText = 'position:fixed;inset:0;width:100%;height:100%;pointer-events:none;z-index:200'; const d = devicePixelRatio || 1; cv.width = innerWidth * d; cv.height = innerHeight * d;
      (document.querySelector('dialog[open]') || document.body).append(cv); last = performance.now(); requestAnimationFrame(loop);
    },
    from(node, n, power) { const r = node.getBoundingClientRect(); this.burst(r.left + r.width / 2, r.top + r.height * .45, n, power); },
  };
})();
