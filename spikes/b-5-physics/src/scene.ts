// Synthetic body proxy, scripted motion and test scenes (cloth tube, necklace chain).
// No real people's data: every number here is a hand-chosen synthetic value (ADR-0008).
// B-5 spike code: not production code.

import {
  type Pose,
  type V3,
  capsuleSdf,
  gaussian,
  mulberry32,
  quatFromYawRollPitch,
  transformPoint,
} from './math';

export interface Capsule {
  kind: 'capsule';
  name: string;
  a: V3;
  b: V3;
  r: number;
}
export interface Sphere {
  kind: 'sphere';
  name: string;
  c: V3;
  r: number;
}
export type Collider = Capsule | Sphere;

/**
 * Synthetic body proxy in body-local metres (y up, z forward, origin on the floor between the feet).
 * Torso: two vertical capsules side by side (approx. 38 cm wide, 26 cm deep).
 * Arms are not modelled (a torso garment and a necklace do not need them for this spike).
 */
export const BODY_PROXY: Collider[] = [
  { kind: 'capsule', name: 'torsoL', a: [-0.06, 1.05, 0], b: [-0.06, 1.4, 0], r: 0.13 },
  { kind: 'capsule', name: 'torsoR', a: [0.06, 1.05, 0], b: [0.06, 1.4, 0], r: 0.13 },
  { kind: 'capsule', name: 'shoulders', a: [-0.18, 1.45, 0], b: [0.18, 1.45, 0], r: 0.06 },
  { kind: 'capsule', name: 'neck', a: [0, 1.45, 0], b: [0, 1.6, 0], r: 0.055 },
  { kind: 'sphere', name: 'head', c: [0, 1.72, 0], r: 0.1 },
];

/** Signed distance of a body-local point to the union of the proxy colliders. */
export function bodySdfLocal(p: V3, colliders: Collider[] = BODY_PROXY): number {
  const n = [0, 0, 0];
  let best = Infinity;
  for (const c of colliders) {
    const d =
      c.kind === 'capsule'
        ? capsuleSdf(p[0], p[1], p[2], c.a[0], c.a[1], c.a[2], c.b[0], c.b[1], c.b[2], c.r, n)
        : capsuleSdf(p[0], p[1], p[2], c.c[0], c.c[1], c.c[2], c.c[0], c.c[1], c.c[2], c.r, n);
    if (d < best) best = d;
  }
  return best;
}

// ---------------------------------------------------------------------------------------------
// Scripted synthetic motion
// ---------------------------------------------------------------------------------------------

export const FPS = 60;
export const DURATION_S = 13;
export const FRAMES = FPS * DURATION_S; // 780

export interface Phase {
  name: string;
  t0: number;
  t1: number;
}

/** Phases of the scripted motion; metric windows refer to these. */
export const PHASES: Phase[] = [
  { name: 'settle', t0: 0, t1: 3 },
  { name: 'walk-sway', t0: 3, t1: 7 },
  { name: 'fast-turns', t0: 7, t1: 9 },
  { name: 'fast-side-step', t0: 9, t1: 10 },
  { name: 'noisy-hold', t0: 10, t1: 12 },
  { name: 'final-rest', t0: 12, t1: 13 },
];

export const NOISE = { posSigmaM: 0.004, yawSigmaRad: (1.0 * Math.PI) / 180 };

const deg = Math.PI / 180;
const smooth = (x: number) => (x <= 0 ? 0 : x >= 1 ? 1 : x * x * (3 - 2 * x));
/** Smoothstep ramp from v0 to v1 between t0 and t1. */
const ramp = (t: number, t0: number, t1: number, v0: number, v1: number) => v0 + (v1 - v0) * smooth((t - t0) / (t1 - t0));

/** Clean (noise-free) scripted pose at time t (s). */
export function cleanPose(t: number): Pose {
  let x = 0;
  let y = 0;
  let yaw = 0;
  let roll = 0;
  if (t >= 3 && t < 7) {
    // walking-like sway: 0.5 Hz lateral sway and yaw, 1 Hz lean, 2 Hz bob. Envelope avoids steps.
    const tt = t - 3;
    const env = smooth(tt / 0.5) * smooth((4 - tt) / 0.5);
    x = env * 0.08 * Math.sin(2 * Math.PI * 0.5 * tt);
    yaw = env * 25 * deg * Math.sin(2 * Math.PI * 0.5 * tt);
    roll = env * 4 * deg * Math.sin(2 * Math.PI * 1.0 * tt);
    y = env * 0.01 * Math.sin(2 * Math.PI * 2 * tt);
  } else if (t >= 7 && t < 9) {
    // fast turns: 0 -> +90 deg in 0.35 s, hold, -> -60 deg in 0.45 s, hold, -> 0 in 0.35 s.
    if (t < 7.35) yaw = ramp(t, 7, 7.35, 0, 90 * deg);
    else if (t < 7.65) yaw = 90 * deg;
    else if (t < 8.1) yaw = ramp(t, 7.65, 8.1, 90 * deg, -60 * deg);
    else if (t < 8.4) yaw = -60 * deg;
    else yaw = ramp(t, 8.4, 8.75, -60 * deg, 0);
  } else if (t >= 9 && t < 10) {
    // fast side step: 0.4 m in 0.25 s (peak about 2.4 m/s), hold, back.
    if (t < 9.25) x = ramp(t, 9, 9.25, 0, 0.4);
    else if (t < 9.6) x = 0.4;
    else x = ramp(t, 9.6, 9.85, 0.4, 0);
  }
  return { p: [x, y, 0], q: quatFromYawRollPitch(yaw, roll) };
}

/**
 * Pose for frame f, including synthetic tracking noise during the noisy-hold phase.
 * Noise is a deterministic function of (seed, frame), so every engine gets identical input.
 */
export function poseAtFrame(f: number, seed = 1): Pose {
  const t = f / FPS;
  const base = cleanPose(t);
  if (t >= 10 && t < 12) {
    const rnd = mulberry32((seed * 7919 + f * 104729) >>> 0);
    const yaw = gaussian(rnd) * NOISE.yawSigmaRad;
    return {
      p: [
        base.p[0] + gaussian(rnd) * NOISE.posSigmaM,
        base.p[1] + gaussian(rnd) * NOISE.posSigmaM,
        base.p[2] + gaussian(rnd) * NOISE.posSigmaM,
      ],
      q: quatFromYawRollPitch(yaw, 0),
    };
  }
  return base;
}

export function phaseOf(f: number): string {
  const t = f / FPS;
  for (const ph of PHASES) if (t >= ph.t0 && t < ph.t1) return ph.name;
  return 'final-rest';
}

// ---------------------------------------------------------------------------------------------
// Scenes
// ---------------------------------------------------------------------------------------------

export const EDGE_STRUCTURAL = 0;
export const EDGE_SHEAR = 1;
export const EDGE_BEND = 2;

export interface SceneDef {
  kind: 'cloth' | 'chain';
  size: string;
  n: number;
  /** Body-local rest positions (also the initial positions, since pose(0) = identity). */
  restLocal: Float32Array;
  mass: Float32Array;
  /** Indices of pinned particles (they follow the body pose kinematically). */
  pinned: Uint32Array;
  isPinned: Uint8Array;
  /** Edge particle pairs, kinds and rest lengths. Edges between two pinned particles are omitted. */
  edges: Uint32Array;
  edgeKind: Uint8Array;
  rest: Float32Array;
  /** Triangles of the cloth surface (render + Rapier soft-body surface); empty for the chain. */
  triangles: Uint32Array;
  particleRadius: number;
  colliders: Collider[];
  /** Index of the pendant particle (chain only), else -1. */
  pendant: number;
}

export const CLOTH_SIZES: Record<string, [number, number]> = {
  S: [24, 12], // 288 particles
  M: [48, 24], // 1152 particles
  L: [64, 32], // 2048 particles
};
export const CHAIN_SIZES: Record<string, number> = {
  '40': 40, // links
  '80': 80,
};

function finishEdges(
  restLocal: Float32Array,
  isPinned: Uint8Array,
  pairs: number[],
  kinds: number[],
): { edges: Uint32Array; edgeKind: Uint8Array; rest: Float32Array } {
  const e: number[] = [];
  const k: number[] = [];
  const r: number[] = [];
  for (let i = 0; i < kinds.length; i++) {
    const a = pairs[2 * i];
    const b = pairs[2 * i + 1];
    if (isPinned[a] && isPinned[b]) continue;
    e.push(a, b);
    k.push(kinds[i]);
    r.push(
      Math.hypot(
        restLocal[3 * a] - restLocal[3 * b],
        restLocal[3 * a + 1] - restLocal[3 * b + 1],
        restLocal[3 * a + 2] - restLocal[3 * b + 2],
      ),
    );
  }
  return { edges: new Uint32Array(e), edgeKind: new Uint8Array(k), rest: new Float32Array(r) };
}

/**
 * Garment-like tube (the body of a T-shirt without sleeves), pinned on its top ring just above
 * the shoulders and tapering towards the torso, so the lower part touches the torso capsules.
 */
export function buildCloth(size: keyof typeof CLOTH_SIZES | string): SceneDef {
  const dims = CLOTH_SIZES[size];
  if (!dims) throw new Error(`unknown cloth size ${size}`);
  const [nu, nv] = dims;
  const n = nu * nv;
  const restLocal = new Float32Array(3 * n);
  const topY = 1.42;
  const length = 0.55;
  for (let row = 0; row < nv; row++) {
    const v = row / (nv - 1);
    const a = 0.26 + (0.205 - 0.26) * v;
    const b = 0.17 + (0.145 - 0.17) * v;
    const y = topY - length * v;
    for (let k = 0; k < nu; k++) {
      const th = (2 * Math.PI * k) / nu;
      const i = row * nu + k;
      restLocal[3 * i] = a * Math.cos(th);
      restLocal[3 * i + 1] = y;
      restLocal[3 * i + 2] = b * Math.sin(th);
    }
  }
  const isPinned = new Uint8Array(n);
  const pinned: number[] = [];
  for (let k = 0; k < nu; k++) {
    isPinned[k] = 1;
    pinned.push(k);
  }
  const pairs: number[] = [];
  const kinds: number[] = [];
  const id = (row: number, k: number) => row * nu + (((k % nu) + nu) % nu);
  for (let row = 0; row < nv; row++) {
    for (let k = 0; k < nu; k++) {
      pairs.push(id(row, k), id(row, k + 1));
      kinds.push(EDGE_STRUCTURAL);
      if (row + 1 < nv) {
        pairs.push(id(row, k), id(row + 1, k));
        kinds.push(EDGE_STRUCTURAL);
        pairs.push(id(row, k), id(row + 1, k + 1));
        kinds.push(EDGE_SHEAR);
        pairs.push(id(row, k + 1), id(row + 1, k));
        kinds.push(EDGE_SHEAR);
      }
      pairs.push(id(row, k), id(row, k + 2));
      kinds.push(EDGE_BEND);
      if (row + 2 < nv) {
        pairs.push(id(row, k), id(row + 2, k));
        kinds.push(EDGE_BEND);
      }
    }
  }
  const tris: number[] = [];
  for (let row = 0; row + 1 < nv; row++) {
    for (let k = 0; k < nu; k++) {
      const a = id(row, k);
      const b = id(row, k + 1);
      const c = id(row + 1, k);
      const d = id(row + 1, k + 1);
      // outward-facing winding for a tube around +y with angle increasing from +x to +z
      tris.push(a, c, b, b, c, d);
    }
  }
  const totalMass = 0.2; // kg, synthetic
  const mass = new Float32Array(n).fill(totalMass / n);
  return {
    kind: 'cloth',
    size: String(size),
    n,
    restLocal,
    mass,
    pinned: new Uint32Array(pinned),
    isPinned,
    ...finishEdges(restLocal, isPinned, pairs, kinds),
    triangles: new Uint32Array(tris),
    particleRadius: 0.006,
    colliders: BODY_PROXY,
    pendant: -1,
  };
}

/**
 * Necklace: an open chain of `links` segments, 0.50 m long, whose two ends are pinned 3 cm apart
 * at the back of the neck (the clasp), laid out as a circle around the neck. A pendant
 * (4 g) hangs from the middle particle.
 */
export function buildChain(size: keyof typeof CHAIN_SIZES | string): SceneDef {
  const links = CHAIN_SIZES[size];
  if (!links) throw new Error(`unknown chain size ${size}`);
  const n = links + 1;
  const total = 0.5;
  const gap = 0.03;
  // Solve R(2*pi - 2*phi0) = total with 2 R sin(phi0) = gap.
  let R = total / (2 * Math.PI);
  for (let it = 0; it < 50; it++) {
    const phi0 = Math.asin(Math.min(1, gap / (2 * R)));
    R = total / (2 * Math.PI - 2 * phi0);
  }
  const phi0 = Math.asin(gap / (2 * R));
  const y = 1.56;
  const restLocal = new Float32Array(3 * n);
  for (let i = 0; i < n; i++) {
    const phi = phi0 + ((2 * Math.PI - 2 * phi0) * i) / links;
    restLocal[3 * i] = R * Math.sin(phi);
    restLocal[3 * i + 1] = y;
    restLocal[3 * i + 2] = -R * Math.cos(phi);
  }
  const isPinned = new Uint8Array(n);
  isPinned[0] = 1;
  isPinned[n - 1] = 1;
  const pairs: number[] = [];
  const kinds: number[] = [];
  for (let i = 0; i < links; i++) {
    pairs.push(i, i + 1);
    kinds.push(EDGE_STRUCTURAL);
  }
  const chainMass = 0.006;
  const mass = new Float32Array(n).fill(chainMass / n);
  const pendant = Math.floor(n / 2);
  mass[pendant] += 0.004;
  return {
    kind: 'chain',
    size: String(size),
    n,
    restLocal,
    mass,
    pinned: new Uint32Array([0, n - 1]),
    isPinned,
    ...finishEdges(restLocal, isPinned, pairs, kinds),
    triangles: new Uint32Array(0),
    particleRadius: 0.003,
    colliders: BODY_PROXY,
    pendant,
  };
}

export function buildScene(kind: string, size: string): SceneDef {
  if (kind === 'cloth') return buildCloth(size);
  if (kind === 'chain') return buildChain(size);
  throw new Error(`unknown scene ${kind}`);
}

/** World positions of the pinned particles for a pose (targets for the kinematic pins). */
export function pinTargets(scene: SceneDef, pose: Pose, out: Float32Array): void {
  for (let j = 0; j < scene.pinned.length; j++) {
    const i = scene.pinned[j];
    const w = transformPoint(pose, [scene.restLocal[3 * i], scene.restLocal[3 * i + 1], scene.restLocal[3 * i + 2]]);
    out[3 * j] = w[0];
    out[3 * j + 1] = w[1];
    out[3 * j + 2] = w[2];
  }
}
