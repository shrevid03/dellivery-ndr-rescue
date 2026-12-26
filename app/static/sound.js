// Music and effects for the story film, made in the browser with Web Audio, so there is nothing to download.
// It stays silent until the viewer picks sound.
const Sound = (() => {
  let ac = null, out, music, fx, noise, timer = 0, beat = 0, next = 0, mood = null, hum = [];
  const hz = n => 440 * 2 ** ((n - 69) / 12);
  // [beats a minute, chords as midi notes, the pattern that walks each chord, how loud]
  const MOODS = {
    morning: [104, [[60, 64, 67, 72], [57, 60, 64, 69], [65, 69, 72, 77], [67, 71, 74, 79]], [0, 2, 1, 3, 2, 1, 3, 2], .9], quiet: [72, [[57, 60, 64, 69], [53, 57, 60, 65]], [0, -1, 2, -1, 1, -1, 3, -1], .6], sad: [58, [[57, 60, 64, 69], [55, 58, 62, 67], [53, 57, 60, 65], [52, 56, 59, 64]], [3, -1, 2, -1, 1, -1, 0, -1], .8],
    hello: [96, [[62, 66, 69, 74], [67, 71, 74, 79], [59, 62, 66, 71], [69, 73, 76, 81]], [0, 1, 2, 3, -1, 2, 3, 1], .8], storm: [80, [[50, 53, 57, 62], [48, 51, 55, 60]], [0, -1, 1, 0, -1, 2, -1, 1], .7], joy: [118, [[60, 64, 67, 72], [65, 69, 72, 77], [67, 71, 74, 79], [60, 67, 72, 76]], [0, 2, 3, 2, 1, 3, 2, 3], 1],
  };
  function start() {
    if (!ac) {
      const A = window.AudioContext || window.webkitAudioContext; if (!A) return false; ac = new A(); out = ac.createDynamicsCompressor(); out.connect(ac.destination); music = ac.createGain(); fx = ac.createGain(); music.gain.value = .5; fx.gain.value = .8; music.connect(out); fx.connect(out);
      noise = ac.createBuffer(1, ac.sampleRate * 2, ac.sampleRate); const d = noise.getChannelData(0); for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
    }
    ac.resume(); return true;
  }
  function env(g, t, a, peak, len) { g.gain.setValueAtTime(.0001, t); g.gain.linearRampToValueAtTime(peak, t + a); g.gain.exponentialRampToValueAtTime(.0001, t + len); }
  function tone(f, t, len, vol, type = 'sine', to = fx, slide = 0) { const o = ac.createOscillator(), g = ac.createGain(); o.type = type; o.frequency.setValueAtTime(f, t); if (slide) o.frequency.exponentialRampToValueAtTime(slide, t + len); env(g, t, .006, vol, len); o.connect(g).connect(to); o.start(t); o.stop(t + len + .05); }
  function hiss(t, len, vol, from, to, q = 1, type = 'bandpass') { const s = ac.createBufferSource(), f = ac.createBiquadFilter(), g = ac.createGain(); s.buffer = noise; s.loop = true; f.type = type; f.Q.value = q; f.frequency.setValueAtTime(from, t); f.frequency.exponentialRampToValueAtTime(to, t + len); env(g, t, Math.min(.12, len / 3), vol, len); s.connect(f).connect(g).connect(fx); s.start(t); s.stop(t + len + .05); }
  const pluck = (n, t, v) => { tone(hz(n), t, .9, .16 * v, 'triangle', music); tone(hz(n + 12), t, .35, .05 * v, 'sine', music); };
  function pad(chord, t, len, v) { for (const n of chord.slice(0, 3)) { const o = ac.createOscillator(), g = ac.createGain(); o.type = 'sine'; o.frequency.value = hz(n - 12); g.gain.setValueAtTime(.0001, t); g.gain.linearRampToValueAtTime(.055 * v, t + len * .3); g.gain.linearRampToValueAtTime(.0001, t + len * 1.1); o.connect(g).connect(music); o.start(t); o.stop(t + len * 1.15); } }
  function run() { if (!mood || ac.state !== 'running') return; const [bpm, chords, walk, v] = MOODS[mood], step = 30 / bpm; if (next < ac.currentTime) next = ac.currentTime + .05; while (next < ac.currentTime + .25) { const c = chords[(beat >> 3) % chords.length], i = walk[beat % 8]; if (beat % 8 === 0) pad(c, next, step * 8, v); if (i >= 0) pluck(c[i], next, v * (beat % 4 ? .7 : 1)); beat++; next += step; } }
  const play = {
    whoosh: t => hiss(t, .55, .3, 400, 2600), beep: t => { for (const d of [0, .2]) { tone(520, t + d, .14, .12, 'square'); tone(655, t + d, .14, .09, 'square'); } }, knock: t => { for (const d of [0, .17, .34]) { tone(170, t + d, .1, .6, 'sine', fx, 80); hiss(t + d, .05, .3, 900, 500); } },
    bell: t => { tone(hz(76), t, 1, .22); tone(hz(88), t, .5, .06); tone(hz(72), t + .42, 1.3, .22); tone(hz(84), t + .42, .6, .06); }, thud: t => { tone(120, t, .35, .9, 'sine', fx, 42); hiss(t, .16, .5, 700, 160); }, down: t => [67, 64, 60, 55].forEach((n, i) => tone(hz(n), t + i * .24, .5, .15, 'triangle')), cash: t => hiss(t, .4, .16, 3000, 900, 2),
    pop: t => tone(420, t, .13, .3, 'sine', fx, 920), chime: t => [72, 76, 79, 84].forEach((n, i) => { tone(hz(n), t + i * .085, .9, .17, 'triangle'); tone(hz(n + 12), t + i * .085, .5, .05); }), no: t => { tone(196, t, .2, .2, 'square'); tone(147, t + .19, .36, .2, 'square'); }, thunder: t => { hiss(t, 2, .85, 260, 50, .6, 'lowpass'); hiss(t, .25, .35, 1600, 300); },
    party: t => { [60, 64, 67, 72, 76, 79, 84].forEach((n, i) => tone(hz(n), t + i * .07, .8, .16, 'triangle')); for (let i = 0; i < 9; i++) hiss(t + .3 + i * .11 + Math.random() * .06, .14, .18, 2500 + Math.random() * 3000, 1200, 3); },
  };
  function bed(kind) { hum.forEach(n => { n.g.gain.linearRampToValueAtTime(0, ac.currentTime + .5); n.s.stop(ac.currentTime + .6); }); hum = []; if (!kind) return; const s = ac.createBufferSource(), f = ac.createBiquadFilter(), g = ac.createGain(); s.buffer = noise; s.loop = true; f.type = kind === 'rain' ? 'highpass' : 'lowpass'; f.frequency.value = kind === 'rain' ? 2400 : 130; g.gain.setValueAtTime(0, ac.currentTime); g.gain.linearRampToValueAtTime(kind === 'rain' ? .045 : .4, ac.currentTime + .6); s.connect(f).connect(g).connect(fx); s.start(); hum.push({ s, g }); }
  return {
    start, scene(m, b) { if (!ac) return; if (m !== mood) { mood = m; beat = 0; next = ac.currentTime + .12; } bed(b); clearInterval(timer); timer = setInterval(run, 60); }, bed: b => ac && bed(b), play: n => ac && ac.state === 'running' && play[n]?.(ac.currentTime + .01),
    duck: talking => ac && music.gain.linearRampToValueAtTime(talking ? .26 : .5, ac.currentTime + .3), hold: v => ac && (v ? ac.suspend() : ac.resume()), stop() { clearInterval(timer); mood = null; if (ac) { bed(null); setTimeout(() => !mood && ac.suspend(), 1500); } },
    state: () => ac && { state: ac.state, mood, beat },
  };
})();
