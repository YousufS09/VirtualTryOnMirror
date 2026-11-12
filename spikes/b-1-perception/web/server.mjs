// B-1 spike: minimal static server, bound to 127.0.0.1 only. Self-hosts the tasks-vision bundle,
// WASM and model files (no CDN, SEC-11). Sends COOP/COEP so the page is cross-origin isolated.
// The server never receives frames or landmarks; it only serves files.
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const ROUTES = [
  ['/vendor/', path.join(here, 'node_modules', '@mediapipe', 'tasks-vision')],
  ['/models/', path.resolve(here, '..', 'models')],
  ['/fixtures/', path.resolve(here, '..', 'fixtures')],
  ['/', path.join(here, 'public')],
];
const TYPES = {
  '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.wasm': 'application/wasm',
  '.task': 'application/octet-stream', '.tflite': 'application/octet-stream', '.jpg': 'image/jpeg', '.json': 'application/json',
};

export function startServer(port = 0) {
  const server = http.createServer((req, res) => {
    const url = new URL(req.url, 'http://127.0.0.1');
    let file = null;
    for (const [prefix, root] of ROUTES) {
      if (url.pathname.startsWith(prefix)) {
        const rel = decodeURIComponent(url.pathname.slice(prefix.length)) || 'index.html';
        const p = path.resolve(root, rel);
        if (p.startsWith(root) && fs.existsSync(p) && fs.statSync(p).isFile()) file = p;
        break;
      }
    }
    if (!file) { res.writeHead(404); res.end(); return; }
    res.writeHead(200, {
      'Content-Type': TYPES[path.extname(file)] || 'application/octet-stream',
      'Cross-Origin-Opener-Policy': 'same-origin',
      'Cross-Origin-Embedder-Policy': 'require-corp',
      'Cache-Control': 'no-store',
    });
    fs.createReadStream(file).pipe(res);
  });
  return new Promise((resolve) => server.listen(port, '127.0.0.1', () => resolve(server)));
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const s = await startServer(Number(process.env.PORT || 8765));
  console.log(`serving on http://127.0.0.1:${s.address().port}/`);
}
