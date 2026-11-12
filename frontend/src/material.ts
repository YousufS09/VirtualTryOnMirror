// Garment surface: 3D shading from the garment's own normals (key light plus darker edges facing away),
// combined with the live video's brightness of the person's own top (folds, room light); a fabric
// pattern or product photo as the surface; trimmed to MediaPipe's person mask with soft edges.
// All inputs stay in memory (ADR-0008).

import * as THREE from 'three';

export const MASK_W = 160;
export const MASK_H = 90;

const vertex = /* glsl */ `
  attribute vec2 gUv;
  attribute float gEdge;
  varying vec2 vUv;
  varying float vEdge;
  varying vec3 vNormal;
  void main() {
    vUv = gUv;
    vEdge = gEdge;
    vNormal = normal;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

const fragment = /* glsl */ `
  precision highp float;
  uniform sampler2D uVideo;
  uniform sampler2D uMask;
  uniform sampler2D uPattern;
  uniform vec2 uRes;
  uniform vec2 uUvScale;
  uniform vec2 uUvOffset;
  uniform float uMeanLum;
  uniform float uShade;
  varying vec2 vUv;
  varying float vEdge;
  varying vec3 vNormal;
  void main() {
    vec3 n = normalize(vNormal);
    if (n.z < 0.0) n = -n;                              // scene z points to the viewer
    vec3 L = normalize(vec3(-0.35, -0.55, 0.9));        // key light from upper left front (scene y is down)
    float light = 0.5 + 0.5 * max(dot(n, L), 0.0);
    light *= mix(0.55, 1.0, pow(clamp(n.z, 0.0, 1.0), 0.6));  // surfaces turning away get darker
    vec2 suv = gl_FragCoord.xy / uRes;                 // screen position, origin bottom-left
    vec3 video = texture2D(uVideo, suv).rgb;           // canvas texture (flipY) matches this origin
    float lum = dot(video, vec3(0.299, 0.587, 0.114));
    // Relative brightness of the person's own top at this pixel: folds, shadows, room light.
    float s = clamp(lum / max(uMeanLum, 0.04), 0.2, 1.9);
    s = mix(1.0, s, uShade) * light * 1.12;
    vec3 fabric = texture2D(uPattern, vUv * uUvScale + uUvOffset).rgb;
    float person = texture2D(uMask, vec2(suv.x, 1.0 - suv.y)).r;  // mask rows start at the image top
    float a = smoothstep(0.3, 0.7, person) * vEdge;
    if (a < 0.03) discard;
    gl_FragColor = vec4(clamp(fabric * s, 0.0, 1.0), a);
  }
`;

export interface GarmentMaterial {
  material: THREE.ShaderMaterial;
  videoTex: THREE.CanvasTexture;
  maskTex: THREE.DataTexture;
  maskData: Uint8Array;
  setPattern(tex: THREE.Texture, uvScale: [number, number], uvOffset?: [number, number]): void;
  setSize(w: number, h: number): void;
  setMeanLum(v: number): void;
}

export function createGarmentMaterial(videoCanvas: HTMLCanvasElement): GarmentMaterial {
  const videoTex = new THREE.CanvasTexture(videoCanvas);
  videoTex.minFilter = THREE.LinearFilter;
  videoTex.generateMipmaps = false;
  const maskData = new Uint8Array(MASK_W * MASK_H);
  const maskTex = new THREE.DataTexture(maskData, MASK_W, MASK_H, THREE.RedFormat, THREE.UnsignedByteType);
  maskTex.minFilter = maskTex.magFilter = THREE.LinearFilter;
  maskTex.needsUpdate = true;
  const material = new THREE.ShaderMaterial({
    vertexShader: vertex,
    fragmentShader: fragment,
    transparent: true,
    depthTest: true,
    depthWrite: true,
    side: THREE.DoubleSide,
    uniforms: {
      uVideo: { value: videoTex },
      uMask: { value: maskTex },
      uPattern: { value: null },
      uRes: { value: new THREE.Vector2(960, 540) },
      uUvScale: { value: new THREE.Vector2(1, 1) },
      uUvOffset: { value: new THREE.Vector2(0, 0) },
      uMeanLum: { value: 0.5 },
      uShade: { value: 0.6 },
    },
  });
  return {
    material,
    videoTex,
    maskTex,
    maskData,
    setPattern(tex, uvScale, uvOffset = [0, 0]) {
      material.uniforms.uPattern.value = tex;
      material.uniforms.uUvScale.value.set(uvScale[0], uvScale[1]);
      material.uniforms.uUvOffset.value.set(uvOffset[0], uvOffset[1]);
    },
    setSize(w, h) {
      material.uniforms.uRes.value.set(w, h);
    },
    setMeanLum(v) {
      material.uniforms.uMeanLum.value = v;
    },
  };
}

// --- Fabrics ---------------------------------------------------------------------------------
// Generated in code (no downloaded asset). Light base colours are lifted a little because the
// re-shading multiplies them by the real lighting.

export interface Fabric {
  name: string;
  swatch: string; // CSS background for the button
  uvScale: [number, number];
  draw?: (ctx: CanvasRenderingContext2D, n: number) => void;
  hex?: string;
}

const solid = (name: string, hex: string): Fabric => ({ name, hex, swatch: hex, uvScale: [1, 1] });

export const FABRICS: Record<'men' | 'women', Fabric[]> = {
  men: [
    solid('White', '#f4f4f0'),
    solid('Navy', '#2a4a80'),
    solid('Maroon', '#8a2a38'),
    {
      name: 'Breton stripe',
      swatch: 'repeating-linear-gradient(0deg,#f4f4f0 0 5px,#2a4a80 5px 9px)',
      uvScale: [1, 7],
      draw: (c, n) => {
        c.fillStyle = '#f4f4f0';
        c.fillRect(0, 0, n, n);
        c.fillStyle = '#2a4a80';
        c.fillRect(0, n * 0.62, n, n * 0.38);
      },
    },
    {
      name: 'Check',
      swatch: 'repeating-linear-gradient(90deg,#9b2d2d 0 6px,#e8e0d0 6px 12px)',
      uvScale: [2, 6],
      draw: (c, n) => {
        c.fillStyle = '#e8e0d0';
        c.fillRect(0, 0, n, n);
        c.globalAlpha = 0.65;
        c.fillStyle = '#9b2d2d';
        c.fillRect(0, 0, n * 0.45, n);
        c.fillRect(0, 0, n, n * 0.45);
        c.globalAlpha = 0.5;
        c.fillStyle = '#1f2d4a';
        c.fillRect(n * 0.7, 0, n * 0.08, n);
        c.fillRect(0, n * 0.7, n, n * 0.08);
        c.globalAlpha = 1;
      },
    },
  ],
  women: [
    solid('Coral', '#ee7c62'),
    solid('Teal', '#26999a'),
    solid('Lavender', '#a896d4'),
    {
      name: 'Polka dot',
      swatch: 'radial-gradient(circle,#f4f0e8 30%,#1d2a44 32%) 0 0/10px 10px',
      uvScale: [3, 8],
      draw: (c, n) => {
        c.fillStyle = '#1d2a44';
        c.fillRect(0, 0, n, n);
        c.fillStyle = '#f4f0e8';
        for (const [x, y] of [[0.25, 0.25], [0.75, 0.75]]) {
          c.beginPath();
          c.arc(x * n, y * n, n * 0.11, 0, Math.PI * 2);
          c.fill();
        }
      },
    },
    {
      name: 'Floral',
      swatch: 'radial-gradient(circle,#e46b8a 35%,#f6efe4 37%) 0 0/12px 12px',
      uvScale: [2, 5],
      draw: (c, n) => {
        c.fillStyle = '#f6efe4';
        c.fillRect(0, 0, n, n);
        const flower = (x: number, y: number, r: number, col: string) => {
          c.fillStyle = col;
          for (let k = 0; k < 5; k++) {
            const t = (k / 5) * Math.PI * 2;
            c.beginPath();
            c.arc(x + Math.cos(t) * r, y + Math.sin(t) * r, r * 0.75, 0, Math.PI * 2);
            c.fill();
          }
          c.fillStyle = '#f2c14e';
          c.beginPath();
          c.arc(x, y, r * 0.55, 0, Math.PI * 2);
          c.fill();
        };
        flower(n * 0.28, n * 0.3, n * 0.09, '#e46b8a');
        flower(n * 0.75, n * 0.72, n * 0.08, '#6a8fd0');
        c.fillStyle = '#5c9a5a';
        c.beginPath();
        c.ellipse(n * 0.55, n * 0.22, n * 0.07, n * 0.03, 0.6, 0, Math.PI * 2);
        c.ellipse(n * 0.2, n * 0.78, n * 0.07, n * 0.03, -0.5, 0, Math.PI * 2);
        c.fill();
      },
    },
  ],
};

export function fabricTexture(f: Fabric): THREE.Texture {
  const n = 256;
  const cv = document.createElement('canvas');
  cv.width = cv.height = n;
  const ctx = cv.getContext('2d')!;
  if (f.draw) f.draw(ctx, n);
  else {
    ctx.fillStyle = f.hex ?? '#ffffff';
    ctx.fillRect(0, 0, n, n);
  }
  const tex = new THREE.CanvasTexture(cv);
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
  tex.anisotropy = 4;
  return tex;
}

/** A product photo chosen by the operator (a garment image, not a person); kept in memory only. */
export async function photoTexture(file: Blob): Promise<THREE.Texture> {
  const bmp = await createImageBitmap(file);
  const tex = new THREE.Texture(bmp as unknown as HTMLImageElement);
  tex.flipY = false; // image top row -> v = 0 -> neckline (garment v grows towards the hem)
  tex.wrapS = tex.wrapT = THREE.ClampToEdgeWrapping;
  tex.needsUpdate = true;
  return tex;
}

/** Mean luminance (0..1) of the video at the given pixel points, from a small downscaled copy. */
export function meanLuminance(small: CanvasRenderingContext2D, scale: number, pts: [number, number][]): number {
  const { width, height } = small.canvas;
  const data = small.getImageData(0, 0, width, height).data;
  let sum = 0;
  let n = 0;
  for (let i = 0; i < pts.length; i += 3) {
    const x = Math.round(pts[i][0] / scale);
    const y = Math.round(pts[i][1] / scale);
    if (x < 0 || y < 0 || x >= width || y >= height) continue;
    const o = (y * width + x) * 4;
    sum += (0.299 * data[o] + 0.587 * data[o + 1] + 0.114 * data[o + 2]) / 255;
    n++;
  }
  return n ? sum / n : 0.5;
}
