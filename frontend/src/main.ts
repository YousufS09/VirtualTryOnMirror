// Mirror view: video backdrop (2D canvas) and a 3D garment (Three.js) projected onto it. Depth-only arm
// proxies hide the garment wherever an arm is in front of it, so the live video shows through. Frames
// arrive already mirrored from the local mirror service; nothing is stored (ADR-0008).

import * as THREE from 'three';
import { PoseFilter, WorldFilter } from './filter';
import { bodyFrom, buildMesh, Cloth, type Cut, fitProjection, measureFit, project, SilhouetteFit, SPECS, targets, type V3 } from './garment';
import { createGarmentMaterial, FABRICS, type Fabric, fabricTexture, MASK_H, MASK_W, meanLuminance, photoTexture } from './material';
import { parseFrame } from './protocol';
import { JewelleryState } from './jewellery';
import { type JewelleryChoice, JewelleryView, type Metal } from './jewelleryView';
import { MirrorSession, type SocketLike } from './session';

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const videoCv = $<HTMLCanvasElement>('video');
const garmentCv = $<HTMLCanvasElement>('garment');
const hint = $<HTMLDivElement>('hint');
const status = $<HTMLDivElement>('status');
const videoCtx = videoCv.getContext('2d', { willReadFrequently: false })!;

// Small video copy for the lighting reference.
const smallCv = document.createElement('canvas');
smallCv.width = 96;
smallCv.height = 54;
const smallCtx = smallCv.getContext('2d', { willReadFrequently: true })!;

let cut: Cut = 'men';
let fabricIdx: Record<Cut, number> = { men: 0, women: 0 };
let photo: { name: string; tex: THREE.Texture } | null = null;

// --- Three.js garment layer -------------------------------------------------------------------
const renderer = new THREE.WebGLRenderer({ canvas: garmentCv, alpha: true, antialias: true, premultipliedAlpha: false });
renderer.setPixelRatio(1);
renderer.setClearColor(0x000000, 0);
const scene = new THREE.Scene();
const camera = new THREE.OrthographicCamera(0, 960, 0, 540, -5000, 5000); // image pixels, y down, z to the viewer
const mesh = buildMesh();
const positions = new Float32Array(mesh.params.length * 3);
const gUv = new Float32Array(mesh.uv.flat());
const gEdge = new Float32Array(mesh.edge);
const geo = new THREE.BufferGeometry();
geo.setAttribute('position', new THREE.BufferAttribute(positions, 3));
geo.setAttribute('gUv', new THREE.BufferAttribute(gUv, 2));
geo.setAttribute('gEdge', new THREE.BufferAttribute(gEdge, 1));
geo.setIndex([...mesh.index, ...mesh.armIndex]);
geo.addGroup(0, mesh.index.length, 0); // garment
geo.addGroup(mesh.index.length, mesh.armIndex.length, 1); // arm proxies: depth only, drawn first (opaque)
const gm = createGarmentMaterial(videoCv);
const depthOnly = new THREE.MeshBasicMaterial({ colorWrite: false, side: THREE.DoubleSide });
const garment = new THREE.Mesh(geo, [gm.material, depthOnly]);
garment.frustumCulled = false;
scene.add(garment);
renderer.compile(scene, camera); // compile the shader now: surfaces errors at load and avoids a first-frame stall
garment.visible = false;

const fabricCache = new Map<Fabric, THREE.Texture>();
const filter = new PoseFilter();
const silFit = new SilhouetteFit(); // session-only body-width fit (Phase D)
const jewelView = new JewelleryView(renderer, scene); // Phase D jewellery (drawn after the garment)
const jewelState = new JewelleryState(); // session-only chain state
const jewelChoice: JewelleryChoice = { necklace: false, earrings: false, bracelet: false };
let metal: Metal = 'gold';
const worldFilter = new WorldFilter();
let cloth = new Cloth(mesh);

function setSize(w: number, h: number): void {
  if (videoCv.width === w && videoCv.height === h) return;
  videoCv.width = w;
  videoCv.height = h;
  renderer.setSize(w, h, false);
  gm.setSize(w, h);
  camera.right = w;
  camera.bottom = h;
  camera.updateProjectionMatrix();
  $<HTMLDivElement>('stage').style.aspectRatio = `${w} / ${h}`;
}

function applyFabric(): void {
  if (photo && fabricIdx[cut] === -1) {
    gm.setPattern(photo.tex, [1, 1], [-0.5, 0]); // front panel (u 0.5..1.5) shows the whole photo
    return;
  }
  const f = FABRICS[cut][fabricIdx[cut]];
  if (!fabricCache.has(f)) fabricCache.set(f, fabricTexture(f));
  gm.setPattern(fabricCache.get(f)!, f.uvScale);
}

function swatchButton(label: string, background: string, pressed: boolean, onclick: () => void): HTMLButtonElement {
  const b = document.createElement('button');
  b.className = 'swatch';
  b.title = label;
  b.style.background = background;
  b.setAttribute('aria-label', label);
  b.setAttribute('aria-pressed', String(pressed));
  b.onclick = onclick;
  return b;
}

function renderUi(): void {
  $<HTMLButtonElement>('cut-men').setAttribute('aria-pressed', String(cut === 'men'));
  $<HTMLButtonElement>('cut-women').setAttribute('aria-pressed', String(cut === 'women'));
  const pick = (i: number) => () => {
    fabricIdx = { ...fabricIdx, [cut]: i };
    applyFabric();
    renderUi();
  };
  const buttons = FABRICS[cut].map((f, i) => swatchButton(f.name, f.swatch, i === fabricIdx[cut], pick(i)));
  if (photo) buttons.push(swatchButton(photo.name, '#888 center/cover', fabricIdx[cut] === -1, pick(-1)));
  $<HTMLSpanElement>('swatches').replaceChildren(...buttons);
}

function setCut(c: Cut): void {
  cut = c;
  cloth = new Cloth(mesh);
  silFit.reset();
  applyFabric();
  renderUi();
}
$<HTMLButtonElement>('cut-men').onclick = () => setCut('men');
$<HTMLButtonElement>('cut-women').onclick = () => setCut('women');
$<HTMLInputElement>('photo').onchange = async (e) => {
  const file = (e.target as HTMLInputElement).files?.[0];
  if (!file) return;
  photo?.tex.dispose();
  photo = { name: `Product photo: ${file.name}`, tex: await photoTexture(file) };
  fabricIdx = { ...fabricIdx, [cut]: -1 };
  applyFabric();
  renderUi();
};
setCut('men');

// --- Frame handling ---------------------------------------------------------------------------
let lastT = 0;
let fps = 0;
let busy = false;
let meanLum = 0.5;

async function onFrame(buf: ArrayBuffer): Promise<void> {
  if (busy || session.phase !== 'active') return; // newest frame wins; frames after the session ends are dropped
  busy = true;
  try {
    const { header, jpeg, mask } = parseFrame(buf);
    const bmp = await createImageBitmap(new Blob([jpeg as BlobPart], { type: 'image/jpeg' }));
    setSize(header.w, header.h);
    videoCtx.drawImage(bmp, 0, 0);
    gm.videoTex.needsUpdate = true;

    const tSec = header.t / 1000;
    const dt = lastT ? tSec - lastT : 1 / 30;
    if (lastT && dt > 0) fps = fps * 0.9 + (1 / dt) * 0.1;
    lastT = tSec;

    const spec = SPECS[cut];
    const lm = header.pose ? filter.apply(header.pose, header.w, header.h, tSec) : null;
    const wl = header.world ? worldFilter.apply(header.world, tSec) : null;
    const proj = lm && wl ? fitProjection(lm, wl) : null;
    // Phase D: fit garment width to the person's silhouette (mask), then build the 3D targets.
    const maskOk = header.mh > 0 && mask.length === header.mw * header.mh;
    const body0 = lm && wl && proj ? bodyFrom(wl, lm) : null;
    if (body0 && proj && maskOk) silFit.update(measureFit(cut, body0, proj, mask, header.mw, header.mh, header.w, header.h));
    const pose3 = lm && wl && proj ? targets(spec, mesh, wl, lm, silFit.table()) : null;
    const hasMask = header.mh > 0 && mask.length === header.mw * header.mh;
    if (!lm || !wl || !proj || !pose3 || !hasMask) {
      filter.reset();
      worldFilter.reset();
      garment.visible = false;
      jewelView.hide();
      hint.textContent = header.pose ? 'Step back so your shoulders and hips are in view' : 'Step in front of the mirror';
    } else {
      hint.textContent = '';
      promptPanel.hidden = true; // a person is back in view
      const pts = cloth.step(spec, pose3, dt);
      const screen: V3[] = pts.map((p) => project(proj, p));
      screen.forEach((p, i) => positions.set(p, i * 3));
      geo.attributes.position.needsUpdate = true;
      geo.computeVertexNormals();
      garment.visible = true;
      jewelView.update(jewelChoice, jewelState, spec, pose3.body, wl, lm, proj, dt);

      if (header.mw === MASK_W && header.mh === MASK_H) {
        gm.maskData.set(mask);
        gm.maskTex.needsUpdate = true;
      }
      // Lighting reference: mean brightness of the person's own top under the torso (smoothed).
      smallCtx.drawImage(bmp, 0, 0, smallCv.width, smallCv.height);
      const front = screen.slice(0, mesh.torsoCount).filter((_, i) => Math.sin(mesh.params[i][0]) > 0.3);
      const m = meanLuminance(smallCtx, header.w / smallCv.width, front.map((p) => [p[0], p[1]]));
      meanLum = meanLum * 0.85 + m * 0.15;
      gm.setMeanLum(meanLum);
    }
    bmp.close();
    renderer.render(scene, camera);
    status.textContent = `${fps.toFixed(0)} fps · perception ${header.ms.toFixed(0)} ms · Nothing is recorded; frames are discarded immediately.`;
  } finally {
    busy = false;
  }
}

// Session token (ADR-0012): read from the URL fragment, which browsers never send to the server,
// then removed from the address bar. Kept in memory only; never written to storage.
const TOKEN: string | null = (() => {
  const m = /[#&]t=([A-Za-z0-9_-]{43,128})/.exec(location.hash);
  history.replaceState(null, '', location.pathname + location.search);
  return m ? m[1] : null;
})();

// --- Session (C-5) -------------------------------------------------------------------------
// Session logic lives in ./session (unit-tested); this block only wires it to the page.
const noticePanel = $<HTMLDivElement>('notice');
const resultText = $<HTMLParagraphElement>('result');
const startBtn = $<HTMLButtonElement>('start');
const sessionBar = $<HTMLDivElement>('session-bar');
const promptPanel = $<HTMLDivElement>('prompt');

function clearBrowserState(): void {
  garment.visible = false;
  cloth = new Cloth(mesh);
  positions.fill(0);
  geo.attributes.position.needsUpdate = true;
  gm.maskData.fill(0);
  gm.maskTex.needsUpdate = true;
  videoCtx.clearRect(0, 0, videoCv.width, videoCv.height);
  smallCtx.clearRect(0, 0, smallCv.width, smallCv.height);
  filter.reset();
  worldFilter.reset();
  silFit.reset();
  jewelView.hide();
  jewelState.reset();
  lastT = 0;
  fps = 0;
  meanLum = 0.5;
  renderer.clear();
}

const session = new MirrorSession({
  openSocket: () => {
    const url = location.port === '5173' ? 'ws://127.0.0.1:8765/ws' : `ws://${location.host}/ws`;
    return new WebSocket(url, ['vtm.v1', `vtm.auth.${TOKEN}`]) as unknown as SocketLike;
  },
  now: () => Date.now(),
  setInterval: (fn, ms) => window.setInterval(fn, ms),
  clearInterval: (id) => window.clearInterval(id),
  setTimeout: (fn, ms) => window.setTimeout(fn, ms),
  clearTimeout: (id) => window.clearTimeout(id),
  clear: clearBrowserState,
  onFrame: (buf) => void onFrame(buf),
  ui: {
    started: () => {
      sessionBar.hidden = false;
      hint.textContent = 'Step in front of the mirror';
    },
    ended: (message) => {
      sessionBar.hidden = true;
      promptPanel.hidden = true;
      hint.textContent = '';
      resultText.textContent = message;
      noticePanel.hidden = false;
      startBtn.disabled = TOKEN === null;
    },
    prompt: (text) => {
      $<HTMLParagraphElement>('prompt-text').textContent = text;
      promptPanel.hidden = false;
    },
    hint: (text) => {
      hint.textContent = text;
    },
    hideOverlays: () => {
      garment.visible = false;
      jewelView.hide();
    },
  },
});

startBtn.onclick = () => {
  if (!TOKEN) return;
  startBtn.disabled = true;
  resultText.textContent = '';
  noticePanel.hidden = true;
  session.start();
};
$<HTMLButtonElement>('end').onclick = () => session.end();
$<HTMLButtonElement>('prompt-end').onclick = () => session.end();
$<HTMLButtonElement>('continue').onclick = () => {
  promptPanel.hidden = true;
  session.continueSession();
};
window.addEventListener('pointerdown', () => session.touch(), { passive: true });
window.addEventListener('keydown', () => session.touch());

startBtn.disabled = TOKEN === null;
if (TOKEN === null) resultText.textContent = 'Open the link printed by the mirror service to start.';

// --- Jewellery controls (Phase D) ---------------------------------------------------------------
for (const piece of ['necklace', 'earrings', 'bracelet'] as const) {
  const btn = $<HTMLButtonElement>(`jewel-${piece}`);
  btn.onclick = () => {
    jewelChoice[piece] = !jewelChoice[piece];
    btn.setAttribute('aria-pressed', String(jewelChoice[piece]));
    if (!jewelChoice[piece]) jewelView.hide(); // redrawn on the next frame for the pieces still on
  };
}
$<HTMLButtonElement>('jewel-metal').onclick = () => {
  metal = metal === 'gold' ? 'silver' : 'gold';
  jewelView.setMetal(metal);
  $<HTMLButtonElement>('jewel-metal').textContent = metal === 'gold' ? 'Gold' : 'Silver';
};
