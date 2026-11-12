// Per-frame quality metrics computed from read-back particle positions (outside the timed section).
// B-5 spike code: not production code.

import { COLLIDER_STRIDE, packColliders, transformColliders } from './colliders';
import { type Pose, capsuleSdf, percentile } from './math';
import { EDGE_STRUCTURAL, FPS, PHASES, type SceneDef, pinTargets } from './scene';

export const EXPLOSION_SPEED = 20; // m/s
export const EXPLOSION_RADIUS = 2; // m from the body origin

export interface FrameSample {
  stepMs: number;
  readMs: number;
}

export interface QualityMetrics {
  nanFrames: number;
  exploded: boolean;
  explodedAtFrame: number | null;
  maxSpeed: number;
  penetrationMm: { max: number; p95FrameMax: number; meanFrameMax: number; byPhaseMax: Record<string, number> };
  /** (frame, particle) samples whose centre is > 10 mm inside the body (tunnelling candidates). */
  deepPenetrationSamples: number;
  /** Free particles still inside the body (> 1 mm) at the last frame: trapped after tunnelling. */
  trappedAtEnd: number;
  /** Structural-edge stretch: worst edge (max), and the mean positive stretch over all edges. */
  stretchPct: { max: number; p95FrameMax: number; meanEdgeMeanOverFrames: number; meanEdgeMaxOverFrames: number; byPhaseMax: Record<string, number> };
  pinErrorMm: number;
  jitter: {
    restRmsMmPerFrame: number;
    finalRestRmsMmPerFrame: number;
    noisyRmsMmPerFrame: number;
    noisyInputRmsMmPerFrame: number;
    noisyRatio: number;
  };
  pendantMaxSpeed: number | null;
}

/** Accumulates quality metrics frame by frame. */
export class MetricsAccumulator {
  private scene: SceneDef;
  private local: Float64Array;
  private world: Float64Array;
  private prev: Float32Array | null = null;
  private prevPins: Float32Array | null = null;
  private pins: Float32Array;
  private frameMaxPen: number[] = [];
  private frameMaxStretch: number[] = [];
  private frameMeanStretch: number[] = [];
  private penPhase: Record<string, number> = {};
  private stretchPhase: Record<string, number> = {};
  private nanFrames = 0;
  private exploded = false;
  private explodedAt: number | null = null;
  private maxSpeed = 0;
  private deep = 0;
  private trapped = 0;
  private pinErr = 0;
  private jit: Record<string, { sum: number; count: number }> = {};
  private pendantMaxSpeed = 0;
  private dt: number;
  private n = new Float64Array(3);

  constructor(scene: SceneDef, dt = 1 / FPS) {
    this.scene = scene;
    this.dt = dt;
    this.local = packColliders(scene.colliders);
    this.world = new Float64Array(this.local.length);
    this.pins = new Float32Array(scene.pinned.length * 3);
  }

  private addJit(key: string, v: number, c = 1): void {
    const j = (this.jit[key] ??= { sum: 0, count: 0 });
    j.sum += v;
    j.count += c;
  }

  /** f: frame index (0-based, after the step); pose: body pose used for this frame. */
  add(f: number, x: Float32Array, pose: Pose, isLast: boolean): void {
    const s = this.scene;
    const t = f / FPS;
    const phase = PHASES.find((p) => t >= p.t0 && t < p.t1)?.name ?? 'final-rest';
    transformColliders(this.local, pose, this.world);
    pinTargets(s, pose, this.pins);
    let maxPen = 0;
    let nan = false;
    let maxSpeed = 0;
    const w = this.world;
    for (let i = 0; i < s.n; i++) {
      const px = x[3 * i];
      const py = x[3 * i + 1];
      const pz = x[3 * i + 2];
      if (!Number.isFinite(px) || !Number.isFinite(py) || !Number.isFinite(pz)) {
        nan = true;
        continue;
      }
      if (Math.hypot(px - pose.p[0], py - 1.2 - pose.p[1], pz - pose.p[2]) > EXPLOSION_RADIUS) this.markExploded(f);
      if (this.prev) {
        const sp = Math.hypot(px - this.prev[3 * i], py - this.prev[3 * i + 1], pz - this.prev[3 * i + 2]) / this.dt;
        if (sp > maxSpeed) maxSpeed = sp;
        if (i === s.pendant && sp > this.pendantMaxSpeed) this.pendantMaxSpeed = sp;
      }
      if (s.isPinned[i]) continue;
      let sd = Infinity;
      for (let o = 0; o < w.length; o += COLLIDER_STRIDE) {
        const d = capsuleSdf(px, py, pz, w[o], w[o + 1], w[o + 2], w[o + 3], w[o + 4], w[o + 5], w[o + 6], this.n);
        if (d < sd) sd = d;
      }
      const pen = sd < 0 ? -sd : 0;
      if (pen > maxPen) maxPen = pen;
      if (pen > 0.01) this.deep++;
      if (isLast && pen > 0.001) this.trapped++;
    }
    // pins
    for (let j = 0; j < s.pinned.length; j++) {
      const i = s.pinned[j];
      const e = Math.hypot(x[3 * i] - this.pins[3 * j], x[3 * i + 1] - this.pins[3 * j + 1], x[3 * i + 2] - this.pins[3 * j + 2]);
      if (Number.isFinite(e) && e > this.pinErr) this.pinErr = e;
    }
    // stretch of structural edges (positive only: rope-type constraints may compress)
    let maxStretch = 0;
    let sumStretch = 0;
    let nStretch = 0;
    for (let e = 0; e < s.rest.length; e++) {
      if (s.edgeKind[e] !== EDGE_STRUCTURAL) continue;
      const a = s.edges[2 * e];
      const b = s.edges[2 * e + 1];
      const len = Math.hypot(x[3 * a] - x[3 * b], x[3 * a + 1] - x[3 * b + 1], x[3 * a + 2] - x[3 * b + 2]);
      const st = len / s.rest[e] - 1;
      if (st > maxStretch) maxStretch = st;
      if (Number.isFinite(st)) {
        sumStretch += st > 0 ? st : 0;
        nStretch++;
      }
    }
    // jitter windows: RMS per-frame displacement of free particles (mm/frame)
    if (this.prev) {
      let sum = 0;
      let cnt = 0;
      for (let i = 0; i < s.n; i++) {
        if (s.isPinned[i]) continue;
        const d2 =
          (x[3 * i] - this.prev[3 * i]) ** 2 + (x[3 * i + 1] - this.prev[3 * i + 1]) ** 2 + (x[3 * i + 2] - this.prev[3 * i + 2]) ** 2;
        sum += d2;
        cnt++;
      }
      const inWin = (a: number, b: number) => t >= a && t < b;
      if (inWin(2.5, 3)) this.addJit('rest', sum, cnt);
      if (inWin(12.5, 13.01)) this.addJit('final', sum, cnt);
      if (inWin(10.1, 12)) {
        this.addJit('noisy', sum, cnt);
        if (this.prevPins) {
          let ps = 0;
          for (let k = 0; k < this.pins.length; k += 3)
            ps += (this.pins[k] - this.prevPins[k]) ** 2 + (this.pins[k + 1] - this.prevPins[k + 1]) ** 2 + (this.pins[k + 2] - this.prevPins[k + 2]) ** 2;
          this.addJit('noisyInput', ps, this.pins.length / 3);
        }
      }
    }
    if (nan) {
      this.nanFrames++;
      this.markExploded(f);
    }
    if (maxSpeed > this.maxSpeed) this.maxSpeed = maxSpeed;
    if (maxSpeed > EXPLOSION_SPEED) this.markExploded(f);
    this.frameMaxPen.push(maxPen);
    this.frameMaxStretch.push(maxStretch);
    this.frameMeanStretch.push(nStretch ? sumStretch / nStretch : 0);
    this.penPhase[phase] = Math.max(this.penPhase[phase] ?? 0, maxPen);
    this.stretchPhase[phase] = Math.max(this.stretchPhase[phase] ?? 0, maxStretch);
    this.prev = x.slice();
    this.prevPins = this.pins.slice();
  }

  private markExploded(f: number): void {
    if (!this.exploded) {
      this.exploded = true;
      this.explodedAt = f;
    }
  }

  result(): QualityMetrics {
    const pen = [...this.frameMaxPen].sort((a, b) => a - b);
    const st = [...this.frameMaxStretch].sort((a, b) => a - b);
    const mm = (v: number) => Math.round(v * 1e4) / 10; // m -> mm, 0.1 mm resolution
    const pct = (v: number) => Math.round(v * 1e4) / 100; // ratio -> %, 0.01 resolution
    const rms = (k: string) => (this.jit[k] && this.jit[k].count ? Math.sqrt(this.jit[k].sum / this.jit[k].count) * 1000 : NaN);
    const noisy = rms('noisy');
    const noisyIn = rms('noisyInput');
    const mapObj = (o: Record<string, number>, f: (v: number) => number) =>
      Object.fromEntries(Object.entries(o).map(([k, v]) => [k, f(v)]));
    return {
      nanFrames: this.nanFrames,
      exploded: this.exploded,
      explodedAtFrame: this.explodedAt,
      maxSpeed: Math.round(this.maxSpeed * 100) / 100,
      penetrationMm: {
        max: mm(pen[pen.length - 1] ?? 0),
        p95FrameMax: mm(percentile(pen, 0.95)),
        meanFrameMax: mm(pen.reduce((a, b) => a + b, 0) / Math.max(1, pen.length)),
        byPhaseMax: mapObj(this.penPhase, mm),
      },
      deepPenetrationSamples: this.deep,
      trappedAtEnd: this.trapped,
      stretchPct: {
        max: pct(st[st.length - 1] ?? 0),
        p95FrameMax: pct(percentile(st, 0.95)),
        meanEdgeMeanOverFrames: pct(this.frameMeanStretch.reduce((a, b) => a + b, 0) / Math.max(1, this.frameMeanStretch.length)),
        meanEdgeMaxOverFrames: pct(Math.max(0, ...this.frameMeanStretch)),
        byPhaseMax: mapObj(this.stretchPhase, pct) },
      pinErrorMm: mm(this.pinErr),
      jitter: {
        restRmsMmPerFrame: Math.round(rms('rest') * 1000) / 1000,
        finalRestRmsMmPerFrame: Math.round(rms('final') * 1000) / 1000,
        noisyRmsMmPerFrame: Math.round(noisy * 1000) / 1000,
        noisyInputRmsMmPerFrame: Math.round(noisyIn * 1000) / 1000,
        noisyRatio: Math.round((noisy / noisyIn) * 1000) / 1000,
      },
      pendantMaxSpeed: this.scene.pendant >= 0 ? Math.round(this.pendantMaxSpeed * 100) / 100 : null,
    };
  }
}

export function timingStats(v: number[]): { p50: number; p95: number; p99: number; max: number; mean: number; n: number } {
  const s = [...v].sort((a, b) => a - b);
  const r = (x: number) => Math.round(x * 1000) / 1000;
  return {
    p50: r(percentile(s, 0.5)),
    p95: r(percentile(s, 0.95)),
    p99: r(percentile(s, 0.99)),
    max: r(s[s.length - 1] ?? NaN),
    mean: r(s.reduce((a, b) => a + b, 0) / Math.max(1, s.length)),
    n: s.length,
  };
}
