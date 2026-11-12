// Custom XPBD (extended position-based dynamics) particle solver for cloth and chains.
// "Small steps" variant: several substeps per frame, one constraint iteration per substep.
// Collisions: particle spheres against kinematic capsules/spheres (the body proxy), with
// position-based Coulomb friction relative to the moving collider surface.
// B-5 spike code: not production code.

import { COLLIDER_STRIDE, packColliders, transformColliders } from '../colliders';
import { type Pose, lerpPose, rotateInto, quatConj } from '../math';
import { EDGE_BEND, EDGE_SHEAR, EDGE_STRUCTURAL, type SceneDef } from '../scene';
import type { EngineConfig, Sim } from './types';

export interface XpbdConfig {
  substeps: number;
  /** Compliance (m/N) per edge kind: structural, shear, bend. */
  complianceStructural: number;
  complianceShear: number;
  complianceBend: number;
  /** Linear velocity damping rate (1/s). */
  damping: number;
  friction: number;
  /** Safety clamp on particle speed (m/s). */
  maxSpeed: number;
  gravity: number;
  /** Constraint iterations per substep (Gauss-Seidel sweeps). */
  iterations: number;
  /**
   * Long-range attachment (tether) constraints: each free particle may not get further from its
   * nearest pin than its geodesic rest distance (along structural edges) times tetherSlack.
   */
  tethers: boolean;
  tetherSlack: number;
}

export const XPBD_DEFAULTS: XpbdConfig = {
  substeps: 8,
  complianceStructural: 0,
  complianceShear: 1e-4,
  complianceBend: 0.1,
  damping: 1.0,
  friction: 0.3,
  maxSpeed: 10,
  gravity: -9.81,
  iterations: 1,
  tethers: true,
  tetherSlack: 1.0,
};

/**
 * Chain overrides: a 4 g pendant on a 6 g chain (mass ratio about 55:1 against one link) needs
 * more substeps for low stretch (tuning sweep in the B-5 evidence).
 */
export const XPBD_CHAIN_OVERRIDES: Partial<XpbdConfig> = { substeps: 24, iterations: 2 };

/**
 * Multi-source Dijkstra over structural edges from all pins. Returns for every particle the
 * nearest pin (or -1) and the geodesic rest distance to it. Exported for unit tests.
 */
export function geodesicToPins(scene: SceneDef): { pin: Int32Array; dist: Float32Array } {
  const n = scene.n;
  const adj: number[][] = Array.from({ length: n }, () => []);
  for (let e = 0; e < scene.rest.length; e++) {
    if (scene.edgeKind[e] !== EDGE_STRUCTURAL) continue;
    const a = scene.edges[2 * e];
    const b = scene.edges[2 * e + 1];
    adj[a].push(b, e);
    adj[b].push(a, e);
  }
  const dist = new Float32Array(n).fill(Infinity);
  const pin = new Int32Array(n).fill(-1);
  const done = new Uint8Array(n);
  for (const p of scene.pinned) {
    dist[p] = 0;
    pin[p] = p;
  }
  // O(n^2) selection is fine for n <= a few thousand (init only)
  for (;;) {
    let u = -1;
    let best = Infinity;
    for (let i = 0; i < n; i++) if (!done[i] && dist[i] < best) {
      best = dist[i];
      u = i;
    }
    if (u < 0) break;
    done[u] = 1;
    const l = adj[u];
    for (let k = 0; k < l.length; k += 2) {
      const v = l[k];
      const d = best + scene.rest[l[k + 1]];
      if (d < dist[v]) {
        dist[v] = d;
        pin[v] = pin[u];
      }
    }
  }
  return { pin, dist };
}

/** Project one distance constraint (XPBD, lambda starting at 0). Exported for unit tests. */
export function projectDistance(
  x: Float32Array,
  w: Float32Array,
  i: number,
  j: number,
  rest: number,
  alphaTilde: number,
): number {
  const wi = w[i];
  const wj = w[j];
  const wsum = wi + wj + alphaTilde;
  if (wsum === 0) return 0;
  const dx = x[3 * i] - x[3 * j];
  const dy = x[3 * i + 1] - x[3 * j + 1];
  const dz = x[3 * i + 2] - x[3 * j + 2];
  const len = Math.sqrt(dx * dx + dy * dy + dz * dz);
  if (len < 1e-9) return 0;
  const C = len - rest;
  const dl = -C / wsum;
  const nx = dx / len;
  const ny = dy / len;
  const nz = dz / len;
  x[3 * i] += wi * dl * nx;
  x[3 * i + 1] += wi * dl * ny;
  x[3 * i + 2] += wi * dl * nz;
  x[3 * j] -= wj * dl * nx;
  x[3 * j + 1] -= wj * dl * ny;
  x[3 * j + 2] -= wj * dl * nz;
  return C;
}

export class XpbdSim implements Sim {
  readonly name = 'xpbd';
  cfg: XpbdConfig;
  private scene!: SceneDef;
  private n = 0;
  x = new Float32Array(0);
  private xPrev = new Float32Array(0);
  private v = new Float32Array(0);
  private w = new Float32Array(0);
  private alpha = new Float32Array(0);
  private localColliders: Float64Array = new Float64Array(0);
  private worldCol: Float64Array = new Float64Array(0);
  private worldColPrev: Float64Array = new Float64Array(0);
  private pose!: Pose;
  private dt = 1 / 60;
  private subPosePrev!: Pose;
  private tetherPin: Int32Array = new Int32Array(0);
  private tetherLen: Float32Array = new Float32Array(0);

  private userCfg: Partial<XpbdConfig>;

  constructor(cfg: Partial<XpbdConfig> = {}) {
    this.userCfg = cfg;
    this.cfg = { ...XPBD_DEFAULTS, ...cfg };
  }

  init(scene: SceneDef, pose0: Pose, dt: number): void {
    this.scene = scene;
    this.n = scene.n;
    this.dt = dt;
    this.cfg = { ...XPBD_DEFAULTS, ...(scene.kind === 'chain' ? XPBD_CHAIN_OVERRIDES : {}), ...this.userCfg };
    this.x = new Float32Array(3 * this.n);
    for (let i = 0; i < this.n; i++) {
      rotateInto(pose0.q, scene.restLocal[3 * i], scene.restLocal[3 * i + 1], scene.restLocal[3 * i + 2], this.x, 3 * i);
      this.x[3 * i] += pose0.p[0];
      this.x[3 * i + 1] += pose0.p[1];
      this.x[3 * i + 2] += pose0.p[2];
    }
    this.xPrev = this.x.slice();
    this.v = new Float32Array(3 * this.n);
    this.w = new Float32Array(this.n);
    for (let i = 0; i < this.n; i++) this.w[i] = scene.isPinned[i] ? 0 : 1 / scene.mass[i];
    this.alpha = new Float32Array(scene.edgeKind.length);
    for (let e = 0; e < scene.edgeKind.length; e++) {
      const k = scene.edgeKind[e];
      this.alpha[e] = k === EDGE_BEND ? this.cfg.complianceBend : k === EDGE_SHEAR ? this.cfg.complianceShear : this.cfg.complianceStructural;
    }
    this.localColliders = packColliders(scene.colliders);
    this.worldCol = new Float64Array(this.localColliders.length);
    this.worldColPrev = new Float64Array(this.localColliders.length);
    if (this.cfg.tethers) {
      const g = geodesicToPins(scene);
      this.tetherPin = g.pin;
      this.tetherLen = g.dist.map((d) => d * this.cfg.tetherSlack);
    }
    this.pose = pose0;
    this.subPosePrev = pose0;
    transformColliders(this.localColliders, pose0, this.worldCol);
  }

  step(pose: Pose): void {
    const { substeps, damping, friction, maxSpeed, gravity } = this.cfg;
    const h = this.dt / substeps;
    const x = this.x;
    const xp = this.xPrev;
    const v = this.v;
    const w = this.w;
    const n = this.n;
    const scene = this.scene;
    const edges = scene.edges;
    const rest = scene.rest;
    const alpha = this.alpha;
    const ne = rest.length;
    const pr = scene.particleRadius;
    const damp = Math.exp(-damping * h);
    const maxSpeed2 = maxSpeed * maxSpeed;
    const invH2 = 1 / (h * h);
    const start = this.pose;
    const tmp = [0, 0, 0];
    for (let s = 1; s <= substeps; s++) {
      const sp = lerpPose(start, pose, s / substeps);
      // colliders at the start and end of this substep (for friction relative to the surface)
      this.worldColPrev.set(this.worldCol);
      transformColliders(this.localColliders, sp, this.worldCol);
      // predict
      for (let i = 0; i < n; i++) {
        const o = 3 * i;
        xp[o] = x[o];
        xp[o + 1] = x[o + 1];
        xp[o + 2] = x[o + 2];
        if (w[i] === 0) {
          // kinematic pin: follow the interpolated body pose
          rotateInto(sp.q, scene.restLocal[o], scene.restLocal[o + 1], scene.restLocal[o + 2], tmp, 0);
          x[o] = tmp[0] + sp.p[0];
          x[o + 1] = tmp[1] + sp.p[1];
          x[o + 2] = tmp[2] + sp.p[2];
          continue;
        }
        v[o + 1] += gravity * h;
        x[o] += v[o] * h;
        x[o + 1] += v[o + 1] * h;
        x[o + 2] += v[o + 2] * h;
      }
      // distance constraints (Gauss-Seidel)
      for (let it = 0; it < this.cfg.iterations; it++) {
        for (let e = 0; e < ne; e++) {
          projectDistance(x, w, edges[2 * e], edges[2 * e + 1], rest[e], alpha[e] * invH2);
        }
      }
      if (this.cfg.tethers) this.projectTethers();
      // collisions + friction
      this.collide(pr, friction, sp);
      // velocity update, damping, clamp
      const invh = 1 / h;
      for (let i = 0; i < n; i++) {
        const o = 3 * i;
        if (w[i] === 0) {
          v[o] = (x[o] - xp[o]) * invh;
          v[o + 1] = (x[o + 1] - xp[o + 1]) * invh;
          v[o + 2] = (x[o + 2] - xp[o + 2]) * invh;
          continue;
        }
        let vx = (x[o] - xp[o]) * invh * damp;
        let vy = (x[o + 1] - xp[o + 1]) * invh * damp;
        let vz = (x[o + 2] - xp[o + 2]) * invh * damp;
        const s2 = vx * vx + vy * vy + vz * vz;
        if (s2 > maxSpeed2) {
          const k = maxSpeed / Math.sqrt(s2);
          vx *= k;
          vy *= k;
          vz *= k;
        }
        v[o] = vx;
        v[o + 1] = vy;
        v[o + 2] = vz;
      }
      this.subPosePrev = sp;
    }
    this.pose = pose;
  }

  /** Long-range attachment: unilateral max-distance constraint to the nearest pin. */
  private projectTethers(): void {
    const x = this.x;
    const pin = this.tetherPin;
    const len = this.tetherLen;
    for (let i = 0; i < this.n; i++) {
      const p = pin[i];
      if (p < 0 || p === i || this.w[i] === 0) continue;
      const dx = x[3 * i] - x[3 * p];
      const dy = x[3 * i + 1] - x[3 * p + 1];
      const dz = x[3 * i + 2] - x[3 * p + 2];
      const d = Math.sqrt(dx * dx + dy * dy + dz * dz);
      if (d <= len[i]) continue;
      const k = (d - len[i]) / d;
      x[3 * i] -= dx * k;
      x[3 * i + 1] -= dy * k;
      x[3 * i + 2] -= dz * k;
    }
  }

  private collide(pr: number, mu: number, sp: Pose): void {
    const x = this.x;
    const xp = this.xPrev;
    const w = this.w;
    const wc = this.worldCol;
    const nc = wc.length;
    const prevPose = this.subPosePrev;
    const qInv = quatConj(sp.q);
    const lp = [0, 0, 0];
    const prevPt = [0, 0, 0];
    for (let i = 0; i < this.n; i++) {
      if (w[i] === 0) continue;
      const o = 3 * i;
      for (let c = 0; c < nc; c += COLLIDER_STRIDE) {
        const px = x[o];
        const py = x[o + 1];
        const pz = x[o + 2];
        const ax = wc[c];
        const ay = wc[c + 1];
        const az = wc[c + 2];
        const abx = wc[c + 3] - ax;
        const aby = wc[c + 4] - ay;
        const abz = wc[c + 5] - az;
        const len2 = abx * abx + aby * aby + abz * abz;
        let t = len2 > 0 ? ((px - ax) * abx + (py - ay) * aby + (pz - az) * abz) / len2 : 0;
        t = t < 0 ? 0 : t > 1 ? 1 : t;
        const dx = px - (ax + abx * t);
        const dy = py - (ay + aby * t);
        const dz = pz - (az + abz * t);
        const d2 = dx * dx + dy * dy + dz * dz;
        const rr = wc[c + 6] + pr;
        if (d2 >= rr * rr) continue;
        const d = Math.sqrt(d2);
        let nx = 0;
        let ny = 0;
        let nz = 1;
        if (d > 1e-9) {
          nx = dx / d;
          ny = dy / d;
          nz = dz / d;
        }
        const pen = rr - d;
        x[o] += nx * pen;
        x[o + 1] += ny * pen;
        x[o + 2] += nz * pen;
        if (mu > 0) {
          // displacement of the collider surface at this point during the substep
          rotateInto(qInv, x[o] - sp.p[0], x[o + 1] - sp.p[1], x[o + 2] - sp.p[2], lp, 0);
          rotateInto(prevPose.q, lp[0], lp[1], lp[2], prevPt, 0);
          const sdx = x[o] - (prevPt[0] + prevPose.p[0]);
          const sdy = x[o + 1] - (prevPt[1] + prevPose.p[1]);
          const sdz = x[o + 2] - (prevPt[2] + prevPose.p[2]);
          // relative displacement
          let rx = x[o] - xp[o] - sdx;
          let ry = x[o + 1] - xp[o + 1] - sdy;
          let rz = x[o + 2] - xp[o + 2] - sdz;
          const rn = rx * nx + ry * ny + rz * nz;
          rx -= rn * nx;
          ry -= rn * ny;
          rz -= rn * nz;
          const tl = Math.sqrt(rx * rx + ry * ry + rz * rz);
          if (tl > 1e-12) {
            const k = tl < mu * pen ? 1 : (mu * pen) / tl;
            x[o] -= rx * k;
            x[o + 1] -= ry * k;
            x[o + 2] -= rz * k;
          }
        }
      }
    }
  }

  read(out: Float32Array): void {
    out.set(this.x);
  }

  info(): EngineConfig {
    return { ...this.cfg, language: 'TypeScript (JS JIT)', threads: 1 };
  }

  dispose(): void {
    /* nothing to free */
  }
}
