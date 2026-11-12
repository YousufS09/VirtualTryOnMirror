// B-5 finding check: XPBD cloth keeps moving ~0.8 mm/frame in the rest windows with damping 1/s.
// If that is slow, undamped swing (not solver buzz), more velocity damping must reduce it.
import { describe, expect, it } from 'vitest';
import { runScenario } from '../src/runner';

describe('XPBD cloth rest motion vs damping', () => {
  it('cloth M: damping 4/s reduces rest jitter relative to 1/s', async () => {
    const base = await runScenario({ engine: 'xpbd', scene: 'cloth', size: 'M', cfg: { damping: 1 }, warmupFrames: 0 });
    const damped = await runScenario({ engine: 'xpbd', scene: 'cloth', size: 'M', cfg: { damping: 4 }, warmupFrames: 0 });
    const b = base.quality;
    const d = damped.quality;
    console.log(
      `damping 1/s: rest ${b.jitter.restRmsMmPerFrame} final ${b.jitter.finalRestRmsMmPerFrame} noisyRatio ${b.jitter.noisyRatio} meanStretch ${b.stretchPct.meanEdgeMeanOverFrames}% pen ${b.penetrationMm.max} | ` +
        `damping 4/s: rest ${d.jitter.restRmsMmPerFrame} final ${d.jitter.finalRestRmsMmPerFrame} noisyRatio ${d.jitter.noisyRatio} meanStretch ${d.stretchPct.meanEdgeMeanOverFrames}% pen ${d.penetrationMm.max}`,
    );
    expect(d.exploded).toBe(false);
    expect(d.jitter.restRmsMmPerFrame).toBeLessThan(b.jitter.restRmsMmPerFrame);
  });
});
