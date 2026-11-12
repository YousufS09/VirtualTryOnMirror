import { describe, expect, it } from 'vitest';
import { FPS, FRAMES, bodySdfLocal, buildChain, buildCloth, cleanPose, poseAtFrame } from '../src/scene';

describe('synthetic scenes', () => {
  for (const size of ['S', 'M', 'L']) {
    it(`cloth ${size}: every particle starts outside the body proxy by at least its radius`, () => {
      const s = buildCloth(size);
      for (let i = 0; i < s.n; i++) {
        const d = bodySdfLocal([s.restLocal[3 * i], s.restLocal[3 * i + 1], s.restLocal[3 * i + 2]]);
        expect(d).toBeGreaterThan(s.particleRadius);
      }
      expect(s.pinned.length).toBe(Number({ S: 24, M: 48, L: 64 }[size]));
    });
  }
  for (const size of ['40', '80']) {
    it(`chain ${size}: 0.50 m long, clasp gap 3 cm, outside the body`, () => {
      const s = buildChain(size);
      const total = s.rest.reduce((a, b) => a + b, 0);
      expect(total).toBeCloseTo(0.5, 3);
      const gap = Math.hypot(
        s.restLocal[0] - s.restLocal[3 * (s.n - 1)],
        s.restLocal[1] - s.restLocal[3 * (s.n - 1) + 1],
        s.restLocal[2] - s.restLocal[3 * (s.n - 1) + 2],
      );
      expect(gap).toBeCloseTo(0.03, 4);
      expect(s.rest.length).toBe(Number(size));
      for (let i = 0; i < s.n; i++) {
        expect(bodySdfLocal([s.restLocal[3 * i], s.restLocal[3 * i + 1], s.restLocal[3 * i + 2]])).toBeGreaterThan(s.particleRadius);
      }
    });
  }
  it('omits edges between two pinned particles', () => {
    const s = buildCloth('S');
    for (let e = 0; e < s.rest.length; e++) {
      expect(s.isPinned[s.edges[2 * e]] && s.isPinned[s.edges[2 * e + 1]]).toBeFalsy();
    }
  });
});

describe('scripted motion', () => {
  it('is deterministic, including the noise', () => {
    for (const f of [0, 100, 450, 650, 700]) expect(poseAtFrame(f, 1)).toEqual(poseAtFrame(f, 1));
    expect(poseAtFrame(650, 1)).not.toEqual(poseAtFrame(650, 2));
  });
  it('is noise-free outside the noisy-hold phase and continuous', () => {
    expect(poseAtFrame(300)).toEqual(cleanPose(300 / FPS));
    let maxJump = 0;
    for (let f = 1; f < 600; f++) {
      const a = cleanPose((f - 1) / FPS);
      const b = cleanPose(f / FPS);
      maxJump = Math.max(maxJump, Math.hypot(b.p[0] - a.p[0], b.p[1] - a.p[1], b.p[2] - a.p[2]));
    }
    // fastest motion is the side step: 0.4 m in 0.25 s with smoothstep, peak 2.4 m/s = 40 mm/frame
    expect(maxJump).toBeLessThan(0.045);
    expect(FRAMES).toBe(780);
  });
});
