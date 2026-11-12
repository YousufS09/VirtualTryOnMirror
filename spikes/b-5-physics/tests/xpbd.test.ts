import { describe, expect, it } from 'vitest';
import { XpbdSim, geodesicToPins, projectDistance } from '../src/engines/xpbd';
import { IDENTITY_POSE, type Pose, quatFromYawRollPitch } from '../src/math';
import { MetricsAccumulator } from '../src/metrics';
import { EDGE_STRUCTURAL, FRAMES, type SceneDef, buildChain, buildCloth, poseAtFrame } from '../src/scene';

describe('projectDistance (XPBD distance constraint)', () => {
  it('equal masses move symmetrically to the rest length in one projection', () => {
    const x = new Float32Array([0, 0, 0, 2, 0, 0]);
    const w = new Float32Array([1, 1]);
    const C = projectDistance(x, w, 0, 1, 1, 0);
    expect(C).toBeCloseTo(1, 6);
    expect(x[0]).toBeCloseTo(0.5, 6);
    expect(x[3]).toBeCloseTo(1.5, 6);
  });
  it('a pinned particle (w = 0) does not move', () => {
    const x = new Float32Array([0, 0, 0, 0, -2, 0]);
    const w = new Float32Array([0, 1]);
    projectDistance(x, w, 0, 1, 1, 0);
    expect(x[1]).toBe(0);
    expect(x[4]).toBeCloseTo(-1, 6);
  });
  it('compliance reduces the correction (soft constraint)', () => {
    const x = new Float32Array([0, 0, 0, 2, 0, 0]);
    const w = new Float32Array([1, 1]);
    projectDistance(x, w, 0, 1, 1, 2); // alphaTilde = 2 -> dl = -1 / 4
    expect(x[3] - x[0]).toBeCloseTo(1.5, 6);
  });
  it('mass-weighted correction conserves the centre of mass', () => {
    const x = new Float32Array([0, 0, 0, 3, 0, 0]);
    const w = new Float32Array([1, 0.5]); // masses 1 and 2
    const com0 = (1 * x[0] + 2 * x[3]) / 3;
    projectDistance(x, w, 0, 1, 1, 0);
    expect((1 * x[0] + 2 * x[3]) / 3).toBeCloseTo(com0, 6);
    expect(x[3] - x[0]).toBeCloseTo(1, 6);
  });
});

describe('tethers (long-range attachment)', () => {
  it('geodesic distance along the chain goes to the nearest clasp end', () => {
    const s = buildChain('40');
    const g = geodesicToPins(s);
    const link = s.rest[0];
    expect(g.dist[0]).toBe(0);
    expect(g.pin[5]).toBe(0);
    expect(g.dist[5]).toBeCloseTo(5 * link, 5);
    expect(g.pin[38]).toBe(40);
    expect(g.dist[38]).toBeCloseTo(2 * link, 5);
  });
  it('cloth particles tether to the pin at the top of their column', () => {
    const s = buildCloth('S'); // 24 around, 12 rows
    const g = geodesicToPins(s);
    expect(g.pin[24 * 5 + 7]).toBe(7);
  });
  it('a particle with no structural path to a pin gets no tether and falls freely', () => {
    const s = pendulumScene();
    s.edges = new Uint32Array(0); // no edges at all
    s.edgeKind = new Uint8Array(0);
    s.rest = new Float32Array(0);
    const sim = new XpbdSim({ tethers: true });
    sim.init(s, IDENTITY_POSE, 1 / 60);
    for (let f = 0; f < 60; f++) sim.step(IDENTITY_POSE);
    // unreachable from a pin over structural edges -> no tether -> it falls freely
    expect(sim.x[4]).toBeLessThan(0);
  });
});

/** Minimal scene: one pinned particle and one free particle (pendulum), no colliders. */
function pendulumScene(): SceneDef {
  return {
    kind: 'chain',
    size: 'test',
    n: 2,
    restLocal: new Float32Array([0, 2, 0, 0.5, 2, 0]),
    mass: new Float32Array([1, 1]),
    pinned: new Uint32Array([0]),
    isPinned: new Uint8Array([1, 0]),
    edges: new Uint32Array([0, 1]),
    edgeKind: new Uint8Array([EDGE_STRUCTURAL]),
    rest: new Float32Array([0.5]),
    triangles: new Uint32Array(0),
    particleRadius: 0.01,
    colliders: [],
    pendant: -1,
  };
}

describe('XpbdSim', () => {
  it('undamped pendulum keeps its length and does not gain energy', () => {
    const sim = new XpbdSim({ damping: 0, substeps: 16 });
    const s = pendulumScene();
    sim.init(s, IDENTITY_POSE, 1 / 60);
    const energy = () => {
      // potential relative to the pivot + kinetic from the last frame displacement is noisy; use max height reached
      return sim.x[4];
    };
    let maxY = -Infinity;
    for (let f = 0; f < 600; f++) {
      sim.step(IDENTITY_POSE);
      const len = Math.hypot(sim.x[3] - sim.x[0], sim.x[4] - sim.x[1], sim.x[5] - sim.x[2]);
      expect(len).toBeCloseTo(0.5, 3);
      if (f > 30) maxY = Math.max(maxY, energy());
    }
    // released horizontally at the pivot height: it must never swing above the start height
    expect(maxY).toBeLessThanOrEqual(2 + 1e-3);
  });

  it('pushes a particle out of a capsule to at least its radius', () => {
    const s = pendulumScene();
    s.colliders = [{ kind: 'capsule', name: 'c', a: [0.5, 1.5, -1], b: [0.5, 1.5, 1], r: 0.1 }];
    const sim = new XpbdSim({ damping: 0.5 });
    sim.init(s, IDENTITY_POSE, 1 / 60);
    // particle starts above a horizontal bar at x = 0.5 and falls onto it... it is attached at (0,2,0)
    // with length 0.5, so it swings down and hits the bar near x ~ 0.39 .. 0.5
    for (let f = 0; f < 240; f++) {
      sim.step(IDENTITY_POSE);
      const d = Math.hypot(sim.x[4] - 1.5, sim.x[3] - 0.5) - 0.1;
      expect(d).toBeGreaterThan(s.particleRadius - 1e-4);
    }
  });

  it('pins follow the body pose exactly', () => {
    const s = buildChain('40');
    const sim = new XpbdSim();
    sim.init(s, IDENTITY_POSE, 1 / 60);
    const pose: Pose = { p: [0.1, 0, 0.05], q: quatFromYawRollPitch(0.5, 0) };
    sim.step(pose);
    const m = new MetricsAccumulator(s);
    m.add(1, sim.x, pose, false);
    expect(m.result().pinErrorMm).toBeLessThan(0.01);
  });

  it('cloth M survives the full scripted motion (incl. noise) without NaN or explosion, low penetration', () => {
    const s = buildCloth('M');
    const sim = new XpbdSim();
    sim.init(s, poseAtFrame(0), 1 / 60);
    const m = new MetricsAccumulator(s);
    for (let f = 1; f <= FRAMES; f++) {
      const p = poseAtFrame(f);
      sim.step(p);
      m.add(f, sim.x, p, f === FRAMES);
    }
    const r = m.result();
    expect(r.nanFrames).toBe(0);
    expect(r.exploded).toBe(false);
    expect(r.trappedAtEnd).toBe(0);
    // particle-centre penetration must stay within the 5 mm provisional target
    expect(r.penetrationMm.max).toBeLessThanOrEqual(5);
  });

  it('chain 80 survives fast turns with the pendant; mean link stretch below 2 %', () => {
    const s = buildChain('80');
    const sim = new XpbdSim();
    sim.init(s, poseAtFrame(0), 1 / 60);
    const m = new MetricsAccumulator(s);
    for (let f = 1; f <= FRAMES; f++) {
      const p = poseAtFrame(f);
      sim.step(p);
      m.add(f, sim.x, p, f === FRAMES);
    }
    const r = m.result();
    expect(r.exploded).toBe(false);
    expect(r.stretchPct.meanEdgeMeanOverFrames).toBeLessThan(2);
    expect(r.trappedAtEnd).toBe(0);
    expect(r.penetrationMm.max).toBeLessThanOrEqual(5);
  });
});
