// Screenshots of the synthetic scenes (no people's data) at chosen frames of the scripted motion.
// Env: B5_OUT (output dir, required). Not a timed run.

import { mkdirSync } from 'node:fs';
import { join } from 'node:path';
import { expect, test } from '@playwright/test';

const OUT = process.env.B5_OUT ?? '';
const SHOTS: [string, string, string, number, string][] = [];
for (const engine of ['xpbd', 'cannon', 'rapier-joints', 'rapier-soft']) {
  SHOTS.push([engine, 'cloth', 'M', 175, 'settled']);
  SHOTS.push([engine, 'cloth', 'M', 441, 'mid-fast-turn']);
  SHOTS.push([engine, 'chain', '80', 175, 'settled']);
  SHOTS.push([engine, 'chain', '80', 441, 'mid-fast-turn']);
}

test('B-5 synthetic scene screenshots', async ({ browser }) => {
  expect(OUT, 'set B5_OUT').not.toBe('');
  mkdirSync(OUT, { recursive: true });
  for (const [engine, scene, size, frame, label] of SHOTS) {
    const ctx = await browser.newContext({ viewport: { width: 960, height: 760 } });
    const page = await ctx.newPage();
    await page.goto(`/index.html?engine=${engine}&scene=${scene}&size=${size}&frame=${frame}`);
    await page.waitForFunction(() => (window as any).__shotReady || (window as any).__viewerError, null, { timeout: 10 * 60 * 1000 });
    const err = await page.evaluate(() => (window as any).__viewerError);
    expect(err, `${engine} ${scene}`).toBeFalsy();
    const gl = await page.evaluate(() => (window as any).__webgl);
    console.log(`${engine} ${scene} ${size} frame ${frame}: WebGL ${gl}`);
    await page.screenshot({ path: join(OUT, `${engine}_${scene}${size}_f${frame}_${label}.png`) });
    await ctx.close();
  }
});
