// Bundle/WASM size report for the B-5 evidence. Usage: node scripts/bundle-sizes.mjs [out.json]
// Reads dist/ (run `npm run build` first) and the installed packages; writes JSON.
import { readFileSync, readdirSync, statSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { brotliCompressSync, gzipSync } from 'node:zlib';

const sizes = (buf) => ({ raw: buf.length, gzip: gzipSync(buf, { level: 9 }).length, brotli: brotliCompressSync(buf).length });

const pkgFiles = {
  'cannon-es (dist/cannon-es.js, ESM, unminified)': 'node_modules/cannon-es/dist/cannon-es.js',
  '@dimforge/rapier3d-compat (dist/rapier.mjs, WASM inlined as base64)': 'node_modules/@dimforge/rapier3d-compat/dist/rapier.mjs',
  '@dimforge/rapier3d-compat (dist/rapier_wasm3d_bg.wasm, raw WASM shipped alongside)': 'node_modules/@dimforge/rapier3d-compat/dist/rapier_wasm3d_bg.wasm',
  '@dimforge/rapier3d-simd-compat (dist/rapier.mjs, WASM inlined as base64)': 'node_modules/@dimforge/rapier3d-simd-compat/dist/rapier.mjs',
  'three (build/three.module.js, for reference; rendering only)': 'node_modules/three/build/three.module.js',
};
const packages = {};
for (const [k, p] of Object.entries(pkgFiles)) {
  try {
    packages[k] = sizes(readFileSync(p));
  } catch (e) {
    packages[k] = { error: String(e) };
  }
}
for (const dir of ['node_modules/@dimforge/rapier3d-simd-compat/dist', 'node_modules/@dimforge/rapier3d-compat/dist']) {
  for (const f of readdirSync(dir)) if (f.endsWith('.wasm')) packages[`${dir}/${f}`] = sizes(readFileSync(join(dir, f)));
}
const chunks = {};
for (const f of readdirSync('dist/assets')) {
  const buf = readFileSync(join('dist/assets', f));
  chunks[f] = sizes(buf);
}
const out = {
  generatedBy: 'scripts/bundle-sizes.mjs',
  note: 'Vite production build chunks (minified). Engines are dynamically imported, so each engine is its own chunk. xpbd-*.js = custom solver; cannon-*.js = cannon-es; the two ~4.3-4.6 MB rapier-*.js chunks are the plain and SIMD Rapier packages (WASM inlined as base64); the small rapier-*.js is the adapter; index-*.js is the viewer incl. three.js.',
  packages,
  distChunks: chunks,
};
const target = process.argv[2] ?? 'bundle-sizes.json';
writeFileSync(target, JSON.stringify(out, null, 2) + '\n');
console.log(JSON.stringify(out, null, 2));
