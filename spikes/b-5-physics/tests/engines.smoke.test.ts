// Smoke test of every engine adapter in Node (correctness only, no timing claims).
import { describe, expect, it } from 'vitest';
import { runScenario } from '../src/runner';

const ENGINES = ['xpbd', 'cannon', 'rapier-joints-nosimd', 'rapier-soft-nosimd'];

describe('engine adapters run the scripted motion (first 240 frames)', () => {
  for (const engine of ENGINES) {
    for (const [scene, size] of [
      ['chain', '40'],
      ['cloth', 'S'],
    ]) {
      it(`${engine} ${scene} ${size}`, async () => {
        const r = await runScenario({ engine, scene, size, frames: 240, warmupFrames: 0 });
        expect(r.framesCompleted).toBe(240);
        expect(r.quality.nanFrames).toBe(0);
        // report, do not judge, quality here: the browser benchmark is the evaluation
        console.log(
          `${engine} ${scene} ${size}: exploded=${r.quality.exploded} penMax=${r.quality.penetrationMm.max}mm stretchMax=${r.quality.stretchPct.max}% pinErr=${r.quality.pinErrorMm}mm`,
        );
      });
    }
  }
});
