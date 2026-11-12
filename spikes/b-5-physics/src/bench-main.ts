// Benchmark page entry: /bench.html?engine=xpbd&scene=cloth&size=M&seed=1
// Runs one scenario, measures memory, and exposes the result as window.__result for Playwright.
// No rendering during the timed run (physics cost only).

import { runScenario } from './runner';

declare global {
  interface Window {
    __result?: unknown;
    __error?: string;
    gc?: () => void;
  }
}

async function memorySnapshot(): Promise<Record<string, number | string | null>> {
  window.gc?.();
  const perf = performance as Performance & {
    memory?: { usedJSHeapSize: number };
    measureUserAgentSpecificMemory?: () => Promise<{ bytes: number }>;
  };
  let uasm: number | null = null;
  let uasmError: string | null = null;
  if (perf.measureUserAgentSpecificMemory && self.crossOriginIsolated) {
    try {
      const m = await Promise.race([
        perf.measureUserAgentSpecificMemory(),
        new Promise<never>((_, rej) => setTimeout(() => rej(new Error('timeout 15 s')), 15000)),
      ]);
      uasm = m.bytes;
    } catch (e) {
      uasmError = String(e);
    }
  } else uasmError = 'measureUserAgentSpecificMemory unavailable';
  return { usedJSHeapSize: perf.memory?.usedJSHeapSize ?? null, uaSpecificBytes: uasm, uaSpecificError: uasmError };
}

function gpuInfo(): Record<string, string | null> {
  const c = document.createElement('canvas');
  const gl = c.getContext('webgl2') as WebGL2RenderingContext | null;
  if (!gl) return { webgl2: 'unavailable', renderer: null, vendor: null };
  const ext = gl.getExtension('WEBGL_debug_renderer_info');
  return {
    webgl2: 'available',
    renderer: ext ? String(gl.getParameter(ext.UNMASKED_RENDERER_WEBGL)) : String(gl.getParameter(gl.RENDERER)),
    vendor: ext ? String(gl.getParameter(ext.UNMASKED_VENDOR_WEBGL)) : String(gl.getParameter(gl.VENDOR)),
  };
}

async function webgpuInfo(): Promise<Record<string, string | null>> {
  const nav = navigator as Navigator & { gpu?: { requestAdapter: () => Promise<{ info?: Record<string, string> } | null> } };
  if (!nav.gpu) return { webgpu: 'navigator.gpu unavailable' };
  try {
    const a = await nav.gpu.requestAdapter();
    if (!a) return { webgpu: 'no adapter' };
    const i = a.info ?? {};
    return { webgpu: 'adapter', vendor: i.vendor ?? null, architecture: i.architecture ?? null, description: i.description ?? null };
  } catch (e) {
    return { webgpu: `error ${String(e)}` };
  }
}

async function main(): Promise<void> {
  const q = new URLSearchParams(location.search);
  const engine = q.get('engine') ?? 'xpbd';
  const scene = q.get('scene') ?? 'cloth';
  const size = q.get('size') ?? 'M';
  const seed = Number(q.get('seed') ?? 1);
  const budgetMs = Number(q.get('budget') ?? 90000);
  const cfg: Record<string, number | string | boolean> = {};
  for (const [k, v] of q.entries()) {
    if (k.startsWith('cfg.')) cfg[k.slice(4)] = v === 'true' ? true : v === 'false' ? false : Number.isNaN(Number(v)) ? v : Number(v);
  }
  const env = {
    userAgent: navigator.userAgent,
    crossOriginIsolated: self.crossOriginIsolated,
    hardwareConcurrency: navigator.hardwareConcurrency,
    timerResolutionNote: self.crossOriginIsolated ? 'cross-origin isolated: ~5 us performance.now()' : 'not isolated: ~100 us',
    webgl: gpuInfo(),
    webgpu: await webgpuInfo(),
    physicsDevice: 'CPU (single thread, JS/WASM); no GPU used by any evaluated physics engine',
  };
  const memBefore = await memorySnapshot();
  let memAfter: Record<string, number | string | null> = {};
  const result = await runScenario({
    engine,
    scene,
    size,
    seed,
    cfg,
    budgetMs,
    beforeDispose: async () => {
      memAfter = await memorySnapshot();
    },
  });
  window.__result = { env, memory: { before: memBefore, after: memAfter }, ...result };
  document.body.textContent = `done ${engine} ${scene} ${size}`;
}

main().catch((e) => {
  window.__error = String(e?.stack ?? e);
  document.body.textContent = `error ${window.__error}`;
});
