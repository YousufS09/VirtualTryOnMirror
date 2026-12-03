// Phase D silhouette fit: synthetic masks and a synthetic upright body (no camera, no person).
import { describe, expect, it } from 'vitest';
import { bodyFrom, FIT_MAX, FIT_MIN, FIT_V, maskRunWidth, measureFit, type Projection, type Pt, SilhouetteFit, type V3 } from '../src/garment';

const MW = 160;
const MH = 90;
const FW = 960;
const FH = 540;

function bandMask(widthPx: number, centreX = MW / 2): Uint8Array {
  const m = new Uint8Array(MW * MH);
  const x0 = Math.round(centreX - widthPx / 2);
  for (let y = 0; y < MH; y++) for (let x = x0; x < x0 + widthPx; x++) if (x >= 0 && x < MW) m[y * MW + x] = 255;
  return m;
}

// Upright synthetic body in MediaPipe world metres (y down, hips at 0) and a fixed projection.
const world: V3[] = Array.from({ length: 33 }, () => [0, 0, 0] as V3);
world[11] = [0.2, -0.5, 0];
world[12] = [-0.2, -0.5, 0];
world[23] = [0.12, 0, 0];
world[24] = [-0.12, 0, 0];
const proj: Projection = { sx: 400, sy: 400, tx: FW / 2, ty: 420 };
const img: Pt[] = world.map((w) => [proj.sx * w[0] + proj.tx, proj.sy * w[1] + proj.ty, 1] as Pt);
const body = bodyFrom(world, img)!;

describe('maskRunWidth', () => {
  it('measures a band around the centre', () => {
    expect(maskRunWidth(bandMask(20), MW, MH, 80, 45, 30)).toBe(20);
  });
  it('returns null when the centre is not on the person', () => {
    expect(maskRunWidth(new Uint8Array(MW * MH), MW, MH, 80, 45, 30)).toBeNull();
  });
  it('returns null when the run reaches the search limit (arm merged)', () => {
    expect(maskRunWidth(bandMask(80), MW, MH, 80, 45, 20)).toBeNull();
  });
});

describe('measureFit', () => {
  it('a wider silhouette gives a proportionally larger factor', () => {
    expect(body).not.toBeNull();
    const a = measureFit('men', body, proj, bandMask(24), MW, MH, FW, FH);
    const b = measureFit('men', body, proj, bandMask(29), MW, MH, FW, FH);
    let compared = 0;
    for (let i = 0; i < FIT_V.length; i++) {
      if (a[i] === null || b[i] === null) continue;
      if (a[i]! <= FIT_MIN || b[i]! >= FIT_MAX) continue; // clamped levels carry no ratio
      expect(b[i]! / a[i]!).toBeCloseTo(29 / 24, 1);
      compared++;
    }
    expect(compared).toBeGreaterThan(0);
  });
  it('a full-width mask (arms merged everywhere) gives no measurement', () => {
    const m = new Uint8Array(MW * MH).fill(255);
    expect(measureFit('men', body, proj, m, MW, MH, FW, FH).every((f) => f === null)).toBe(true);
  });
  it('factors are clamped', () => {
    const tiny = measureFit('women', body, proj, bandMask(2), MW, MH, FW, FH);
    for (const f of tiny) if (f !== null) expect(f).toBeGreaterThanOrEqual(FIT_MIN);
  });
});

describe('SilhouetteFit', () => {
  it('takes the first measurement, then smooths, and skips nulls', () => {
    const fit = new SilhouetteFit();
    fit.update([1.2, null, 1.0, 1.1]);
    expect(fit.factors).toEqual([1.2, 1, 1.0, 1.1]);
    fit.update([1.0, null, 1.0, 1.1]);
    expect(fit.factors[0]).toBeGreaterThan(1.0);
    expect(fit.factors[0]).toBeLessThan(1.2);
    expect(fit.factors[1]).toBe(1);
  });
  it('reset forgets the session', () => {
    const fit = new SilhouetteFit();
    fit.update([1.3, 1.3, 1.3, 1.3]);
    fit.reset();
    expect(fit.factors).toEqual([1, 1, 1, 1]);
    expect(fit.table().map(([v]) => v)).toEqual(FIT_V);
  });
});
