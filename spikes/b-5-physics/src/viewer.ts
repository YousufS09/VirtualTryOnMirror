// Interactive viewer and screenshot mode (Three.js renders only; physics comes from the engines).
// /index.html?engine=xpbd&scene=cloth&size=M            real-time playback of the scripted motion
// /index.html?engine=xpbd&scene=cloth&size=M&frame=440  screenshot mode: simulate 440 frames, render once
// Synthetic scenes only.

import * as THREE from 'three';
import { createSim } from './engines/index';
import { FPS, FRAMES, buildScene, phaseOf, poseAtFrame } from './scene';

declare global {
  interface Window {
    __shotReady?: boolean;
    __viewerError?: string;
    __webgl?: string;
  }
}

const q = new URLSearchParams(location.search);
const engine = q.get('engine') ?? 'xpbd';
const sceneKind = q.get('scene') ?? 'cloth';
const size = q.get('size') ?? (sceneKind === 'cloth' ? 'M' : '80');
const shotFrame = q.has('frame') ? Number(q.get('frame')) : null;

async function main(): Promise<void> {
  const ui = document.getElementById('ui')!;
  ui.innerHTML = `
    <label>engine <select id="engine">${['xpbd', 'cannon', 'rapier-joints', 'rapier-soft']
      .map((e) => `<option ${e === engine ? 'selected' : ''}>${e}</option>`)
      .join('')}</select></label>
    <label>scene <select id="scene">${['cloth:S', 'cloth:M', 'cloth:L', 'chain:40', 'chain:80']
      .map((s) => `<option ${s === `${sceneKind}:${size}` ? 'selected' : ''}>${s}</option>`)
      .join('')}</select></label>
    <span id="status"></span>`;
  const reload = () => {
    const [sc, sz] = (document.getElementById('scene') as HTMLSelectElement).value.split(':');
    const en = (document.getElementById('engine') as HTMLSelectElement).value;
    location.search = `?engine=${en}&scene=${sc}&size=${sz}`;
  };
  document.getElementById('engine')!.addEventListener('change', reload);
  document.getElementById('scene')!.addEventListener('change', reload);
  const status = document.getElementById('status')!;

  const scene = buildScene(sceneKind, size);
  const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(1);
  renderer.setSize(960, 720);
  document.getElementById('view')!.appendChild(renderer.domElement);
  const gl = renderer.getContext();
  const dbg = gl.getExtension('WEBGL_debug_renderer_info');
  window.__webgl = dbg ? String(gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL)) : String(gl.getParameter(gl.RENDERER));

  const s3 = new THREE.Scene();
  s3.background = new THREE.Color(0x20232a);
  const cam = new THREE.PerspectiveCamera(sceneKind === 'cloth' ? 40 : 30, 960 / 720, 0.01, 20);
  if (sceneKind === 'cloth') {
    cam.position.set(0.9, 1.45, 1.6);
    cam.lookAt(0, 1.2, 0);
  } else {
    cam.position.set(0.35, 1.62, 0.65);
    cam.lookAt(0, 1.47, 0);
  }
  s3.add(new THREE.HemisphereLight(0xffffff, 0x404050, 1.2));
  const dl = new THREE.DirectionalLight(0xffffff, 1.5);
  dl.position.set(1, 2, 2);
  s3.add(dl);

  // body proxy
  const bodyGroup = new THREE.Group();
  const bodyMat = new THREE.MeshStandardMaterial({ color: 0xb08f7a, roughness: 0.8 });
  for (const c of scene.colliders) {
    let m: THREE.Mesh;
    if (c.kind === 'sphere') {
      m = new THREE.Mesh(new THREE.SphereGeometry(c.r, 24, 16), bodyMat);
      m.position.set(...c.c);
    } else {
      const a = new THREE.Vector3(...c.a);
      const b = new THREE.Vector3(...c.b);
      const len = a.distanceTo(b);
      m = new THREE.Mesh(new THREE.CapsuleGeometry(c.r, len, 8, 24), bodyMat);
      m.position.copy(a).add(b).multiplyScalar(0.5);
      m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), b.clone().sub(a).normalize());
    }
    bodyGroup.add(m);
  }
  s3.add(bodyGroup);

  // simulated object
  const pos = new Float32Array(scene.n * 3);
  const geo = new THREE.BufferGeometry();
  const attr = new THREE.BufferAttribute(pos, 3);
  attr.setUsage(THREE.DynamicDrawUsage);
  geo.setAttribute('position', attr);
  let obj: THREE.Object3D;
  if (scene.kind === 'cloth') {
    geo.setIndex(new THREE.BufferAttribute(scene.triangles, 1));
    obj = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color: 0x3f7fd0, side: THREE.DoubleSide, roughness: 0.9 }));
  } else {
    const grp = new THREE.Group();
    grp.add(new THREE.Line(geo, new THREE.LineBasicMaterial({ color: 0xf0d060 })));
    grp.add(new THREE.Points(geo, new THREE.PointsMaterial({ color: 0xf0d060, size: 0.004 })));
    const pend = new THREE.Mesh(new THREE.SphereGeometry(0.008, 16, 12), new THREE.MeshStandardMaterial({ color: 0xffe080, metalness: 0.8, roughness: 0.3 }));
    pend.name = 'pendant';
    grp.add(pend);
    obj = grp;
  }
  s3.add(obj);

  const sim = await createSim(engine);
  await sim.init(scene, poseAtFrame(0), 1 / FPS);

  const draw = (f: number) => {
    const pose = poseAtFrame(f);
    bodyGroup.position.set(...pose.p);
    bodyGroup.quaternion.set(...pose.q);
    sim.read(pos);
    attr.needsUpdate = true;
    if (scene.kind === 'cloth') geo.computeVertexNormals();
    else {
      const p = obj.getObjectByName('pendant')!;
      p.position.set(pos[3 * scene.pendant], pos[3 * scene.pendant + 1] - 0.008, pos[3 * scene.pendant + 2]);
    }
    geo.computeBoundingSphere();
    renderer.render(s3, cam);
    status.textContent = `${engine} ${sceneKind}:${size} frame ${f} t=${(f / FPS).toFixed(2)} s phase=${phaseOf(f)} | WebGL: ${window.__webgl} | SYNTHETIC body proxy`;
  };

  if (shotFrame !== null) {
    for (let f = 1; f <= shotFrame; f++) sim.step(poseAtFrame(f));
    draw(shotFrame);
    window.__shotReady = true;
    return;
  }
  let f = 0;
  const tick = () => {
    f = f >= FRAMES ? 0 : f + 1;
    if (f === 0) {
      location.reload();
      return;
    }
    sim.step(poseAtFrame(f));
    draw(f);
    requestAnimationFrame(tick);
  };
  draw(0);
  requestAnimationFrame(tick);
}

main().catch((e) => {
  window.__viewerError = String(e?.stack ?? e);
  document.body.append(`error ${window.__viewerError}`);
});
