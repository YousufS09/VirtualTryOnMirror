// Timing of the XPBD cloth step against the 8 ms per-frame budget for fitting + physics (overview § 4).
// Node/V8 on the dev laptop, CPU only; not a browser measurement.
import { expect, it } from 'vitest';
import { buildMesh, Cloth, LM, SPECS, targets, type Pt, type V3 } from '../src/garment';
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
// Shared CI runners give unreliable timings; the budget check runs on the dev laptop only.
const onCi = Boolean((globalThis as { process?: { env: Record<string, string | undefined> } }).process?.env.CI);
it.skipIf(onCi)('cloth step p95 stays under the 8 ms budget', () => {
  const w0 = world(), w1 = world(0.3, [0.05, 0, 0]);
  const t0 = targets(SPECS.men, mesh, w0, image(w0))!;
  const t1 = targets(SPECS.men, mesh, w1, image(w1))!;
  const c = new Cloth(mesh);
  c.reset(t0.world);
  for (let i = 0; i < 60; i++) c.step(SPECS.men, i % 20 < 10 ? t0 : t1, 1 / 30); // warm-up
  const ts: number[] = [];
  for (let i = 0; i < 600; i++) {
    const a = performance.now();
    c.step(SPECS.men, i % 20 < 10 ? t0 : t1, 1 / 30);
    ts.push(performance.now() - a);
  }
  ts.sort((x, y) => x - y);
  const p50 = ts[300], p95 = ts[570];
  console.log(`cloth step ms p50 ${p50.toFixed(2)} p95 ${p95.toFixed(2)} n 600`);
  expect(p95).toBeLessThan(8);
});
