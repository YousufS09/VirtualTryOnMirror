// B-1 spike: @mediapipe/tasks-vision in a CLASSIC Web Worker (dynamic import of the bundle; the WASM loader is
// fetched with importScripts, because a module worker failed to create a second task: "ModuleFactory not set").
// Frames arrive as transferred
// ImageBitmaps and are closed right after inference. Results stay in memory (posted to the page).
// Face Landmarker is never used (PRIV-05).
let FilesetResolver, PoseLandmarker, HandLandmarker, ImageSegmenter;

const MP_INDEX = {
  left_shoulder: 11, right_shoulder: 12, left_elbow: 13, right_elbow: 14, left_wrist: 15, right_wrist: 16,
  left_hip: 23, right_hip: 24, left_knee: 25, right_knee: 26, left_ankle: 27, right_ankle: 28,
};
let pose = null, hands = null, seg = null, lastTs = -1;

function glInfo() {
  try {
    const gl = new OffscreenCanvas(1, 1).getContext('webgl2');
    const ext = gl.getExtension('WEBGL_debug_renderer_info');
    return { webgl2: true, renderer: ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER), vendor: ext ? gl.getParameter(ext.UNMASKED_VENDOR_WEBGL) : null };
  } catch (e) { return { webgl2: false, error: String(e) }; }
}

async function init(cfg) {
  const t0 = performance.now();
  ({ FilesetResolver, PoseLandmarker, HandLandmarker, ImageSegmenter } = await import('/vendor/vision_bundle.mjs'));
  const fileset = await FilesetResolver.forVisionTasks('/vendor/wasm', false);
  const base = (p) => ({ modelAssetPath: p, delegate: cfg.delegate });
  const canvas = () => (cfg.delegate === 'GPU' ? new OffscreenCanvas(1, 1) : undefined);
  pose = await PoseLandmarker.createFromOptions(fileset, {
    baseOptions: base(`/models/pose_landmarker_${cfg.pose}.task`), canvas: canvas(), runningMode: 'VIDEO', numPoses: 1,
  });
  if (cfg.hands) {
    hands = await HandLandmarker.createFromOptions(fileset, {
      baseOptions: base('/models/hand_landmarker.task'), canvas: canvas(), runningMode: 'VIDEO', numHands: 2,
    });
  }
  if (cfg.seg) {
    seg = await ImageSegmenter.createFromOptions(fileset, {
      baseOptions: base(`/models/${cfg.seg}.tflite`), canvas: canvas(), runningMode: 'VIDEO',
      outputConfidenceMasks: true, outputCategoryMask: false,
    });
  }
  return { initMs: performance.now() - t0, gl: glInfo(), crossOriginIsolated: self.crossOriginIsolated, hardwareConcurrency: navigator.hardwareConcurrency };
}

function run(bitmap, ts) {
  ts = Math.max(Math.round(ts), lastTs + 1); lastTs = ts;
  const t = {};
  const t0 = performance.now();
  const r = pose.detectForVideo(bitmap, ts);
  const t1 = performance.now(); t.pose = t1 - t0;
  let pts = null;
  if (r.landmarks && r.landmarks.length) {
    const lm = r.landmarks[0]; pts = {};
    for (const [k, i] of Object.entries(MP_INDEX)) pts[k] = [lm[i].x * bitmap.width, lm[i].y * bitmap.height, lm[i].visibility ?? 0];
  }
  let nh = null, tp = t1;
  if (hands) {
    const hr = hands.detectForVideo(bitmap, ts); nh = hr.landmarks.length;
    const t2 = performance.now(); t.hands = t2 - tp; tp = t2;
  }
  if (seg) {
    // Synchronous call; masks are read (forces completion on GPU) and then released immediately.
    seg.segmentForVideo(bitmap, ts, (res) => {
      const m = res.confidenceMasks?.[0];
      if (m) { m.getAsFloat32Array(); }
      res.close?.();
    });
    const t2 = performance.now(); t.segmentation = t2 - tp;
  }
  t.total = performance.now() - t0;
  bitmap.close();
  return { pts, nh, t };
}

self.onmessage = async (ev) => {
  const m = ev.data;
  try {
    if (m.type === 'init') self.postMessage({ type: 'ready', info: await init(m.cfg) });
    else if (m.type === 'frame') self.postMessage({ type: 'result', id: m.id, transform: m.transform, ...run(m.bitmap, m.ts) });
    else if (m.type === 'close') { pose?.close(); hands?.close(); seg?.close(); self.postMessage({ type: 'closed' }); }
  } catch (e) {
    self.postMessage({ type: 'error', error: String(e && e.stack || e).slice(0, 600) });
  }
};
