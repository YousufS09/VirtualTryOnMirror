// Headless benchmark of every engine x scene x size in the installed Edge/Chrome.
// One fresh browser context (page) per run. Writes one JSON per run plus summary.json.
// Env: B5_OUT (output dir, required), B5_REPS (default 3), B5_ONLY (substring filter on "engine/scene/size").
// Timed runs must be taken under the repository .bench-lock (see spikes/README.md).

import { mkdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { expect, test } from '@playwright/test';

type Row = { engine: string; scene: string; size: string; reps: number };

const REPS = Number(process.env.B5_REPS ?? 3);
const OUT = process.env.B5_OUT ?? '';
const ONLY = process.env.B5_ONLY ?? '';
const BUDGET_MS = Number(process.env.B5_BUDGET_MS ?? 90000);
const BUDGET_NOTE = `runner aborts a run when the summed step+read time exceeds ${BUDGET_MS} ms; an aborted configuration is not repeated`;

function matrix(): Row[] {
  const rows: Row[] = [];
  const sizes: [string, string][] = [
    ['cloth', 'S'],
    ['cloth', 'M'],
    ['cloth', 'L'],
    ['chain', '40'],
    ['chain', '80'],
  ];
  for (const engine of ['xpbd', 'cannon', 'rapier-joints', 'rapier-soft'])
    for (const [scene, size] of sizes) rows.push({ engine, scene, size, reps: REPS });
  // plain (non-SIMD) Rapier WASM build for comparison on the mid sizes
  for (const engine of ['rapier-joints-nosimd', 'rapier-soft-nosimd'])
    for (const [scene, size] of [
      ['cloth', 'M'],
      ['chain', '80'],
    ])
      rows.push({ engine, scene, size, reps: REPS });
  return rows.filter((r) => !ONLY || `${r.engine}/${r.scene}/${r.size}`.includes(ONLY));
}

const median = (v: number[]) => {
  const s = v.filter(Number.isFinite).sort((a, b) => a - b);
  return s.length ? s[Math.floor((s.length - 1) / 2)] : NaN;
};

test('B-5 physics benchmark matrix', async ({ browser }) => {
  expect(OUT, 'set B5_OUT').not.toBe('');
  mkdirSync(join(OUT, 'runs'), { recursive: true });
  const summary: Record<string, unknown>[] = [];
  const started = new Date().toISOString();
  let env: unknown = null;
  for (const row of matrix()) {
    const reps: Record<string, any>[] = [];
    for (let k = 1; k <= row.reps; k++) {
      const ctx = await browser.newContext();
      const page = await ctx.newPage();
      const errors: string[] = [];
      page.on('pageerror', (e) => errors.push(String(e)));
      await page.goto(`/bench.html?engine=${row.engine}&scene=${row.scene}&size=${row.size}&seed=1&budget=${BUDGET_MS}`);
      await page.waitForFunction(() => (window as any).__result || (window as any).__error, null, { timeout: 25 * 60 * 1000, polling: 500 });
      const res = await page.evaluate(() => (window as any).__result ?? { error: (window as any).__error });
      await ctx.close();
      res.rep = k;
      res.pageErrors = errors;
      env ??= res.env;
      writeFileSync(join(OUT, 'runs', `${row.engine}_${row.scene}_${row.size}_r${k}.json`), JSON.stringify(res, null, 1) + '\n');
      reps.push(res);
      const t = res.timingMs?.total;
      console.log(
        `${row.engine} ${row.scene} ${row.size} rep ${k}: p50 ${t?.p50} p95 ${t?.p95} ms, frames ${res.framesCompleted}/${res.frames}` +
          `${res.aborted ? ' ABORTED' : ''}${res.error ? ` ERROR ${res.error}` : ''}`,
      );
      if (res.error || res.aborted) break; // do not repeat an aborted or failed configuration
    }
    const ok = reps.filter((r) => !r.error);
    const first = ok[0];
    summary.push({
      engine: row.engine,
      scene: row.scene,
      size: row.size,
      particles: first?.particles,
      constraints: first?.constraints,
      repsCompleted: ok.length,
      aborted: reps.map((r) => r.aborted).filter(Boolean),
      errors: reps.map((r) => r.error).filter(Boolean),
      engineInfo: first?.engineInfo,
      initMsMedian: median(ok.map((r) => r.initMs)),
      totalMs: {
        p50Median: median(ok.map((r) => r.timingMs.total.p50)),
        p95Median: median(ok.map((r) => r.timingMs.total.p95)),
        p95Max: Math.max(...ok.map((r) => r.timingMs.total.p95)),
        maxMax: Math.max(...ok.map((r) => r.timingMs.total.max)),
        perRep: ok.map((r) => ({ p50: r.timingMs.total.p50, p95: r.timingMs.total.p95, max: r.timingMs.total.max })),
      },
      stepMsP95Median: median(ok.map((r) => r.timingMs.step.p95)),
      readMsP95Median: median(ok.map((r) => r.timingMs.read.p95)),
      quality: first?.quality,
      qualityIdenticalAcrossReps: ok.every((r) => JSON.stringify(r.quality) === JSON.stringify(first?.quality)),
      memoryDeltaBytes: first
        ? {
            uaSpecific: ok.map((r) =>
              r.memory?.after?.uaSpecificBytes != null && r.memory?.before?.uaSpecificBytes != null
                ? r.memory.after.uaSpecificBytes - r.memory.before.uaSpecificBytes
                : null,
            ),
            jsHeap: ok.map((r) =>
              r.memory?.after?.usedJSHeapSize != null && r.memory?.before?.usedJSHeapSize != null
                ? r.memory.after.usedJSHeapSize - r.memory.before.usedJSHeapSize
                : null,
            ),
            uaSpecificError: first.memory?.after?.uaSpecificError ?? null,
          }
        : null,
    });
  }
  const out = {
    task: 'B-5 physics engine evaluation',
    started,
    finished: new Date().toISOString(),
    browser: { channel: process.env.B5_CHANNEL ?? 'msedge', version: browser.version(), headless: true },
    env,
    frames: 780,
    fps: 60,
    warmupFramesExcluded: 30,
    budgetNote: BUDGET_NOTE,
    timingDefinition: 'total = sim.step(pose) + sim.read(positions) per 1/60 s frame; physics only, no rendering; performance.now()',
    rows: summary,
  };
  writeFileSync(join(OUT, 'summary.json'), JSON.stringify(out, null, 1) + '\n');
});
