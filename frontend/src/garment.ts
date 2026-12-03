// 3D garment model for the clothing PoC (option B, 2026-11-12).
//
// The garment is a closed 3D surface around the torso (elliptical cross-sections, sloped shoulders,
// scoop neckline) plus two sleeve tubes, built from MediaPipe's world landmarks (metres, hip-centred,
// camera-aligned). It is projected into the mirrored image with a weak-perspective fit between world
// and image landmarks, so it turns with the body and keeps depth for occlusion. The lower garment has a
// light 3D position-based cloth step with body collision (the approach of ADR-0011, simplified).
// Generated in code: no downloaded asset. Scene units: image pixels (x right, y down), z towards the viewer.

export type V3 = [number, number, number];
export type Cut = 'men' | 'women';
/** Image landmark in pixels: [x, y, visibility]. */
export type Pt = [number, number, number];

export interface GarmentSpec {
  /** [v, half-width factor]: v = 0 at the shoulder line, 1 at the hip line. */
  profile: [number, number][];
  /** [v, depth / width ratio] of the cross-section. */
  depth: [number, number][];
  hemV: number;
  neckRatio: number; // neck opening / shoulder half-width
  neckDepth: number; // front scoop, in v units
  sleeveLen: number; // fraction of the upper arm
  sleeveRoot: number; // sleeve radius at the armhole, x shoulder half-width
  sleeveEnd: number;
}

export const SPECS: Record<Cut, GarmentSpec> = {
  men: {
    profile: [[0, 1.12], [0.3, 1.04], [0.6, 1.0], [1, 1.0], [1.25, 1.02]],
    depth: [[0, 0.58], [0.3, 0.66], [0.7, 0.66], [1.25, 0.66]],
    hemV: 1.18,
    neckRatio: 0.36,
    neckDepth: 0.1,
    sleeveLen: 0.5,
    sleeveRoot: 0.5,
    sleeveEnd: 0.4,
  },
  women: {
    profile: [[0, 1.04], [0.3, 0.98], [0.6, 0.82], [0.85, 0.9], [1.15, 0.97]],
    depth: [[0, 0.55], [0.28, 0.74], [0.6, 0.62], [1.15, 0.68]],
    hemV: 1.04,
    neckRatio: 0.44,
    neckDepth: 0.16,
    sleeveLen: 0.3,
    sleeveRoot: 0.46,
    sleeveEnd: 0.42,
  },
};

export const LM = {
  lShoulder: 11, rShoulder: 12, lElbow: 13, rElbow: 14, lWrist: 15, rWrist: 16,
  lPinky: 17, rPinky: 18, lIndex: 19, rIndex: 20, lHip: 23, rHip: 24,
} as const;

export const VIS_MIN = 0.5;
const HIP_TO_TORSO = 1.45; // hip joints sit inside the body outline
const TOP_V = -0.16; // top of the shoulders above the shoulder joints, v units
export const RING = 28; // segments around the torso
export const ROWS = 24;
export const SLEEVE_RING = 12;
export const SLEEVE_ROWS = 7;
const ARM_RING = 8;

// --- small vector helpers ----------------------------------------------------------------------
const lerp = (a: number, b: number, t: number) => a + (b - a) * t;
const add = (a: V3, b: V3): V3 => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
const sub = (a: V3, b: V3): V3 => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const mul = (a: V3, s: number): V3 => [a[0] * s, a[1] * s, a[2] * s];
const dot = (a: V3, b: V3) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a: V3, b: V3): V3 => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const len = (a: V3) => Math.hypot(a[0], a[1], a[2]);
const norm = (a: V3): V3 => {
  const l = len(a) || 1;
  return [a[0] / l, a[1] / l, a[2] / l];
};
const lerp3 = (a: V3, b: V3, t: number): V3 => [lerp(a[0], b[0], t), lerp(a[1], b[1], t), lerp(a[2], b[2], t)];
const smooth = (x: number) => {
  const t = Math.min(Math.max(x, 0), 1);
  return t * t * (3 - 2 * t);
};

function table(t: [number, number][], v: number): number {
  if (v <= t[0][0]) return t[0][1];
  for (let i = 1; i < t.length; i++) if (v <= t[i][0]) return lerp(t[i - 1][1], t[i][1], (v - t[i - 1][0]) / (t[i][0] - t[i - 1][0]));
  return t[t.length - 1][1];
}

// --- projection: world metres -> image pixels ----------------------------------------------------
export interface Projection {
  sx: number;
  sy: number;
  tx: number;
  ty: number;
}

/** Least-squares weak-perspective fit (independent x/y scale + translation) over visible key joints. */
export function fitProjection(img: Pt[], world: V3[]): Projection | null {
  const ids = [11, 12, 13, 14, 15, 16, 23, 24].filter((i) => img[i] && world[i] && img[i][2] >= VIS_MIN);
  if (ids.length < 4) return null;
  const mean = (f: (i: number) => number) => ids.reduce((m, i) => m + f(i), 0) / ids.length;
  const wx = mean((i) => world[i][0]), wy = mean((i) => world[i][1]);
  const ix = mean((i) => img[i][0]), iy = mean((i) => img[i][1]);
  let nx = 0, dx = 0, ny = 0, dy = 0;
  for (const i of ids) {
    const ax = world[i][0] - wx, ay = world[i][1] - wy;
    nx += ax * (img[i][0] - ix);
    dx += ax * ax;
    ny += ay * (img[i][1] - iy);
    dy += ay * ay;
  }
  if (dx < 1e-6 || dy < 1e-6) return null;
  const sx = nx / dx, sy = ny / dy;
  return { sx, sy, tx: ix - sx * wx, ty: iy - sy * wy };
}

/** World point to scene (pixels, z towards the viewer; MediaPipe world z is negative towards the camera). */
export function project(p: Projection, w: V3): V3 {
  const sz = (Math.abs(p.sx) + Math.abs(p.sy)) / 2;
  return [p.sx * w[0] + p.tx, p.sy * w[1] + p.ty, -sz * w[2]];
}

// --- body frame ---------------------------------------------------------------------------------
export interface Body {
  sMid: V3;
  hMid: V3;
  sAxis: V3; // rShoulder -> lShoulder
  hAxis: V3;
  down: V3;
  front: V3; // towards the camera
  sHalf: number; // metres
  hHalf: number;
  /** Optional silhouette fit: [v, width factor] table from SilhouetteFit (Phase D). */
  fit?: [number, number][];
}

export function bodyFrom(world: V3[], img: Pt[]): Body | null {
  const ids = [LM.lShoulder, LM.rShoulder, LM.lHip, LM.rHip];
  if (ids.some((i) => !world[i] || !img[i] || img[i][2] < VIS_MIN)) return null;
  const [ls, rs, lh, rh] = ids.map((i) => world[i]);
  const sHalf = len(sub(ls, rs)) / 2;
  if (sHalf < 0.05) return null;
  const sMid = lerp3(ls, rs, 0.5);
  const hMid = lerp3(lh, rh, 0.5);
  const sAxis = norm(sub(ls, rs));
  const d = sub(hMid, sMid);
  const down = norm(sub(d, mul(sAxis, dot(d, sAxis))));
  let front = norm(cross(sAxis, down));
  if (front[2] > 0) front = mul(front, -1); // the mirror user faces the camera (world -z)
  return { sMid, hMid, sAxis, hAxis: norm(sub(lh, rh)), down, front, sHalf, hHalf: len(sub(lh, rh)) / 2 };
}

/** Torso surface point (metres) at ring angle th (0 = left side, pi/2 = front) and level v. */
export function torsoPoint(spec: GarmentSpec, b: Body, th: number, v: number, inset = 1): V3 {
  const vc = Math.min(Math.max(v, 0), 1);
  const centre = lerp3(b.sMid, b.hMid, v);
  const across = norm(lerp3(b.sAxis, b.hAxis, vc));
  const fwd = norm(cross(across, b.down));
  const f = dot(fwd, b.front) < 0 ? mul(fwd, -1) : fwd;
  let a = lerp(b.sHalf, b.hHalf * HIP_TO_TORSO, vc) * table(spec.profile, v) * (b.fit ? table(b.fit, vc) : 1);
  let d = a * table(spec.depth, v);
  if (v < 0) {
    // shoulders slope in towards the neck opening
    const k = smooth((v - TOP_V) / -TOP_V);
    a = lerp(b.sHalf * spec.neckRatio, a, k);
    d = lerp(b.sHalf * spec.neckRatio * 0.8, d, k);
  }
  return add(centre, add(mul(across, a * inset * Math.cos(th)), mul(f, d * inset * Math.sin(th))));
}

// --- mesh ---------------------------------------------------------------------------------------
export interface Mesh {
  /** Per vertex: torso [th, s]; sleeve [phi, along]; arm proxies [phi, along]. */
  params: [number, number][];
  /** Garment UV (torso u spans 0..2 around the body; the front panel is u 0.5..1.5). */
  uv: [number, number][];
  edge: number[];
  index: number[];
  torsoCount: number;
  sleeveStart: number; // right sleeve, then left sleeve
  garmentCount: number; // torso + sleeves; arm proxies follow
  armIndex: number[];
}

const BACK = -Math.PI / 2;
const ringAngle = (c: number, n: number) => BACK + (c / n) * Math.PI * 2;

function tube(index: number[], base: number, rows: number, ring: number): void {
  for (let r = 0; r < rows - 1; r++) {
    for (let c = 0; c < ring; c++) {
      const i = base + r * ring + c;
      const j = base + r * ring + ((c + 1) % ring);
      index.push(i, i + ring, j, j, i + ring, j + ring);
    }
  }
}

export function buildMesh(): Mesh {
  const params: [number, number][] = [];
  const uv: [number, number][] = [];
  const edge: number[] = [];
  const index: number[] = [];
  for (let r = 0; r < ROWS; r++) {
    const s = r / (ROWS - 1);
    for (let c = 0; c < RING; c++) {
      params.push([ringAngle(c, RING), s]);
      uv.push([(c / RING) * 2, s]);
      edge.push((s > 0.95 ? 0.6 : 1) * (s < 0.03 ? 0.8 : 1));
    }
  }
  tube(index, 0, ROWS, RING);
  const torsoCount = params.length;
  const sleeveStart = params.length;
  for (let side = 0; side < 2; side++) {
    const base = params.length;
    for (let r = 0; r < SLEEVE_ROWS; r++) {
      const along = r / (SLEEVE_ROWS - 1);
      for (let c = 0; c < SLEEVE_RING; c++) {
        params.push([(c / SLEEVE_RING) * Math.PI * 2, along]);
        uv.push([(side ? 1.5 : 0.3) + (c / SLEEVE_RING) * 0.3, 0.05 + along * 0.2]);
        edge.push(along > 0.92 ? 0.65 : 1);
      }
    }
    tube(index, base, SLEEVE_ROWS, SLEEVE_RING);
  }
  const garmentCount = params.length;
  const armIndex: number[] = [];
  for (let k = 0; k < 6; k++) {
    const base = params.length;
    for (let r = 0; r < 2; r++) {
      for (let c = 0; c < ARM_RING; c++) {
        params.push([(c / ARM_RING) * Math.PI * 2, r]);
        uv.push([0, 0]);
        edge.push(1);
      }
    }
    tube(armIndex, base, 2, ARM_RING);
  }
  return { params, uv, edge, index, torsoCount, sleeveStart, garmentCount, armIndex };
}

/** Unit vectors perpendicular to d (stable across frames). */
function perp(d: V3, hint: V3): [V3, V3] {
  let u = cross(d, hint);
  if (len(u) < 1e-3) u = cross(d, [0, 0, 1]);
  u = norm(u);
  return [u, norm(cross(d, u))];
}

function ringPoint(centre: V3, u: V3, w: V3, r: number, phi: number): V3 {
  return add(centre, add(mul(u, r * Math.cos(phi)), mul(w, r * Math.sin(phi))));
}

export interface Pose3 {
  body: Body;
  /** World-space (metres) targets for every vertex (garment + arm proxies). */
  world: V3[];
}

/** World-space targets for every vertex, or null if the torso is not visible enough. */
export function targets(spec: GarmentSpec, mesh: Mesh, world: V3[], img: Pt[], fit?: [number, number][]): Pose3 | null {
  const b = bodyFrom(world, img);
  if (!b) return null;
  if (fit) b.fit = fit;
  const out: V3[] = [];
  for (let i = 0; i < mesh.torsoCount; i++) {
    const [th, s] = mesh.params[i];
    const front = Math.max(0, Math.sin(th));
    const top = TOP_V + spec.neckDepth * front ** 4; // scoop neckline at the front only
    out.push(torsoPoint(spec, b, th, lerp(top, spec.hemV, s)));
  }
  const fallback = (sign: number) => norm(add(b.down, mul(b.sAxis, 0.3 * sign)));
  const visible = (i: number) => img[i] && img[i][2] >= VIS_MIN;
  const arms: { j: V3; d: V3; L: number; e: V3; w: V3 | null; tip: V3 | null }[] = [];
  for (const [si, ei, wi, ii, pi, sign] of [
    [LM.rShoulder, LM.rElbow, LM.rWrist, LM.rIndex, LM.rPinky, -1],
    [LM.lShoulder, LM.lElbow, LM.lWrist, LM.lIndex, LM.lPinky, 1],
  ] as const) {
    const j = world[si];
    const e = visible(ei) ? world[ei] : add(j, mul(fallback(sign), b.sHalf * 1.6));
    const d = norm(sub(e, j));
    const L = Math.max(len(sub(e, j)), b.sHalf);
    const w = visible(wi) ? world[wi] : null;
    const tipPts = [ii, pi].filter(visible).map((i) => world[i]);
    const tip = w && tipPts.length ? mul(tipPts.reduce((m, p) => add(m, p), [0, 0, 0] as V3), 1 / tipPts.length) : null;
    arms.push({ j, d, L, e, w, tip });
  }
  // sleeves
  for (const arm of arms) {
    const [u, w] = perp(arm.d, b.front);
    const root = sub(arm.j, mul(arm.d, 0.15 * arm.L));
    const length = arm.L * (spec.sleeveLen + 0.15);
    for (let r = 0; r < SLEEVE_ROWS; r++) {
      for (let c = 0; c < SLEEVE_RING; c++) {
        const [phi, along] = mesh.params[out.length]; // out.length is this vertex's index
        const rad = lerp(spec.sleeveRoot, spec.sleeveEnd, along) * b.sHalf;
        out.push(ringPoint(add(root, mul(arm.d, along * length)), u, w, rad, phi));
      }
    }
  }
  // arm proxies (depth only): below-sleeve upper arm, forearm, hand
  for (const arm of arms) {
    const se = add(arm.j, mul(arm.d, arm.L * spec.sleeveLen * 0.9));
    const segs: [V3, V3, number][] = [[se, arm.e, 0.3]];
    segs.push(arm.w ? [arm.e, arm.w, 0.24] : [arm.e, arm.e, 0]);
    segs.push(arm.w && arm.tip ? [arm.w, add(arm.w, mul(sub(arm.tip, arm.w), 1.6)), 0.3] : [arm.e, arm.e, 0]);
    for (const [a, c, rk] of segs) {
      const d = norm(sub(c, a));
      const [u, w] = perp(d, b.front);
      for (let r = 0; r < 2; r++) {
        for (let k = 0; k < ARM_RING; k++) {
          out.push(ringPoint(r ? c : a, u, w, rk * b.sHalf, (k / ARM_RING) * Math.PI * 2));
        }
      }
    }
  }
  return { body: b, world: out };
}

/**
 * XPBD cloth (ADR-0011; ported from the B-5 spike solver, Phase D). World metres.
 * The upper garment and the sleeves are kinematic: they follow the fitted body exactly, interpolated
 * across substeps. The lower rows are simulated: compliance-based stretch, shear and bend constraints with
 * rest lengths taken from the fitted target shape, a soft attachment to the target, tethers to the last
 * pinned row (no over-stretch on fast moves), gravity along the body's down axis, damping, a speed clamp,
 * and collision with an elliptical torso slightly inside the garment.
 */
export const CLOTH = {
  substeps: 8,
  // Tuned for a garment on a body (Phase D diagnostic, 2026-12-03): fabric is soft in shear and bending;
  // slight stretch compliance lets the hem trail fast moves (~2 cm on an 8 cm jump at 30 fps).
  complianceStretch: 3e-5, // m/N
  complianceShear: 1e-2,
  complianceBend: 1,
  damping: 3.0, // 1/s (B-5 used 1.0 for free-hanging cloth; a garment on a body is damped more)
  gravity: 9.81, // m/s^2
  maxSpeed: 10, // m/s
  tetherSlack: 1.02,
  attach: 0.25, // fraction of the pin weight applied per substep
};

export class Cloth {
  pos: V3[] = [];
  private x = new Float64Array(0); // current positions, xyz interleaved
  private v = new Float64Array(0); // velocities
  private xb = new Float64Array(0); // positions before the substep's prediction
  private prevT = new Float64Array(0); // previous frame's targets
  private tgt = new Float64Array(0); // this frame's targets
  private pin: Float64Array;
  private w: Float64Array;
  private ci: Int32Array;
  private cj: Int32Array;
  private calpha: Float64Array;
  private crest: Float64Array;
  private ti: Int32Array;
  private ta: Int32Array;
  private trest: Float64Array;
  private colC = new Float64Array(0); // per particle collision centre (per frame)
  private colR = new Float64Array(0); // per particle radial limit (per frame)

  constructor(private mesh: Mesh) {
    const n = mesh.params.length;
    this.pin = new Float64Array(n);
    mesh.params.forEach(([, s], i) => {
      this.pin[i] = i >= mesh.torsoCount ? 1 : s < 0.5 ? 1 : lerp(0.55, 0.1, (s - 0.5) / 0.5);
    });
    this.w = this.pin.map((k) => (k >= 1 ? 0 : 1));
    const id = (r: number, c: number) => r * RING + (((c % RING) + RING) % RING);
    let lastPinnedRow = 0;
    for (let r = 0; r < ROWS; r++) if (this.pin[id(r, 0)] >= 1) lastPinnedRow = r;
    const cons: [number, number, number][] = [];
    const teth: [number, number][] = [];
    for (let r = 0; r < ROWS; r++) {
      for (let c = 0; c < RING; c++) {
        cons.push([id(r, c), id(r, c + 1), CLOTH.complianceStretch]); // structural, around
        cons.push([id(r, c), id(r, c + 2), CLOTH.complianceBend]); // bend, around
        if (r + 1 < ROWS) {
          cons.push([id(r, c), id(r + 1, c), CLOTH.complianceStretch]); // structural, down
          cons.push([id(r, c), id(r + 1, c + 1), CLOTH.complianceShear]);
          cons.push([id(r, c + 1), id(r + 1, c), CLOTH.complianceShear]);
        }
        if (r + 2 < ROWS) cons.push([id(r, c), id(r + 2, c), CLOTH.complianceBend]); // bend, down
        if (r > lastPinnedRow) teth.push([id(r, c), id(lastPinnedRow, c)]);
      }
    }
    const live = cons.filter(([i, j]) => this.w[i] + this.w[j] > 0); // kinematic pairs do nothing
    this.ci = Int32Array.from(live, (k) => k[0]);
    this.cj = Int32Array.from(live, (k) => k[1]);
    this.calpha = Float64Array.from(live, (k) => k[2]);
    this.crest = new Float64Array(live.length);
    this.ti = Int32Array.from(teth, (k) => k[0]);
    this.ta = Int32Array.from(teth, (k) => k[1]);
    this.trest = new Float64Array(teth.length);
  }

  reset(target: V3[]): void {
    const n = target.length;
    this.x = new Float64Array(3 * n);
    target.forEach((p, i) => this.x.set(p, 3 * i));
    this.v = new Float64Array(3 * n);
    this.xb = this.x.slice();
    this.prevT = this.x.slice();
    this.tgt = this.x.slice();
    this.colC = new Float64Array(3 * n);
    this.colR = new Float64Array(n);
    this.pos = target.map((p) => [...p] as V3);
  }

  step(spec: GarmentSpec, pose: Pose3, dt: number): V3[] {
    const target = pose.world;
    const b = pose.body;
    if (this.pos.length !== target.length || len(sub(this.pos[0], target[0])) > b.sHalf * 3) {
      this.reset(target);
      return this.pos;
    }
    const n = target.length;
    const x = this.x, v = this.v, xb = this.xb, pT = this.prevT, T = this.tgt, w = this.w, pin = this.pin;
    target.forEach((p, i) => T.set(p, 3 * i));
    // per-frame rest lengths from the fitted target shape
    for (let k = 0; k < this.ci.length; k++) {
      const i = 3 * this.ci[k], j = 3 * this.cj[k];
      this.crest[k] = Math.hypot(T[i] - T[j], T[i + 1] - T[j + 1], T[i + 2] - T[j + 2]);
    }
    for (let k = 0; k < this.ti.length; k++) {
      const i = 3 * this.ti[k], a = 3 * this.ta[k];
      this.trest[k] = Math.hypot(T[i] - T[a], T[i + 1] - T[a + 1], T[i + 2] - T[a + 2]) * CLOTH.tetherSlack;
    }
    // per-frame collision surface: centre on the body axis and radial limit (inset elliptical torso)
    const [dx, dy, dz] = b.down;
    for (let i = 0; i < this.mesh.torsoCount; i++) {
      if (w[i] === 0) continue;
      const [th, s] = this.mesh.params[i];
      const lv = lerp(TOP_V, spec.hemV, s);
      const centre = lerp3(b.sMid, b.hMid, lv);
      const lim = sub(torsoPoint(spec, b, th, lv, 0.9), centre);
      const la = dot(lim, b.down);
      this.colC.set(centre, 3 * i);
      this.colR[i] = Math.hypot(lim[0] - dx * la, lim[1] - dy * la, lim[2] - dz * la);
    }

    const ns = CLOTH.substeps;
    const h = Math.min(Math.max(dt, 1 / 120), 1 / 15) / ns;
    const gx = dx * CLOTH.gravity * h, gy = dy * CLOTH.gravity * h, gz = dz * CLOTH.gravity * h;
    const keep = Math.max(0, 1 - CLOTH.damping * h);
    const maxSp = CLOTH.maxSpeed;
    const invH2 = 1 / (h * h);
    for (let st = 1; st <= ns; st++) {
      const t = st / ns;
      for (let i = 0; i < n; i++) {
        const o = 3 * i;
        if (w[i] === 0) {
          x[o] = pT[o] + (T[o] - pT[o]) * t;
          x[o + 1] = pT[o + 1] + (T[o + 1] - pT[o + 1]) * t;
          x[o + 2] = pT[o + 2] + (T[o + 2] - pT[o + 2]) * t;
          continue;
        }
        let vx = v[o] * keep + gx, vy = v[o + 1] * keep + gy, vz = v[o + 2] * keep + gz;
        const sp = Math.hypot(vx, vy, vz);
        if (sp > maxSp) {
          const f = maxSp / sp;
          vx *= f; vy *= f; vz *= f;
        }
        v[o] = vx; v[o + 1] = vy; v[o + 2] = vz;
        xb[o] = x[o]; xb[o + 1] = x[o + 1]; xb[o + 2] = x[o + 2];
        x[o] += vx * h; x[o + 1] += vy * h; x[o + 2] += vz * h;
      }
      // XPBD distance constraints (one sweep per substep, lambda from 0)
      for (let k = 0; k < this.ci.length; k++) {
        const i = this.ci[k], j = this.cj[k];
        const wi = w[i], wj = w[j];
        const wsum = wi + wj + this.calpha[k] * invH2;
        const oi = 3 * i, oj = 3 * j;
        const ex = x[oi] - x[oj], ey = x[oi + 1] - x[oj + 1], ez = x[oi + 2] - x[oj + 2];
        const l = Math.hypot(ex, ey, ez);
        if (l < 1e-9) continue;
        const f = -(l - this.crest[k]) / wsum / l;
        if (wi) { x[oi] += ex * f * wi; x[oi + 1] += ey * f * wi; x[oi + 2] += ez * f * wi; }
        if (wj) { x[oj] -= ex * f * wj; x[oj + 1] -= ey * f * wj; x[oj + 2] -= ez * f * wj; }
      }
      // soft attachment to the fitted target shape
      for (let i = 0; i < this.mesh.torsoCount; i++) {
        if (w[i] === 0) continue;
        const o = 3 * i;
        const a = pin[i] * CLOTH.attach;
        x[o] += (pT[o] + (T[o] - pT[o]) * t - x[o]) * a;
        x[o + 1] += (pT[o + 1] + (T[o + 1] - pT[o + 1]) * t - x[o + 1]) * a;
        x[o + 2] += (pT[o + 2] + (T[o + 2] - pT[o + 2]) * t - x[o + 2]) * a;
      }
      // tethers to the last pinned row
      for (let k = 0; k < this.ti.length; k++) {
        const oi = 3 * this.ti[k], oa = 3 * this.ta[k];
        const ex = x[oi] - x[oa], ey = x[oi + 1] - x[oa + 1], ez = x[oi + 2] - x[oa + 2];
        const l = Math.hypot(ex, ey, ez);
        if (l > this.trest[k]) {
          const f = this.trest[k] / l;
          x[oi] = x[oa] + ex * f; x[oi + 1] = x[oa + 1] + ey * f; x[oi + 2] = x[oa + 2] + ez * f;
        }
      }
      // collision with the inset torso
      for (let i = 0; i < this.mesh.torsoCount; i++) {
        if (w[i] === 0) continue;
        const o = 3 * i;
        const rx = x[o] - this.colC[o], ry = x[o + 1] - this.colC[o + 1], rz = x[o + 2] - this.colC[o + 2];
        const al = rx * dx + ry * dy + rz * dz;
        const qx = rx - dx * al, qy = ry - dy * al, qz = rz - dz * al;
        const r = Math.hypot(qx, qy, qz);
        const lim = this.colR[i];
        if (r < lim && r > 1e-9) {
          const f = lim / r;
          x[o] = this.colC[o] + dx * al + qx * f;
          x[o + 1] = this.colC[o + 1] + dy * al + qy * f;
          x[o + 2] = this.colC[o + 2] + dz * al + qz * f;
        }
      }
      for (let i = 0; i < n; i++) {
        if (w[i] === 0) continue;
        const o = 3 * i;
        v[o] = (x[o] - xb[o]) / h; v[o + 1] = (x[o + 1] - xb[o + 1]) / h; v[o + 2] = (x[o + 2] - xb[o + 2]) / h;
      }
    }
    pT.set(T);
    for (let i = 0; i < n; i++) {
      const p = this.pos[i];
      p[0] = x[3 * i]; p[1] = x[3 * i + 1]; p[2] = x[3 * i + 2];
    }
    return this.pos;
  }
}

// --- silhouette fit (Phase D: garment fitted to the person's body width) ---------------------------
// At a few torso levels, the person's width is read from the segmentation mask and compared with the
// garment's projected width at the same level. The ratio (times a small ease) becomes a width factor for
// that level, smoothed over time. Depth follows width through the spec's depth ratio. Levels where the
// mask run reaches the search limit (an arm merged with the torso) are skipped for that frame.
// Session-only, in memory (PRIV-20 clears it with the rest of the page state).

export const FIT_V = [0.1, 0.4, 0.7, 1.0];
export const FIT_MIN = 0.85;
export const FIT_MAX = 1.35;
const FIT_EASE: Record<Cut, number> = { men: 1.08, women: 1.03 };
const FIT_ALPHA = 0.08; // per-frame smoothing
const MASK_ON = 128; // person probability >= 0.5

/** Body width at a mask row, scanning out from the centre column. Null if the run hits the limit. */
export function maskRunWidth(mask: ArrayLike<number>, mw: number, mh: number, cx: number, cy: number, maxHalf: number): number | null {
  const y = Math.round(cy);
  const x0 = Math.round(cx);
  if (y < 0 || y >= mh || x0 < 0 || x0 >= mw || mask[y * mw + x0] < MASK_ON) return null;
  const lim = Math.ceil(maxHalf);
  let l = 0;
  while (l < lim && x0 - l - 1 >= 0 && mask[y * mw + x0 - l - 1] >= MASK_ON) l++;
  let r = 0;
  while (r < lim && x0 + r + 1 < mw && mask[y * mw + x0 + r + 1] >= MASK_ON) r++;
  if (l >= lim || r >= lim || x0 - l - 1 < 0 || x0 + r + 1 >= mw) return null; // arm merged or frame edge
  return l + r + 1;
}

/** Target width factor per FIT_V level for this frame (null where it cannot be measured). */
export function measureFit(
  cut: Cut, b: Body, proj: Projection, mask: ArrayLike<number>, mw: number, mh: number, frameW: number, frameH: number,
): (number | null)[] {
  const kx = mw / frameW;
  const ky = mh / frameH;
  const plain: Body = { ...b, fit: undefined };
  const spec = SPECS[cut];
  return FIT_V.map((v) => {
    const left = project(proj, torsoPoint(spec, plain, 0, v));
    const right = project(proj, torsoPoint(spec, plain, Math.PI, v));
    const garmentW = Math.abs(left[0] - right[0]) * kx; // mask pixels
    if (garmentW < 3) return null;
    const cx = ((left[0] + right[0]) / 2) * kx;
    const cy = ((left[1] + right[1]) / 2) * ky;
    const bodyW = maskRunWidth(mask, mw, mh, cx, cy, (garmentW / 2) * 1.6);
    if (bodyW === null) return null;
    const f = (bodyW * FIT_EASE[cut]) / garmentW;
    return Math.min(FIT_MAX, Math.max(FIT_MIN, f));
  });
}

/** Smoothed per-level width factors for one session. */
export class SilhouetteFit {
  factors = FIT_V.map(() => 1);
  private seen = FIT_V.map(() => false);

  update(measured: (number | null)[]): void {
    measured.forEach((m, i) => {
      if (m === null) return;
      this.factors[i] = this.seen[i] ? lerp(this.factors[i], m, FIT_ALPHA) : m;
      this.seen[i] = true;
    });
  }

  table(): [number, number][] {
    return FIT_V.map((v, i) => [v, this.factors[i]] as [number, number]);
  }

  reset(): void {
    this.factors = FIT_V.map(() => 1);
    this.seen = FIT_V.map(() => false);
  }
}
