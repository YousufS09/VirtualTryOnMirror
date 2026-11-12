// B-1 spike: browser-path benchmark runner. Launches the INSTALLED Edge/Chrome via playwright-core
// (no browser download), runs each config in a fresh page, samples browser CPU/RAM and GPU, records
// every non-loopback request made by the page or its workers, and writes ONE aggregate JSON per config
// to evidence/2026-11-09-b1-perception/. No traces, screenshots or video are ever taken.
//
// Usage (from spikes/b-1-perception/web):
//   node run-bench.mjs --label web-fixture --source fixture --duration 30 --configs "CPU:full,GPU:full,CPU:full+hands+seg,GPU:full+hands+seg"
//   node run-bench.mjs --label web-live --source live --duration 60 --configs "GPU:full+hands+seg"
// Options: --channel msedge|chrome  --fixture <file>  --high-perf-gpu  --no-lock (correctness only, fixture only)
import { chromium } from 'playwright-core';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { startServer } from './server.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(here, '..', '..', '..');
const EVIDENCE = path.join(REPO, 'evidence', '2026-11-09-b1-perception');
const LOCK = path.join(REPO, '.bench-lock');

const argv = process.argv.slice(2);
const opt = (k, d) => { const i = argv.indexOf(`--${k}`); return i >= 0 ? argv[i + 1] : d; };
const flag = (k) => argv.includes(`--${k}`);
const A = {
  label: opt('label'), source: opt('source', 'fixture'), duration: Number(opt('duration', 30)), channel: opt('channel', 'msedge'),
  configs: opt('configs', 'CPU:full').split(','), fixture: opt('fixture', 'nasa_meir_full_length.jpg'), warmup: Number(opt('warmup', 30)),
  highPerfGpu: flag('high-perf-gpu'), noLock: flag('no-lock'), still: Number(opt('still', 20)),
};
if (!A.label) throw new Error('--label required');
if (A.source === 'live' && A.noLock) throw new Error('camera runs must hold the bench lock');

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
// Quiet-machine gate (coordinator rule 2026-11-09): sample whole-machine CPU for 10 s; if above 30 %,
// wait 30 s and retry, up to 15 min; the result is recorded in the evidence either way.
function cpuTotals() { return os.cpus().reduce((a, c) => { const t = c.times; a.idle += t.idle; a.all += t.user + t.nice + t.sys + t.idle + t.irq; return a; }, { idle: 0, all: 0 }); }
async function sysCpuPct(ms) { const a = cpuTotals(); await sleep(ms); const b = cpuTotals(); return 100 * (1 - (b.idle - a.idle) / Math.max(b.all - a.all, 1)); }
async function quietGate() {
  const tries = []; const t0 = performance.now(); let met = false;
  for (;;) {
    const p = Math.round(await sysCpuPct(10000) * 10) / 10; tries.push(p);
    if (p <= 30) { met = true; break; }
    if (performance.now() - t0 > Number(process.env.B1_QUIET_MAX_WAIT_S || 0) * 1000) break; // 0 = sample once, record, flag (coordinator 2026-11-12)
    console.log(`[quiet-gate] baseline ${p} % > 30 %, retrying in 30 s`); await sleep(30000);
  }
  if (!met) console.log('[quiet-gate] NOT MET; run proceeds and is flagged');
  return { rule: 'system CPU sampled 10 s before the run must be <= 30 %', baselineSystemCpuPct: tries[tries.length - 1], attempts: tries.length, attemptBaselines: tries.slice(0, 16), met,
    note: "sampled with this spike's browser open and idle; the human's own Edge/Chrome (normal profiles) may be open and are included" };
}
async function takeLock() {
  if (process.env.B1_LOCK_HELD === '1') {
    if (!fs.existsSync(LOCK)) throw new Error('B1_LOCK_HELD=1 but .bench-lock does not exist');
    return 'held-by-batch: ' + fs.readFileSync(path.join(LOCK, 'owner'), 'utf8').trim();
  }
  for (;;) {
    try { fs.mkdirSync(LOCK); break; } catch { console.log('[lock] waiting ...'); await sleep(15000); }
  }
  const at = new Date().toISOString();
  lockHeld = true;
  fs.writeFileSync(path.join(LOCK, 'owner'), `B-1 ${at}\n`);
  return at;
}
let lockHeld = false;
function releaseLock() { if (lockHeld) { lockHeld = false; fs.rmSync(LOCK, { recursive: true, force: true }); } }

function browserProcs(profileDir) {
  // Sum CPU time and working set of every browser process started with this profile dir.
  const ps = `Get-CimInstance Win32_Process -Filter "Name='msedge.exe' or Name='chrome.exe'" | Where-Object { $_.CommandLine -like '*${profileDir.replace(/'/g, "''")}*' } | ForEach-Object { $t = if ($_.CommandLine -match '--type=([a-z-]+)') { $matches[1] } else { 'browser' }; [pscustomobject]@{ type=$t; cpu100ns=([int64]$_.KernelModeTime + [int64]$_.UserModeTime); ws=[int64]$_.WorkingSetSize; priv=[int64]$_.PrivatePageCount } } | ConvertTo-Json -Compress`;
  const out = execFileSync('powershell', ['-NoProfile', '-Command', ps], { encoding: 'utf8' }).trim();
  const rows = out ? [].concat(JSON.parse(out)) : [];
  const byType = {};
  for (const r of rows) { const b = (byType[r.type] ||= { n: 0, cpuS: 0, wsMB: 0 }); b.n++; b.cpuS += r.cpu100ns / 1e7; b.wsMB += r.ws / 2 ** 20; }
  return { t: performance.now(), cpuS: rows.reduce((a, r) => a + r.cpu100ns / 1e7, 0), wsMB: rows.reduce((a, r) => a + r.ws / 2 ** 20, 0), privMB: rows.reduce((a, r) => a + r.priv / 2 ** 20, 0), byType, procs: rows.length };
}
function gpuSample() {
  try {
    const o = execFileSync('nvidia-smi', ['--query-gpu=utilization.gpu,memory.used', '--format=csv,noheader,nounits'], { encoding: 'utf8' }).trim().split(',').map(Number);
    return { util: o[0], memMB: o[1] };
  } catch { return null; }
}

const FORBIDDEN = new Set(['landmarks', 'landmarks2d', 'landmarks3d', 'pose2d', 'pose3d', 'mask', 'frame', 'frames', 'series', 'image', 'keypoints', 'pts']);
function assertAggregate(o, p = '$') {
  if (Array.isArray(o)) { if (o.length > 400 || (o.length > 16 && o.every((x) => typeof x === 'number'))) throw new Error(`series at ${p}`); o.forEach((v, i) => assertAggregate(v, `${p}[${i}]`)); }
  else if (o && typeof o === 'object') for (const [k, v] of Object.entries(o)) { if (FORBIDDEN.has(k.toLowerCase())) throw new Error(`forbidden key ${k} at ${p}`); assertAggregate(v, `${p}.${k}`); }
}

async function main() {
  const lockAt = A.noLock ? null : await takeLock();
  const server = await startServer(0);
  const origin = `http://127.0.0.1:${server.address().port}`;
  const profileDir = fs.mkdtempSync(path.join(os.tmpdir(), 'b1-browser-'));
  // Throttling off: an unattended window can be covered by other windows, and Chromium then throttles
  // rAF/timers (Windows native occlusion), which falsified the render-rate proxy in a first run.
  const args = ['--use-fake-ui-for-media-stream', '--no-first-run', '--no-default-browser-check',
    '--disable-backgrounding-occluded-windows', '--disable-renderer-backgrounding', '--disable-background-timer-throttling',
    '--disable-features=CalculateNativeWinOcclusion'];
  if (A.highPerfGpu) args.push('--force_high_performance_gpu');
  const ctx = await chromium.launchPersistentContext(profileDir, { channel: A.channel, headless: false, args, viewport: { width: 700, height: 460 } });
  const net = { observed: [], localRequests: 0, localWorkerRequests: 0 };
  // Live runs: outbound (non-loopback) requests from the page/workers are ABORTED and only recorded.
  await ctx.route((url) => !url.hostname.startsWith('127.0.0.1'), async (route) => {
    const r = route.request();
    net.observed.push({ url: r.url().split('?')[0], method: r.method(), resourceType: r.resourceType(), origin: (() => { try { return r.frame() ? 'page' : 'worker'; } catch { return 'worker'; } })(),postBytes: r.postDataBuffer()?.length ?? 0, action: A.source === 'live' ? 'aborted' : 'allowed', atSeconds: Math.round((performance.now() - T0) / 100) / 10 });
    if (A.source === 'live') await route.abort(); else await route.continue();
  });
  ctx.on('request', (r) => { if (r.url().startsWith(origin)) { net.localRequests++; if (r.url().includes('/models/') || r.url().includes('/vendor/wasm/')) net.localWorkerRequests++; } });
  const T0 = performance.now();
  if (A.source === 'live') await ctx.grantPermissions(['camera'], { origin });
  const browserVersion = ctx.browser()?.version() ?? null;
  let exitCode = 0;
  try {
    for (const c of A.configs) {
      const [delegate, spec] = c.split(':');
      const parts = spec.split('+');
      const cfg = { delegate, pose: parts[0], hands: parts.includes('hands'), seg: parts.includes('seg') ? 'selfie_segmenter' : null };
      const qs = new URLSearchParams({ source: A.source, delegate, pose: cfg.pose, hands: cfg.hands ? '1' : '0', duration: String(A.duration), warmup: String(A.warmup), fixture: A.fixture, still: String(A.still) });
      if (cfg.seg) qs.set('seg', cfg.seg);
      const page = ctx.pages()[0] || await ctx.newPage();
      const consoleErrors = [];
      page.on('pageerror', (e) => consoleErrors.push(String(e).slice(0, 300)));
      if (A.source === 'live') {
        console.log('='.repeat(72));
        console.log(`ATTENDED RUN (${c}): one person, whole body in view. First ${A.still} s STAND STILL,`);
        console.log(`then move naturally until ${A.duration} s. Nothing is recorded; only aggregate numbers are saved.`);
        console.log('='.repeat(72));
      }
      const gate = A.noLock ? null : await quietGate();
      await page.goto(`${origin}/index.html?${qs}`);
      // wait for the timed phase
      let st;
      for (;;) { st = await page.evaluate(() => window.__b1.state); if (st !== 'starting') break; await sleep(100); }
      const before = st === 'running' ? browserProcs(profileDir) : null;
      const gpu = [];
      let maxWs = 0;
      while (st === 'running') {
        const g = gpuSample(); if (g) gpu.push(g);
        await sleep(2000);
        st = await page.evaluate(() => window.__b1.state);
        if (st === 'running') maxWs = Math.max(maxWs, browserProcs(profileDir).wsMB);
      }
      const after = browserProcs(profileDir);
      const res = await page.evaluate(() => window.__b1);
      const wall = before ? (after.t - before.t) / 1000 : null;
      const cores = os.cpus().length;
      const out = {
        task: 'B-1', path: 'browser', label: `${A.label}-${c.replace(/[:+]/g, '_')}`, startedAt: new Date().toISOString(),
        status: res.state === 'done' ? 'OK' : 'FAILED', error: res.error, consoleErrors,
        config: { ...A, configs: undefined, config: c, ...cfg },
        environment: { machine: 'Dev laptop (PoC machine): Ryzen 5 5600H 6C/12T, 8 GB RAM, RTX 3050 Laptop 4 GB', os: `${os.type()} ${os.release()}`, node: process.version,
          browser: `${A.channel} ${browserVersion}`, tasksVision: JSON.parse(fs.readFileSync(path.join(here, 'node_modules/@mediapipe/tasks-vision/package.json'), 'utf8')).version,
          playwrightCore: JSON.parse(fs.readFileSync(path.join(here, 'node_modules/playwright-core/package.json'), 'utf8')).version, logicalCores: cores, browserArgs: args },
        underBenchLock: !A.noLock, benchLockAcquiredAt: lockAt, quietGate: gate,
        worker: res.worker, camera: res.camera,
        gpuUsed: delegate === 'GPU' ? `delegate GPU on WebGL renderer: ${res.worker?.gl?.renderer}` : false,
        gpuSamples: gpu.length ? { n: gpu.length, utilPctMean: Math.round(gpu.reduce((a, g) => a + g.util, 0) / gpu.length), utilPctMax: Math.max(...gpu.map((g) => g.util)), memUsedMBMax: Math.max(...gpu.map((g) => g.memMB)), note: 'nvidia-smi whole-GPU (RTX 3050); includes other processes' } : null,
        resources: before ? { wallSeconds: Math.round(wall * 10) / 10, browserCpuPctOfOneCore: Math.round(100 * (after.cpuS - before.cpuS) / wall * 10) / 10, browserCpuPctOfMachine: Math.round(100 * (after.cpuS - before.cpuS) / wall / cores * 10) / 10,
          browserWorkingSetMBEnd: Math.round(after.wsMB), browserWorkingSetMBMaxSampled: Math.round(Math.max(maxWs, after.wsMB)), browserPrivateMBEnd: Math.round(after.privMB), processes: after.procs,
          byProcessTypeEnd: Object.fromEntries(Object.entries(after.byType).map(([k, v]) => [k, { n: v.n, wsMB: Math.round(v.wsMB), cpuSDuringRun: before.byType[k] ? Math.round((v.cpuS - before.byType[k].cpuS) * 10) / 10 : null }])),
          note: 'all browser processes of this profile (browser, GPU, renderer incl. worker, utility); sampled via Win32_Process' } : null,
        framesProcessed: res.framesProcessed, wallSecondsPage: res.wallSeconds, throughputFps: res.throughputFps, sustainableRateFromP50Hz: res.sustainableRateFromP50Hz,
        latencyMs: res.latencyMs, mainThreadRaf: res.mainThreadRaf, pageVisibility: { atStart: res.visibleAtStart, changes: res.visibilityChanges }, quality: res.quality, stillPhaseFrames: res.stillPhaseFrames,
      };
      assertAggregate(out);
      fs.mkdirSync(EVIDENCE, { recursive: true });
      const f = path.join(EVIDENCE, `${out.label}.json`);
      fs.writeFileSync(f, JSON.stringify(out, null, 2) + '\n');
      const L = res.latencyMs?.total || {};
      console.log(`[${out.status}] ${c} gpu=${!!out.gpuUsed} p50=${L.p50} p95=${L.p95} fps=${res.throughputFps} raf=${res.mainThreadRaf?.fps} -> ${f}${res.error ? ' ERROR ' + res.error : ''}`);
      if (out.status !== 'OK') exitCode = 3;
      await sleep(3000); // let any close-time flush happen while we observe
    }
    // keep the context alive long enough to see the 60 s metrics flush interval at least once
    const alive = (performance.now() - T0) / 1000;
    if (alive < 70) await sleep((70 - alive) * 1000);
  } finally {
    await ctx.close();
    server.close();
    releaseLock();
    fs.rmSync(profileDir, { recursive: true, force: true });
  }
  const netOut = { task: 'B-1', path: 'browser', label: `${A.label}-network`, source: A.source, channel: `${A.channel} ${browserVersion}`, sessionSeconds: Math.round((performance.now() - T0) / 1000),
    method: 'playwright context.route on every non-127.0.0.1 URL (page and dedicated workers); browser-internal traffic (Edge/Chrome services) is not attributed here',
    localRequests: net.localRequests, localModelAndWasmRequests: net.localWorkerRequests, attributionNote: 'model and WASM files are fetched only by the worker; seeing them here shows worker requests pass through the same interception',
    nonLoopbackRequests: net.observed };
  assertAggregate(netOut);
  fs.writeFileSync(path.join(EVIDENCE, `${netOut.label}.json`), JSON.stringify(netOut, null, 2) + '\n');
  console.log(`[network] ${net.observed.length} non-loopback request(s) from page/workers; local=${net.localRequests} (worker=${net.localWorkerRequests})`);
  process.exit(exitCode);
}
main().catch((e) => { console.error(e); try { releaseLock(); } catch {} process.exit(2); });
