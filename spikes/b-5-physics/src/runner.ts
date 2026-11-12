// Runs one engine on one scene through the scripted synthetic motion, timing step and read-back
// per frame and accumulating quality metrics outside the timed section.
// Works in the browser (benchmark page) and in Node (Vitest smoke tests).
// B-5 spike code: not production code.

import { createSim } from './engines/index';
import type { EngineConfig } from './engines/types';
import { MetricsAccumulator, type QualityMetrics, timingStats } from './metrics';
import { FPS, FRAMES, buildScene, poseAtFrame } from './scene';

export interface RunOptions {
  engine: string;
  scene: string;
  size: string;
  frames?: number;
  seed?: number;
  cfg?: EngineConfig;
  /** Frames excluded from timing statistics (JIT/WASM warm-up). */
  warmupFrames?: number;
  /** Abort when the total wall time of steps exceeds this (ms). */
  budgetMs?: number;
  now?: () => number;
  /** Optional hook called after every frame (viewer). */
  onFrame?: (f: number, x: Float32Array) => void;
  /** Awaited after the run while the simulation is still alive (memory snapshot). */
  beforeDispose?: () => Promise<void>;
}

export interface RunResult {
  engine: string;
  engineInfo: EngineConfig;
  scene: string;
  size: string;
  particles: number;
  constraints: number;
  frames: number;
  framesCompleted: number;
  aborted: string | null;
  initMs: number;
  timingMs: {
    total: ReturnType<typeof timingStats>;
    step: ReturnType<typeof timingStats>;
    read: ReturnType<typeof timingStats>;
  };
  quality: QualityMetrics;
  perFrameTotalMs: number[];
}

export async function runScenario(opts: RunOptions): Promise<RunResult> {
  const now = opts.now ?? (() => performance.now());
  const frames = opts.frames ?? FRAMES;
  const warm = opts.warmupFrames ?? 30;
  const budget = opts.budgetMs ?? 180_000;
  const scene = buildScene(opts.scene, opts.size);
  const dt = 1 / FPS;
  const sim = await createSim(opts.engine, opts.cfg ?? {});
  const t0 = now();
  await sim.init(scene, poseAtFrame(0, opts.seed), dt);
  const initMs = now() - t0;
  const metrics = new MetricsAccumulator(scene, dt);
  const x = new Float32Array(scene.n * 3);
  const step: number[] = [];
  const read: number[] = [];
  const total: number[] = [];
  let spent = 0;
  let aborted: string | null = null;
  let done = 0;
  for (let f = 1; f <= frames; f++) {
    const pose = poseAtFrame(f, opts.seed);
    const a = now();
    sim.step(pose);
    const b = now();
    sim.read(x);
    const c = now();
    spent += c - a;
    if (f > warm) {
      step.push(b - a);
      read.push(c - b);
      total.push(c - a);
    }
    metrics.add(f, x, pose, f === frames);
    opts.onFrame?.(f, x);
    done = f;
    if (spent > budget) {
      aborted = `time budget ${budget} ms exceeded at frame ${f}`;
      break;
    }
  }
  const info = sim.info();
  await opts.beforeDispose?.();
  sim.dispose();
  return {
    engine: opts.engine,
    engineInfo: info,
    scene: opts.scene,
    size: opts.size,
    particles: scene.n,
    constraints: scene.rest.length,
    frames,
    framesCompleted: done,
    aborted,
    initMs: Math.round(initMs * 100) / 100,
    timingMs: { total: timingStats(total), step: timingStats(step), read: timingStats(read) },
    quality: metrics.result(),
    perFrameTotalMs: total.map((v) => Math.round(v * 1000) / 1000),
  };
}
