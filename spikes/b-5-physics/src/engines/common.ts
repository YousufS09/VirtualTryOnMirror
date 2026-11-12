import { type Pose, type Quat, type V3, quatConj, quatMul, quatToAxisAngle, rotateInto } from '../math';
import type { Capsule, SceneDef } from '../scene';

/** Quaternion rotating +y onto the capsule axis, plus midpoint and half-height. */
export function capsuleFrame(c: Capsule): { mid: V3; q: Quat; halfHeight: number } {
  const d: V3 = [c.b[0] - c.a[0], c.b[1] - c.a[1], c.b[2] - c.a[2]];
  const len = Math.hypot(d[0], d[1], d[2]);
  const u: V3 = [d[0] / len, d[1] / len, d[2] / len];
  // rotation from (0,1,0) to u
  const dot = u[1];
  let q: Quat;
  if (dot > 0.999999) q = [0, 0, 0, 1];
  else if (dot < -0.999999) q = [1, 0, 0, 0];
  else {
    // axis = y x u = (u.z, 0, -u.x)
    const ax: V3 = [u[2], 0, -u[0]];
    const al = Math.hypot(ax[0], ax[1], ax[2]);
    const ang = Math.acos(dot);
    const s = Math.sin(ang / 2) / al;
    q = [ax[0] * s, ax[1] * s, ax[2] * s, Math.cos(ang / 2)];
  }
  return {
    mid: [(c.a[0] + c.b[0]) / 2, (c.a[1] + c.b[1]) / 2, (c.a[2] + c.b[2]) / 2],
    q,
    halfHeight: len / 2,
  };
}

/** World position of particle i at pose (from its body-local rest position). */
export function particleWorld(scene: SceneDef, pose: Pose, i: number, out: number[] | Float32Array, o = 0): void {
  rotateInto(pose.q, scene.restLocal[3 * i], scene.restLocal[3 * i + 1], scene.restLocal[3 * i + 2], out, o);
  out[o] += pose.p[0];
  out[o + 1] += pose.p[1];
  out[o + 2] += pose.p[2];
}

/** Angular velocity (world, rad/s) taking orientation qa to qb in dt. */
export function angularVelocity(qa: Quat, qb: Quat, dt: number): V3 {
  const dq = quatMul(qb, quatConj(qa));
  const { axis, angle } = quatToAxisAngle(dq);
  return [(axis[0] * angle) / dt, (axis[1] * angle) / dt, (axis[2] * angle) / dt];
}
