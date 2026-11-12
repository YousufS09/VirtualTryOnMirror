import { describe, expect, it } from 'vitest';
import {
  capsuleSdf,
  inverseTransformPoint,
  percentile,
  quatFromYawRollPitch,
  quatSlerp,
  quatToAxisAngle,
  transformPoint,
} from '../src/math';
import { angularVelocity, capsuleFrame } from '../src/engines/common';

describe('capsuleSdf', () => {
  const n = [0, 0, 0];
  it('is negative inside, zero on the surface, positive outside', () => {
    // vertical capsule from (0,0,0) to (0,1,0), r = 0.1
    expect(capsuleSdf(0, 0.5, 0, 0, 0, 0, 0, 1, 0, 0.1, n)).toBeCloseTo(-0.1, 9);
    expect(capsuleSdf(0.1, 0.5, 0, 0, 0, 0, 0, 1, 0, 0.1, n)).toBeCloseTo(0, 9);
    expect(capsuleSdf(0.3, 0.5, 0, 0, 0, 0, 0, 1, 0, 0.1, n)).toBeCloseTo(0.2, 9);
    expect(n).toEqual([1, 0, 0]);
  });
  it('uses the spherical caps beyond the segment ends', () => {
    expect(capsuleSdf(0, 1.3, 0, 0, 0, 0, 0, 1, 0, 0.1, n)).toBeCloseTo(0.2, 9);
    expect(n[1]).toBeCloseTo(1, 9);
    expect(capsuleSdf(0, -0.05, 0, 0, 0, 0, 0, 1, 0, 0.1, n)).toBeCloseTo(-0.05, 9);
  });
  it('degenerates to a sphere when a == b', () => {
    expect(capsuleSdf(0, 0, 0.5, 0, 0, 0, 0, 0, 0, 0.2, n)).toBeCloseTo(0.3, 9);
  });
});

describe('poses and quaternions', () => {
  it('transformPoint and inverseTransformPoint are inverses', () => {
    const pose = { p: [0.1, -0.2, 0.3] as [number, number, number], q: quatFromYawRollPitch(0.7, 0.2, -0.1) };
    const v: [number, number, number] = [0.3, 1.4, -0.2];
    const back = inverseTransformPoint(pose, transformPoint(pose, v));
    back.forEach((c, i) => expect(c).toBeCloseTo(v[i], 6));
  });
  it('yaw of 90 degrees maps +x to -z', () => {
    const w = transformPoint({ p: [0, 0, 0], q: quatFromYawRollPitch(Math.PI / 2, 0) }, [1, 0, 0]);
    expect(w[0]).toBeCloseTo(0, 9);
    expect(w[2]).toBeCloseTo(-1, 9);
  });
  it('slerp halfway gives half the angle', () => {
    const a = quatFromYawRollPitch(0, 0);
    const b = quatFromYawRollPitch(1.2, 0);
    expect(quatToAxisAngle(quatSlerp(a, b, 0.5)).angle).toBeCloseTo(0.6, 6);
  });
  it('angularVelocity recovers yaw rate', () => {
    const w = angularVelocity(quatFromYawRollPitch(0.1, 0), quatFromYawRollPitch(0.2, 0), 0.01);
    expect(w[1]).toBeCloseTo(10, 4);
    expect(Math.abs(w[0]) + Math.abs(w[2])).toBeLessThan(1e-6);
  });
  it('capsuleFrame aligns +y with the capsule axis', () => {
    const f = capsuleFrame({ kind: 'capsule', name: 't', a: [-0.2, 1, 0], b: [0.2, 1, 0], r: 0.05 });
    const y = transformPoint({ p: [0, 0, 0], q: f.q }, [0, 1, 0]);
    expect(Math.abs(y[0])).toBeCloseTo(1, 6);
    expect(f.halfHeight).toBeCloseTo(0.2, 9);
    expect(f.mid).toEqual([0, 1, 0]);
  });
});

describe('percentile', () => {
  it('interpolates linearly', () => {
    expect(percentile([0, 10], 0.5)).toBe(5);
    expect(percentile([1, 2, 3, 4, 5], 0.95)).toBeCloseTo(4.8, 9);
  });
});
