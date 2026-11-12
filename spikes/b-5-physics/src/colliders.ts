// Packed world-space collider representation shared by the XPBD solver and the metrics.
// Each collider is 7 floats: ax, ay, az, bx, by, bz, r (a sphere has a == b).

import { type Pose, capsuleSdf, rotateInto } from './math';
import type { Collider } from './scene';

export const COLLIDER_STRIDE = 7;

export function packColliders(colliders: Collider[]): Float64Array {
  const out = new Float64Array(colliders.length * COLLIDER_STRIDE);
  colliders.forEach((c, k) => {
    const o = k * COLLIDER_STRIDE;
    const a = c.kind === 'capsule' ? c.a : c.c;
    const b = c.kind === 'capsule' ? c.b : c.c;
    out.set([a[0], a[1], a[2], b[0], b[1], b[2], c.r], o);
  });
  return out;
}

/** Transform packed body-local colliders to world space for a pose. */
export function transformColliders(local: Float64Array, pose: Pose, out: Float64Array): void {
  const tmp = [0, 0, 0];
  for (let o = 0; o < local.length; o += COLLIDER_STRIDE) {
    rotateInto(pose.q, local[o], local[o + 1], local[o + 2], tmp, 0);
    out[o] = tmp[0] + pose.p[0];
    out[o + 1] = tmp[1] + pose.p[1];
    out[o + 2] = tmp[2] + pose.p[2];
    rotateInto(pose.q, local[o + 3], local[o + 4], local[o + 5], tmp, 0);
    out[o + 3] = tmp[0] + pose.p[0];
    out[o + 4] = tmp[1] + pose.p[1];
    out[o + 5] = tmp[2] + pose.p[2];
    out[o + 6] = local[o + 6];
  }
}

/**
 * Signed distance from a point to the union of packed world colliders.
 * Writes the normal of the nearest collider into n; returns the distance and sets idx[0].
 */
export function unionSdf(
  world: Float64Array,
  x: number,
  y: number,
  z: number,
  n: Float64Array,
  idx?: Int32Array,
): number {
  let best = Infinity;
  const tn = new Float64Array(3);
  for (let o = 0, k = 0; o < world.length; o += COLLIDER_STRIDE, k++) {
    const d = capsuleSdf(x, y, z, world[o], world[o + 1], world[o + 2], world[o + 3], world[o + 4], world[o + 5], world[o + 6], tn);
    if (d < best) {
      best = d;
      n[0] = tn[0];
      n[1] = tn[1];
      n[2] = tn[2];
      if (idx) idx[0] = k;
    }
  }
  return best;
}
