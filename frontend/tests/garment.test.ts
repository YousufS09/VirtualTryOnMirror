import { describe, expect, it } from 'vitest';
import { buildMesh, Cloth, fitProjection, LM, project, type Pt, RING, ROWS, SPECS, targets, type V3 } from '../src/garment';

// Synthetic standing pose, no real person. World: metres, hip-centred, y down, z negative towards the camera.
const WORLD_BASE: Record<number, V3> = {
  [LM.lShoulder]: [0.19, -0.5, 0], [LM.rShoulder]: [-0.19, -0.5, 0],
  [LM.lElbow]: [0.24, -0.22, 0.02], [LM.rElbow]: [-0.24, -0.22, 0.02],
  [LM.lWrist]: [0.26, 0.04, -0.02], [LM.rWrist]: [-0.26, 0.04, -0.02],
  [LM.lIndex]: [0.27, 0.12, -0.03], [LM.rIndex]: [-0.27, 0.12, -0.03],
  [LM.lPinky]: [0.25, 0.11, -0.02], [LM.rPinky]: [-0.25, 0.11, -0.02],
  [LM.lHip]: [0.12, 0, 0], [LM.rHip]: [-0.12, 0, 0],
};
const S = 600; // px per metre in the synthetic camera
const T: [number, number] = [480, 420];

function world(rotY = 0, shift: V3 = [0, 0, 0]): V3[] {
  const c = Math.cos(rotY), s = Math.sin(rotY);
  return Array.from({ length: 33 }, (_, i) => {
    const p = WORLD_BASE[i] ?? [0, -0.25, 0];
    return [c * p[0] + s * p[2] + shift[0], p[1] + shift[1], -s * p[0] + c * p[2] + shift[2]] as V3;
  });
}
const image = (w: V3[]): Pt[] => w.map((p) => [S * p[0] + T[0], S * p[1] + T[1], 1] as Pt);

const mesh = buildMesh();
const proj = { sx: S, sy: S, tx: T[0], ty: T[1] };
const row = (r: number) => Array.from({ length: RING }, (_, c) => r * RING + c);

describe('projection', () => {
  it('recovers the synthetic camera from world and image landmarks', () => {
    const w = world();
    const p = fitProjection(image(w), w)!;
    expect(p.sx).toBeCloseTo(S, 3);
    expect(p.sy).toBeCloseTo(S, 3);
    expect(p.tx).toBeCloseTo(T[0], 2);
    expect(p.ty).toBeCloseTo(T[1], 2);
    expect(project(p, [0, 0, -0.1])[2]).toBeGreaterThan(0); // closer to the camera = nearer to the viewer
  });
});

describe('3D garment', () => {
  it('builds index buffers within range', () => {
    expect(mesh.index.length % 3).toBe(0);
    expect(Math.max(...mesh.index)).toBeLessThan(mesh.garmentCount);
    expect(Math.min(...mesh.armIndex)).toBeGreaterThanOrEqual(mesh.garmentCount);
    expect(Math.max(...mesh.armIndex)).toBe(mesh.params.length - 1);
  });

  it('wraps the torso: front nearer the viewer than back, hem below the hips, neck near the shoulders', () => {
    for (const cut of ['men', 'women'] as const) {
      const w = world();
      const t = targets(SPECS[cut], mesh, w, image(w))!;
      const scr = t.world.map((p) => project(proj, p));
      const mid = (ROWS / 2) | 0;
      const zs = row(mid).map((i) => scr[i][2]);
      const frontZ = Math.max(...zs), backZ = Math.min(...zs);
      expect(frontZ - backZ).toBeGreaterThan(40); // real depth, in px
      const hemY = Math.max(...row(ROWS - 1).map((i) => scr[i][1]));
      expect(hemY).toBeGreaterThan(T[1]); // hips are at y = T[1]
      const neckY = Math.min(...row(0).map((i) => scr[i][1]));
      expect(neckY).toBeLessThan(S * -0.5 + T[1]); // above the shoulder joints
      expect(t.world.every((p) => p.every(Number.isFinite))).toBe(true);
    }
  });

  it('turns with the body: the visible width shrinks when the person turns sideways', () => {
    const width = (rot: number) => {
      const w = world(rot);
      const t = targets(SPECS.men, mesh, w, image(w))!;
      const xs = row((ROWS / 3) | 0).map((i) => project(proj, t.world[i])[0]);
      return Math.max(...xs) - Math.min(...xs);
    };
    const front = width(0), turned = width((60 * Math.PI) / 180);
    expect(turned).toBeLessThan(front * 0.85);
    expect(turned).toBeGreaterThan(front * 0.4); // the depth of the torso keeps it from vanishing
  });

  it("cuts the women's top narrower at the waist than the men's T-shirt", () => {
    const waist = (cut: 'men' | 'women') => {
      const spec = SPECS[cut];
      const w = world();
      const t = targets(spec, mesh, w, image(w))!;
      const r = Math.round(((0.6 + 0.16) / (spec.hemV + 0.16)) * (ROWS - 1));
      const xs = row(r).map((i) => t.world[i][0]);
      return Math.max(...xs) - Math.min(...xs);
    };
    expect(waist('women')).toBeLessThan(waist('men') * 0.9);
  });

  it('points the sleeves down the upper arms', () => {
    const w = world();
    const t = targets(SPECS.men, mesh, w, image(w))!;
    const n = mesh.garmentCount - mesh.sleeveStart;
    const centre = (from: number, k: number) => {
      const pts = t.world.slice(from, from + k);
      return pts.reduce((m, p) => [m[0] + p[0] / k, m[1] + p[1] / k, m[2] + p[2] / k], [0, 0, 0]);
    };
    const ring = 12;
    const rootR = centre(mesh.sleeveStart, ring), endR = centre(mesh.sleeveStart + n / 2 - ring, ring);
    expect(endR[1]).toBeGreaterThan(rootR[1]); // downwards
    expect(endR[0]).toBeLessThan(rootR[0]); // outwards on the right-shoulder side (negative x)
  });

  it('hides the garment when the hips are not visible', () => {
    const w = world();
    const img = image(w);
    img[LM.lHip] = [img[LM.lHip][0], img[LM.lHip][1], 0.1];
    expect(targets(SPECS.men, mesh, w, img)).toBeNull();
  });
});

describe('3D cloth', () => {
  it('settles near the targets on a still body and stays finite', () => {
    const w = world();
    const t = targets(SPECS.men, mesh, w, image(w))!;
    const c = new Cloth(mesh);
    c.reset(t.world);
    let p = c.pos;
    for (let i = 0; i < 120; i++) p = c.step(SPECS.men, t, 1 / 30);
    const err = Math.max(...p.slice(0, mesh.torsoCount).map((q, i) => Math.hypot(q[0] - t.world[i][0], q[1] - t.world[i][1], q[2] - t.world[i][2])));
    expect(err).toBeLessThan(0.02); // metres
    expect(p.every((q) => q.every(Number.isFinite))).toBe(true);
  });

  it('makes the hem lag behind a sideways move, then catch up', () => {
    const w0 = world(), w1 = world(0, [0.08, 0, 0]);
    const t0 = targets(SPECS.men, mesh, w0, image(w0))!;
    const t1 = targets(SPECS.men, mesh, w1, image(w1))!;
    const c = new Cloth(mesh);
    c.reset(t0.world);
    const p = c.step(SPECS.men, t1, 1 / 30);
    const hem = (ROWS - 1) * RING + RING / 2; // front centre of the hem (ring starts at the back)
    expect(p[0][0]).toBeCloseTo(t1.world[0][0], 6); // the top follows exactly
    expect(p[hem][0]).toBeLessThan(t1.world[hem][0] - 0.01);
    let q = p;
    for (let i = 0; i < 90; i++) q = c.step(SPECS.men, t1, 1 / 30);
    expect(Math.abs(q[hem][0] - t1.world[hem][0])).toBeLessThan(0.01);
  });
});
