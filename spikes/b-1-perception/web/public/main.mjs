// B-1 spike page: feeds frames (fixture or live webcam) to the perception worker, one in flight,
// runs a rAF draw loop as a render-rate proxy, and reduces everything to aggregate numbers in memory.
// Nothing is stored: no web storage, no downloads, no canvas export. window.__b1 holds only aggregates.
const q = new URLSearchParams(location.search);
const cfg = {
  source: q.get('source') || 'fixture', delegate: (q.get('delegate') || 'CPU').toUpperCase(),
  pose: q.get('pose') || 'full', hands: q.get('hands') === '1', seg: q.get('seg') || null,
  duration: Number(q.get('duration') || 30), warmup: Number(q.get('warmup') || 30),
  fixture: q.get('fixture') || 'nasa_meir_full_length.jpg', still: Number(q.get('still') || 20), countdown: Number(q.get('countdown') || 5),
};
const W = 1280, H = 720;
const CORE12 = ['left_shoulder', 'right_shoulder', 'left_elbow', 'right_elbow', 'left_wrist', 'right_wrist',
  'left_hip', 'right_hip', 'left_knee', 'right_knee', 'left_ankle', 'right_ankle'];
const msg = (s) => { document.getElementById('msg').textContent = s; };
const view = document.getElementById('view').getContext('2d');
window.__b1 = { state: 'starting', cfg, visibilityChanges: 0, visibleAtStart: document.visibilityState };
document.addEventListener('visibilitychange', () => { window.__b1.visibilityChanges++; });

// ------------------------------------------------------------------ stats
function pct(a) {
  if (!a.length) return { n: 0 };
  const s = [...a].sort((x, y) => x - y), r = (v) => Math.round(v * 1000) / 1000;
  const at = (p) => { const i = (s.length - 1) * p / 100, lo = Math.floor(i), hi = Math.ceil(i); return s[lo] + (s[hi] - s[lo]) * (i - lo); };
  return { n: s.length, mean: r(s.reduce((x, y) => x + y, 0) / s.length), min: r(s[0]), max: r(s[s.length - 1]), p50: r(at(50)), p95: r(at(95)), p99: r(at(99)) };
}
const median = (a) => { const s = [...a].sort((x, y) => x - y), m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };
const r3 = (v) => Math.round(v * 1000) / 1000;
const variance = (a) => { const m = a.reduce((x, y) => x + y, 0) / a.length; return a.reduce((x, y) => x + (y - m) ** 2, 0) / a.length; };

class Quality { // same semantics as py/common.py QualityAccumulator
  constructor(th) { this.th = th; this.frames = 0; this.noPerson = 0; this.low = 0; this.lowBy = {}; this.series = {}; this.torso = []; this.hands = [0, 0, 0]; this.tr = new Map(); for (const k of CORE12) { this.series[k] = []; this.lowBy[k] = 0; } }
  add(idx, pts, nh, transform) {
    this.frames++; if (nh !== null && nh !== undefined) this.hands[Math.min(nh, 2)]++;
    if (transform) this.tr.set(idx, transform);
    if (!pts) { this.noPerson++; return; }
    const ls = pts.left_shoulder, rs = pts.right_shoulder, lh = pts.left_hip, rh = pts.right_hip;
    const tl = Math.hypot((ls[0] + rs[0] - lh[0] - rh[0]) / 2, (ls[1] + rs[1] - lh[1] - rh[1]) / 2); if (tl > 1) this.torso.push(tl);
    for (const k of CORE12) { const [x, y, c] = pts[k]; if (c < this.th) { this.low++; this.lowBy[k]++; continue; } this.series[k].push([idx, x, y]); }
  }
  summary(stillUntil) {
    const torso = this.torso.length ? median(this.torso) : null, n = this.frames;
    const out = { framesEvaluated: n, noPersonFrames: this.noPerson, noPersonRate: n ? r3(this.noPerson / n) : null,
      core12LowConfidenceRate: n ? r3(this.low / (12 * n)) : null, core12LowConfidenceRateWorstJoint: n ? r3(Math.max(...Object.values(this.lowBy)) / n) : null,
      confidenceThreshold: this.th, torsoLengthPxMedian: torso ? Math.round(torso * 10) / 10 : null };
    const hn = this.hands.reduce((a, b) => a + b, 0); if (hn) out.handsDetectedRate = { 0: r3(this.hands[0] / hn), 1: r3(this.hands[1] / hn), 2: r3(this.hands[2] / hn) };
    const acc = [];
    for (const s of Object.values(this.series)) {
      let sum = 0, cnt = 0;
      for (let i = 2; i < s.length; i++) if (s[i][0] - s[i - 1][0] === 1 && s[i - 1][0] - s[i - 2][0] === 1) {
        const dx = s[i][1] - 2 * s[i - 1][1] + s[i - 2][1], dy = s[i][2] - 2 * s[i - 1][2] + s[i - 2][2]; sum += dx * dx + dy * dy; cnt++; }
      if (cnt >= 3) acc.push(Math.sqrt(sum / cnt));
    }
    if (acc.length) { out.jitterAccelRmsPx = { medianOverJoints: r3(median(acc)), maxOverJoints: r3(Math.max(...acc)), joints: acc.length };
      if (torso) out.jitterAccelRmsTorsoPct = { medianOverJoints: r3(100 * median(acc) / torso), maxOverJoints: r3(100 * Math.max(...acc) / torso) }; }
    if (stillUntil != null) {
      const sd = [];
      for (const s of Object.values(this.series)) { const a = s.filter((p) => p[0] < stillUntil); if (a.length >= 10) sd.push(Math.sqrt(variance(a.map((p) => p[1])) + variance(a.map((p) => p[2])))); }
      if (sd.length) { out.stillPhaseStdPx = { medianOverJoints: r3(median(sd)), maxOverJoints: r3(Math.max(...sd)), joints: sd.length };
        if (torso) out.stillPhaseStdTorsoPct = { medianOverJoints: r3(100 * median(sd) / torso), maxOverJoints: r3(100 * Math.max(...sd) / torso) }; }
    }
    if (this.tr.size) {
      const resid = (lag) => { const res = [];
        for (const s of Object.values(this.series)) { const xs = [], ys = [];
          for (const [idx, x, y] of s) { const t = this.tr.get(idx - lag); if (!t || idx < 40) continue; xs.push((x - t[1]) / t[0]); ys.push((y - t[2]) / t[0]); }
          if (xs.length >= 10) res.push(Math.sqrt(variance(xs) + variance(ys))); }
        return res; };
      let best = null, bestR = null; const r0 = resid(0);
      for (let L = 0; L < 16; L++) { const r = resid(L); if (r.length && (best === null || median(r) < median(bestR))) { best = L; bestR = r; } }
      if (bestR) {
        out.fixtureResidualStdPxAtLag0 = r0.length ? { medianOverJoints: r3(median(r0)), maxOverJoints: r3(Math.max(...r0)) } : null;
        out.fixtureEstimatedLag = { lagFrames: best, ms: Math.round(best * 1000 / 30 * 10) / 10, note: "frames of the fixture's 30 fps timestamp clock; 0 = no measurable lag" };
        out.fixtureResidualStdPx = { medianOverJoints: r3(median(bestR)), maxOverJoints: r3(Math.max(...bestR)), joints: bestR.length, atLagFrames: best };
        if (torso) out.fixtureResidualStdTorsoPct = { medianOverJoints: r3(100 * median(bestR) / torso), maxOverJoints: r3(100 * Math.max(...bestR) / torso) };
      }
    }
    for (const k of CORE12) this.series[k] = []; this.tr.clear(); // discard in-memory series
    return out;
  }
}

// ------------------------------------------------------------------ sources
class FixtureSource { // same deterministic motion as py/common.py FixtureSource (no added noise)
  async open() {
    const img = await createImageBitmap(await (await fetch(`/fixtures/${cfg.fixture}`)).blob());
    this.bh = 640; this.bw = Math.round(img.width * 640 / img.height);
    this.base = await createImageBitmap(img, { resizeWidth: this.bw, resizeHeight: this.bh, resizeQuality: 'high' });
    this.canvas = new OffscreenCanvas(W, H); this.ctx = this.canvas.getContext('2d'); this.i = 0;
  }
  transform(i) { const t = i / 30, s = 1 + 0.05 * Math.sin(2 * Math.PI * t / 7), cx = W / 2 + 120 * Math.sin(2 * Math.PI * t / 5), cy = H / 2 + 10 * Math.sin(2 * Math.PI * t / 3);
    return [s, cx - s * this.bw / 2, cy - s * this.bh / 2]; }
  async grab() { const tr = this.transform(this.i); const c = this.ctx; c.fillStyle = 'rgb(200,200,200)'; c.fillRect(0, 0, W, H);
    c.drawImage(this.base, tr[1], tr[2], this.bw * tr[0], this.bh * tr[0]);
    const bmp = await createImageBitmap(this.canvas); const out = { bmp, ts: this.i * 1000 / 30, idx: this.i, transform: tr }; this.i++; return out; }
  drawable() { return this.canvas; }
}
class LiveSource {
  async open() {
    this.stream = await navigator.mediaDevices.getUserMedia({ video: { width: { ideal: W }, height: { ideal: H }, frameRate: { ideal: 30 } }, audio: false });
    this.video = document.createElement('video'); this.video.muted = true; this.video.playsInline = true; this.video.srcObject = this.stream; await this.video.play();
    const s = this.stream.getVideoTracks()[0].getSettings(); this.settings = { width: s.width, height: s.height, frameRate: s.frameRate };
    this.t0 = performance.now(); this.i = 0; this.lastTime = -1;
  }
  async grab() { // wait for a new video frame (no duplicates)
    if (this.video.currentTime === this.lastTime) await new Promise((r) => this.video.requestVideoFrameCallback(() => r()));
    this.lastTime = this.video.currentTime;
    const bmp = await createImageBitmap(this.video); return { bmp, ts: performance.now() - this.t0, idx: this.i++, transform: null };
  }
  drawable() { return this.video; }
  close() { this.stream.getTracks().forEach((t) => t.stop()); }
}

// ------------------------------------------------------------------ main
async function main() {
  const worker = new Worker('/worker.mjs');
  const pending = new Map(); let nextId = 0;
  worker.onmessage = (e) => { const m = e.data; const cb = pending.get(m.type === 'result' ? m.id : m.type); if (cb) { pending.delete(m.type === 'result' ? m.id : m.type); cb(m); } else if (m.type === 'error') { window.__b1.error = m.error; } };
  const call = (key, payload, transfer) => new Promise((res, rej) => { pending.set(key, (m) => (m.type === 'error' ? rej(new Error(m.error)) : res(m))); worker.postMessage(payload, transfer || []); });
  worker.addEventListener('message', (e) => { if (e.data.type === 'error') for (const [k, cb] of pending) { pending.delete(k); cb(e.data); } });

  const ready = await call('ready', { type: 'init', cfg });
  window.__b1.worker = ready.info;
  const src = cfg.source === 'live' ? new LiveSource() : new FixtureSource();
  await src.open();
  if (src.settings) window.__b1.camera = src.settings;

  // render-rate proxy: draw the current source frame every rAF on the main thread
  const frameIntervals = []; let lastRaf = null, rafOn = true, measuring = false;
  const raf = (now) => { if (!rafOn) return; try { view.drawImage(src.drawable(), 0, 0, W, H); } catch {} if (measuring && lastRaf !== null) frameIntervals.push(now - lastRaf); lastRaf = now; requestAnimationFrame(raf); };
  requestAnimationFrame(raf);

  const step = async () => {
    const t0 = performance.now(); const f = await src.grab(); const t1 = performance.now();
    const id = nextId++; const r = await call(id, { type: 'frame', id, bitmap: f.bmp, ts: f.ts, transform: f.transform }, [f.bmp]);
    const t2 = performance.now(); return { f, r, grab: t1 - t0, roundTrip: t2 - t1, pageTotal: t2 - t0 };
  };

  if (cfg.source === 'live') {
    const end = performance.now() + cfg.countdown * 1000;
    while (performance.now() < end) { msg(`ATTENDED RUN starting in ${Math.ceil((end - performance.now()) / 1000)} s: stand still, whole body in view`); await new Promise((r) => setTimeout(r, 200)); }
  }
  msg('warming up');
  for (let i = 0; i < cfg.warmup; i++) await step();

  const q = new Quality(0.5); const stage = {}; let n = 0, stillIdx = null;
  const add = (k, v) => (stage[k] ||= []).push(v);
  measuring = true; window.__b1.state = 'running';
  const tStart = performance.now();
  while (performance.now() - tStart < cfg.duration * 1000) {
    const el = (performance.now() - tStart) / 1000;
    if (cfg.source === 'live') {
      if (stillIdx === null && el >= cfg.still) stillIdx = n;
      msg(stillIdx === null ? `STAND STILL (${Math.ceil(cfg.still - el)} s)` : `MOVE naturally (${Math.ceil(cfg.duration - el)} s left)`);
    } else msg(`running ${el.toFixed(0)} / ${cfg.duration} s`);
    const s = await step();
    for (const [k, v] of Object.entries(s.r.t)) add(k, v);
    add('grabAndBitmap', s.grab); add('roundTripToWorker', s.roundTrip); add('pageTotal', s.pageTotal);
    add('messagingOverhead', s.roundTrip - s.r.t.total);
    q.add(n, s.r.pts, s.r.nh, cfg.source === 'fixture' ? s.f.transform : null);
    n++;
  }
  const wall = (performance.now() - tStart) / 1000;
  measuring = false; rafOn = false;
  await call('closed', { type: 'close' });
  if (src.close) src.close();
  const latency = {}; for (const [k, v] of Object.entries(stage)) latency[k] = pct(v);
  const fi = pct(frameIntervals);
  Object.assign(window.__b1, {
    framesProcessed: n, wallSeconds: Math.round(wall * 100) / 100, throughputFps: Math.round(n / wall * 100) / 100,
    latencyMs: latency, sustainableRateFromP50Hz: Math.round(10000 / latency.total.p50) / 10,
    mainThreadRaf: { note: 'rAF loop drawing the source frame to a 2D canvas on the main thread: a render-rate PROXY, not the Three.js renderer (B-4)', fps: fi.n ? Math.round(1000 / fi.mean * 10) / 10 : null, frameIntervalMs: fi, framesOver33ms: frameIntervals.filter((x) => x > 33.4).length },
    quality: q.summary(cfg.source === 'live' ? stillIdx : null), stillPhaseFrames: cfg.source === 'live' ? stillIdx : undefined,
    state: 'done',
  });
  msg('done');
}
main().catch((e) => { window.__b1.state = 'error'; window.__b1.error = String(e && e.stack || e).slice(0, 800); msg('error: ' + e); });
