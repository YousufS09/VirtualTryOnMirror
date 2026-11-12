// Small allocation-light vector/quaternion helpers shared by the scene, metrics and engines.
// B-5 spike code: not production code.

export type V3 = [number, number, number];
export type Quat = [number, number, number, number]; // x, y, z, w

/** Rigid transform of the whole body proxy (synthetic motion). */
export interface Pose {
  p: V3;
  q: Quat;
}

export const IDENTITY_POSE: Pose = { p: [0, 0, 0], q: [0, 0, 0, 1] };

export function quatMul(a: Quat, b: Quat): Quat {
  const [ax, ay, az, aw] = a;
  const [bx, by, bz, bw] = b;
  return [
    aw * bx + ax * bw + ay * bz - az * by,
    aw * by - ax * bz + ay * bw + az * bx,
    aw * bz + ax * by - ay * bx + az * bw,
    aw * bw - ax * bx - ay * by - az * bz,
  ];
}

export function quatConj(q: Quat): Quat {
  return [-q[0], -q[1], -q[2], q[3]];
}

export function quatAxisAngle(axis: V3, angle: number): Quat {
  const s = Math.sin(angle / 2);
  return [axis[0] * s, axis[1] * s, axis[2] * s, Math.cos(angle / 2)];
}

/** Yaw about +y, then roll (lean) about +z, then pitch about +x, applied in body frame. */
export function quatFromYawRollPitch(yaw: number, roll: number, pitch = 0): Quat {
  const qy = quatAxisAngle([0, 1, 0], yaw);
  const qz = quatAxisAngle([0, 0, 1], roll);
  const qx = quatAxisAngle([1, 0, 0], pitch);
  return quatMul(quatMul(qy, qz), qx);
}

export function quatNormalize(q: Quat): Quat {
  const l = Math.hypot(q[0], q[1], q[2], q[3]) || 1;
  return [q[0] / l, q[1] / l, q[2] / l, q[3] / l];
}

export function quatSlerp(a: Quat, b: Quat, t: number): Quat {
  let [bx, by, bz, bw] = b;
  let cos = a[0] * bx + a[1] * by + a[2] * bz + a[3] * bw;
  if (cos < 0) {
    cos = -cos;
    bx = -bx;
    by = -by;
    bz = -bz;
    bw = -bw;
  }
  if (cos > 0.9995) {
    return quatNormalize([
      a[0] + (bx - a[0]) * t,
      a[1] + (by - a[1]) * t,
      a[2] + (bz - a[2]) * t,
      a[3] + (bw - a[3]) * t,
    ]);
  }
  const th = Math.acos(cos);
  const s = Math.sin(th);
  const wa = Math.sin((1 - t) * th) / s;
  const wb = Math.sin(t * th) / s;
  return [a[0] * wa + bx * wb, a[1] * wa + by * wb, a[2] * wa + bz * wb, a[3] * wa + bw * wb];
}

/** Rotation angle (rad) and unit axis of quaternion q. */
export function quatToAxisAngle(q: Quat): { axis: V3; angle: number } {
  let [x, y, z, w] = quatNormalize(q);
  if (w < 0) {
    x = -x;
    y = -y;
    z = -z;
    w = -w;
  }
  const s = Math.sqrt(Math.max(0, 1 - w * w));
  const angle = 2 * Math.acos(Math.min(1, w));
  if (s < 1e-9) return { axis: [1, 0, 0], angle: 0 };
  return { axis: [x / s, y / s, z / s], angle };
}

/** out = q * v (rotate vector). Writes into out at offset o. */
export function rotateInto(q: Quat, x: number, y: number, z: number, out: Float32Array | number[], o = 0): void {
  const [qx, qy, qz, qw] = q;
  // t = 2 * cross(q.xyz, v)
  const tx = 2 * (qy * z - qz * y);
  const ty = 2 * (qz * x - qx * z);
  const tz = 2 * (qx * y - qy * x);
  out[o] = x + qw * tx + (qy * tz - qz * ty);
  out[o + 1] = y + qw * ty + (qz * tx - qx * tz);
  out[o + 2] = z + qw * tz + (qx * ty - qy * tx);
}

export function transformPoint(pose: Pose, v: V3): V3 {
  const out: V3 = [0, 0, 0];
  rotateInto(pose.q, v[0], v[1], v[2], out, 0);
  out[0] += pose.p[0];
  out[1] += pose.p[1];
  out[2] += pose.p[2];
  return out;
}

export function inverseTransformPoint(pose: Pose, v: V3): V3 {
  const out: V3 = [0, 0, 0];
  rotateInto(quatConj(pose.q), v[0] - pose.p[0], v[1] - pose.p[1], v[2] - pose.p[2], out, 0);
  return out;
}

export function lerpPose(a: Pose, b: Pose, t: number): Pose {
  return {
    p: [a.p[0] + (b.p[0] - a.p[0]) * t, a.p[1] + (b.p[1] - a.p[1]) * t, a.p[2] + (b.p[2] - a.p[2]) * t],
    q: quatSlerp(a.q, b.q, t),
  };
}

/**
 * Signed distance from point (px,py,pz) to a capsule (segment a-b, radius r).
 * Writes the outward unit normal into n (length 3) and returns the distance.
 */
export function capsuleSdf(
  px: number,
  py: number,
  pz: number,
  ax: number,
  ay: number,
  az: number,
  bx: number,
  by: number,
  bz: number,
  r: number,
  n: Float64Array | number[],
): number {
  const abx = bx - ax;
  const aby = by - ay;
  const abz = bz - az;
  const apx = px - ax;
  const apy = py - ay;
  const apz = pz - az;
  const len2 = abx * abx + aby * aby + abz * abz;
  let t = len2 > 0 ? (apx * abx + apy * aby + apz * abz) / len2 : 0;
  t = t < 0 ? 0 : t > 1 ? 1 : t;
  const dx = px - (ax + abx * t);
  const dy = py - (ay + aby * t);
  const dz = pz - (az + abz * t);
  const d = Math.sqrt(dx * dx + dy * dy + dz * dz);
  if (d > 1e-12) {
    n[0] = dx / d;
    n[1] = dy / d;
    n[2] = dz / d;
  } else {
    n[0] = 0;
    n[1] = 0;
    n[2] = 1;
  }
  return d - r;
}

export function sphereSdf(
  px: number,
  py: number,
  pz: number,
  cx: number,
  cy: number,
  cz: number,
  r: number,
  n: Float64Array | number[],
): number {
  return capsuleSdf(px, py, pz, cx, cy, cz, cx, cy, cz, r, n);
}

/** Deterministic PRNG (mulberry32). */
export function mulberry32(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Standard normal sample from a uniform PRNG (Box-Muller). */
export function gaussian(rand: () => number): number {
  const u = Math.max(1e-12, rand());
  const v = rand();
  return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
}

export function percentile(sorted: ArrayLike<number>, p: number): number {
  if (sorted.length === 0) return NaN;
  const idx = (sorted.length - 1) * p;
  const lo = Math.floor(idx);
  const hi = Math.ceil(idx);
  return sorted[lo] + (sorted[hi] - sorted[lo]) * (idx - lo);
}
