// Jewellery for the mirror (Phase D, human choice 2026-12-04: necklace, earrings, bracelet; "metal look +
// chain physics"). Geometry and motion only, in MediaPipe world metres; rendering lives in main.ts.
//
// - Necklace: a closed chain around the base of the neck. The back and sides follow the neck (kinematic);
//   the front arc and the pendant hang on an XPBD chain (ADR-0011) with gravity and collision against the
//   neck/chest shell. Only the front half is drawn (the back is behind the neck).
// - Earrings: short drops hanging from the ear points (pose landmarks 7/8; coarse, no face mesh: PRIV-05).
// - Bracelet: a rigid bangle around the wrist, perpendicular to the forearm.
// Session-only state (PRIV-20: reset() on every session end). No assets: generated in code.

import { type Body, type GarmentSpec, LM, SPECS, torsoPoint, type V3, VIS_MIN, type Pt } from './garment';

export const EAR = { left: 7, right: 8 } as const;
export const ELBOW = { left: LM.lElbow, right: LM.rElbow } as const;
export const WRIST = { left: LM.lWrist, right: LM.rWrist } as const;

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
const lerp = (a: number, b: number, t: number) => a + (b - a) * t;
const lerp3 = (a: V3, b: V3, t: number): V3 => [lerp(a[0], b[0], t), lerp(a[1], b[1], t), lerp(a[2], b[2], t)];

/** MediaPipe world: the camera looks along +z, so -z points towards the camera (the viewer). */
export const TO_CAMERA: V3 = [0, 0, -1];

// --- XPBD chain (small, generic) -----------------------------------------------------------------
export const CHAIN = { substeps: 8, iterations: 4, damping: 2.0, gravity: 9.81, maxSpeed: 6 };

export class Chain {
  x: V3[] = [];
  private v: V3[] = [];
  private prev: V3[] = [];
  constructor(
    readonly n: number,
    /** inverse mass per particle; 0 = kinematic (follows its target) */
    readonly w: number[],
    /** pairs [i, j] with distance constraints */
    readonly links: [number, number][],
  ) {}

  get ready(): boolean {
    return this.x.length === this.n;
  }

  reset(target: V3[]): void {
    this.x = target.map((p) => [...p] as V3);
    this.prev = target.map((p) => [...p] as V3);
    this.v = target.map(() => [0, 0, 0] as V3);
  }

  /** One frame. rest[k] is the rest length of links[k]; collide pushes a free point out of the body. */
  step(target: V3[], rest: number[], down: V3, dt: number, collide?: (p: V3) => V3): V3[] {
    if (!this.ready) {
      this.reset(target);
      return this.x;
    }
    const ns = CHAIN.substeps;
    const h = Math.min(Math.max(dt, 1 / 120), 1 / 15) / ns;
    const g = mul(down, CHAIN.gravity * h);
    const keep = Math.max(0, 1 - CHAIN.damping * h);
    const before: V3[] = this.x.map((p) => p);
    for (let s = 1; s <= ns; s++) {
      const t = s / ns;
      for (let i = 0; i < this.n; i++) {
        if (this.w[i] === 0) {
          this.x[i] = lerp3(this.prev[i], target[i], t);
          continue;
        }
        let v = add(mul(this.v[i], keep), g);
        const sp = len(v);
        if (sp > CHAIN.maxSpeed) v = mul(v, CHAIN.maxSpeed / sp);
        this.v[i] = v;
        before[i] = this.x[i];
        this.x[i] = add(this.x[i], mul(v, h));
      }
      for (let it = 0; it < CHAIN.iterations; it++) {
        this.links.forEach(([i, j], k) => {
          const wi = this.w[i], wj = this.w[j];
          if (wi + wj === 0) return;
          const d = sub(this.x[i], this.x[j]);
          const l = len(d);
          if (l < 1e-9) return;
          const c = mul(d, (l - rest[k]) / l / (wi + wj));
          this.x[i] = sub(this.x[i], mul(c, wi));
          this.x[j] = add(this.x[j], mul(c, wj));
        });
      }
      if (collide) for (let i = 0; i < this.n; i++) if (this.w[i]) this.x[i] = collide(this.x[i]);
      for (let i = 0; i < this.n; i++) if (this.w[i]) this.v[i] = mul(sub(this.x[i], before[i]), 1 / h);
    }
    this.prev = target.map((p) => [...p] as V3);
    return this.x;
  }
}

// --- Necklace ------------------------------------------------------------------------------------
export const NECKLACE_POINTS = 48;
const NECK_TOP_V = -0.13; // back of the chain, on the neck (garment v units: 0 = shoulder line)
const NECK_DROP_V = 0.2; // the front hangs this much lower (pendant on the upper chest)
// Placement and collision use the worn garment's fitted shape, so the chain lies over the shirt.
const SHELL_OUT = 1.04; // chain rests just outside the garment

/** Ring angle of particle k: back of the neck at -pi/2, front at +pi/2 (garment convention). */
const neckAngle = (k: number) => -Math.PI / 2 + (k / NECKLACE_POINTS) * Math.PI * 2;
const frontness = (th: number) => (Math.sin(th) + 1) / 2; // 0 back, 1 front

export const necklaceNeckR = (b: Body, spec: GarmentSpec) => spec.neckRatio * b.sHalf * 1.25;

export function necklaceTargets(b: Body, spec: GarmentSpec = SPECS.men): V3[] {
  // A U-shaped loop at neck width: around the neck base at the back and sides, dropping at the front.
  // Collision then rests the front on the chest (over the garment).
  const neckR = necklaceNeckR(b, spec);
  const top = lerp3(b.sMid, b.hMid, NECK_TOP_V);
  const axisLen = len(sub(b.hMid, b.sMid));
  const collide = necklaceCollide(b, spec, neckR);
  const out: V3[] = [];
  for (let k = 0; k < NECKLACE_POINTS; k++) {
    const th = neckAngle(k);
    const f = frontness(th);
    const drop = NECK_DROP_V * axisLen * f ** 2.5;
    const p = add(add(top, mul(b.sAxis, neckR * Math.cos(th))), add(mul(b.front, neckR * 0.9 * Math.sin(th)), mul(b.down, drop)));
    out.push(collide(p));
  }
  return out;
}

/** Index of the front-centre particle (the pendant). */
export const PENDANT = NECKLACE_POINTS / 2;

export function makeNecklace(): Chain {
  const w: number[] = [];
  for (let k = 0; k < NECKLACE_POINTS; k++) {
    const f = frontness(neckAngle(k));
    w.push(f < 0.55 ? 0 : k === PENDANT ? 0.25 : 1); // back and sides kinematic; heavier pendant
  }
  const links: [number, number][] = [];
  for (let k = 0; k < NECKLACE_POINTS; k++) links.push([k, (k + 1) % NECKLACE_POINTS]);
  return new Chain(NECKLACE_POINTS, w, links);
}

/** Push a point out of the neck/chest shell (radial from the body axis, at the point's own height). */
export function shellCollide(b: Body, spec: GarmentSpec = SPECS.men): (p: V3) => V3 {
  const axis = sub(b.hMid, b.sMid);
  const axisLen = len(axis) || 1;
  return (p) => {
    const v = dot(sub(p, b.sMid), b.down) / axisLen;
    const centre = lerp3(b.sMid, b.hMid, v);
    const rel = sub(p, centre);
    const along = dot(rel, b.down);
    const radial = sub(rel, mul(b.down, along));
    const r = len(radial);
    if (r < 1e-9) return p;
    const across = b.sAxis;
    const fwd = b.front;
    const th = Math.atan2(dot(radial, fwd), dot(radial, across));
    const surf = sub(torsoPoint(spec, b, th, v), centre);
    const limR = len(sub(surf, mul(b.down, dot(surf, b.down)))) * (SHELL_OUT - 0.02);
    return r < limR ? add(add(centre, mul(b.down, along)), mul(radial, limR / r)) : p;
  };
}

/**
 * Necklace collision: outside a neck cylinder (radius neckR around the body axis) and, below the shoulder
 * line, not behind the chest/garment front surface. Pushes only outwards from the neck or forwards off the
 * chest, never sideways, so the chain keeps its neck width.
 */
export function necklaceCollide(b: Body, spec: GarmentSpec, neckR: number): (p: V3) => V3 {
  const axisLen = len(sub(b.hMid, b.sMid)) || 1;
  return (p) => {
    const v = dot(sub(p, b.sMid), b.down) / axisLen;
    const centre = lerp3(b.sMid, b.hMid, v);
    let rel = sub(p, centre);
    const along = dot(rel, b.down);
    let radial = sub(rel, mul(b.down, along));
    const r = len(radial);
    if (r > 1e-9 && r < neckR) {
      radial = mul(radial, neckR / r);
      rel = add(radial, mul(b.down, along));
    }
    if (v > 0) {
      const frontDepth = dot(sub(torsoPoint(spec, b, Math.PI / 2, v), centre), b.front) * (SHELL_OUT - 0.02);
      const f = dot(rel, b.front);
      if (f > 0 && f < frontDepth) rel = add(rel, mul(b.front, frontDepth - f));
    }
    return add(centre, rel);
  };
}

/** The visible (front) run of necklace points, in order, ending at the sides. */
export function necklaceFront(points: V3[], b: Body): V3[] {
  const centre = lerp3(b.sMid, b.hMid, NECK_TOP_V);
  const out: V3[] = [];
  // walk from the left side through the front to the right side
  for (let k = 0; k < NECKLACE_POINTS; k++) {
    const th = neckAngle(k);
    if (frontness(th) >= 0.35 && dot(sub(points[k], centre), TO_CAMERA) > -0.02) out.push(points[k]);
  }
  return out;
}

export function linkRest(points: V3[], links: [number, number][]): number[] {
  return links.map(([i, j]) => len(sub(points[i], points[j])));
}

// --- Earrings ------------------------------------------------------------------------------------
export const EARRING_LINKS = 3;
const EAR_LOBE_DROP = 0.022; // metres below the pose ear point
const EARRING_LINK = 0.007;

export function earringAnchor(world: V3[], img: Pt[], side: 'left' | 'right', b: Body): V3 | null {
  const i = EAR[side];
  if (!world[i] || !img[i] || img[i][2] < VIS_MIN) return null;
  return add(world[i], mul(b.down, EAR_LOBE_DROP));
}

export function earringTargets(anchor: V3, down: V3): V3[] {
  return Array.from({ length: EARRING_LINKS + 1 }, (_, k) => add(anchor, mul(down, k * EARRING_LINK)));
}

export function makeEarring(): Chain {
  const w = [0, ...Array.from({ length: EARRING_LINKS - 1 }, () => 1), 0.4]; // anchor fixed; heavier bead
  const links = Array.from({ length: EARRING_LINKS }, (_, k) => [k, k + 1] as [number, number]);
  return new Chain(EARRING_LINKS + 1, w, links);
}

// --- Bracelet ------------------------------------------------------------------------------------
export const BRACELET_POINTS = 24;
// Wider than the arm's depth-only proxy (0.24 x shoulder half-width) so the arm does not hide the bangle.
const BRACELET_RADIUS_K = 0.28;
const BRACELET_BACK = 0.025; // metres from the wrist joint towards the elbow

/** Full ring of bangle points (world), or null if the forearm is not visible. */
export function braceletRing(world: V3[], img: Pt[], side: 'left' | 'right', sHalf: number): { ring: V3[]; centre: V3 } | null {
  const e = ELBOW[side], wr = WRIST[side];
  if (![e, wr].every((i) => world[i] && img[i] && img[i][2] >= VIS_MIN)) return null;
  const axis = norm(sub(world[wr], world[e]));
  const centre = sub(world[wr], mul(axis, BRACELET_BACK));
  let u = cross(axis, TO_CAMERA);
  if (len(u) < 1e-3) u = cross(axis, [1, 0, 0]);
  u = norm(u);
  const v2 = norm(cross(axis, u));
  const radius = BRACELET_RADIUS_K * sHalf;
  const ring: V3[] = [];
  for (let k = 0; k < BRACELET_POINTS; k++) {
    const a = (k / BRACELET_POINTS) * Math.PI * 2;
    ring.push(add(centre, add(mul(u, radius * Math.cos(a)), mul(v2, radius * Math.sin(a)))));
  }
  return { ring, centre };
}

/** The camera-facing half of a closed ring, as one ordered run. */
export function frontHalf(ring: V3[], centre: V3): V3[] {
  const facing = ring.map((p) => dot(sub(p, centre), TO_CAMERA) >= 0);
  const start = facing.findIndex((f, i) => f && !facing[(i - 1 + ring.length) % ring.length]);
  if (start < 0) return facing.every(Boolean) ? [...ring, ring[0]] : [];
  const out: V3[] = [];
  for (let k = 0; k < ring.length; k++) {
    const i = (start + k) % ring.length;
    if (!facing[i]) break;
    out.push(ring[i]);
  }
  return out;
}

// --- Session state ---------------------------------------------------------------------------------
export class JewelleryState {
  necklace = makeNecklace();
  earrings = { left: makeEarring(), right: makeEarring() };

  reset(): void {
    this.necklace = makeNecklace();
    this.earrings = { left: makeEarring(), right: makeEarring() };
  }
}
