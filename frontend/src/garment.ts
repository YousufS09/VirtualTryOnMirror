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
  let a = lerp(b.sHalf, b.hHalf * HIP_TO_TORSO, vc) * table(spec.profile, v);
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
export function targets(spec: GarmentSpec, mesh: Mesh, world: V3[], img: Pt[]): Pose3 | null {
  const b = bodyFrom(world, img);
  if (!b) return null;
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
 * Cloth step in world metres: the upper garment and sleeves follow the body exactly; lower rows keep
 * inertia with decreasing attachment, are held to their neighbour distances, and are pushed back out of
 * the body (an inset elliptical torso) so the hem never sinks into it.
 */
export class Cloth {
  pos: V3[] = [];
  private prev: V3[] = [];
  private pin: number[];
  private edges: [number, number][] = [];

  constructor(private mesh: Mesh) {
    this.pin = mesh.params.map(([, s], i) => {
      if (i >= mesh.torsoCount) return 1;
      return s < 0.5 ? 1 : lerp(0.55, 0.1, (s - 0.5) / 0.5);
    });
    for (let r = 0; r < ROWS; r++) {
      for (let c = 0; c < RING; c++) {
        const i = r * RING + c;
        this.edges.push([i, r * RING + ((c + 1) % RING)]);
        if (r + 1 < ROWS) this.edges.push([i, i + RING]);
      }
    }
  }

  reset(target: V3[]): void {
    this.pos = target.map((p) => [...p] as V3);
    this.prev = target.map((p) => [...p] as V3);
  }

  step(spec: GarmentSpec, pose: Pose3, dt: number): V3[] {
    const target = pose.world;
    const b = pose.body;
    if (this.pos.length !== target.length || len(sub(this.pos[0], target[0])) > b.sHalf * 3) {
      this.reset(target);
      return this.pos;
    }
    const h = Math.min(Math.max(dt, 1 / 120), 1 / 15);
    const g = mul(b.down, 3.0 * h * h); // gentle gravity along the body's down axis
    for (let i = 0; i < this.pos.length; i++) {
      if (this.pin[i] >= 1) {
        this.prev[i] = target[i];
        this.pos[i] = [...target[i]] as V3;
        continue;
      }
      const p = this.pos[i];
      const vel = mul(sub(p, this.prev[i]), 0.86);
      this.prev[i] = p;
      this.pos[i] = add(add(p, vel), g);
    }
    for (let it = 0; it < 4; it++) {
      for (const [i, j] of this.edges) {
        const wi = this.pin[i] >= 1 ? 0 : 1;
        const wj = this.pin[j] >= 1 ? 0 : 1;
        if (wi + wj === 0) continue;
        const rest = len(sub(target[i], target[j]));
        const d = sub(this.pos[j], this.pos[i]);
        const l = len(d) || 1e-9;
        const corr = mul(d, ((l - rest) / l) * 0.9 / (wi + wj));
        if (wi) this.pos[i] = add(this.pos[i], corr);
        if (wj) this.pos[j] = sub(this.pos[j], corr);
      }
      for (let i = 0; i < this.mesh.torsoCount; i++) {
        const k = this.pin[i];
        if (k >= 1) continue;
        this.pos[i] = lerp3(this.pos[i], target[i], k * 0.5);
        // collision with the body: an elliptical torso slightly inside the garment
        const [th, s] = this.mesh.params[i];
        const v = lerp(TOP_V, spec.hemV, s);
        const centre = lerp3(b.sMid, b.hMid, v);
        const surf = torsoPoint(spec, b, th, v, 0.9);
        const rel = sub(this.pos[i], centre);
        const lim = sub(surf, centre);
        const along = dot(rel, b.down);
        const radial = sub(rel, mul(b.down, along));
        const limR = len(sub(lim, mul(b.down, dot(lim, b.down))));
        const r = len(radial);
        if (r < limR && r > 1e-9) this.pos[i] = add(add(centre, mul(b.down, along)), mul(radial, limR / r));
      }
    }
    return this.pos;
  }
}
