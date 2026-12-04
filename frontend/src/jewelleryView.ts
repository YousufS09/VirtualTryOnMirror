// Three.js drawing of the jewellery (Phase D). Rendering only: positions come from ./jewellery.
// Metal look: physically based metal with a generated studio environment (RoomEnvironment, part of three, MIT).
// Scene units are image pixels (see main.ts); world metres are projected before drawing.

import * as THREE from 'three';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';
import { type Body, type GarmentSpec, type Projection, project, type Pt, type V3 } from './garment';
import {
  braceletRing,
  earringAnchor,
  earringTargets,
  frontHalf,
  type JewelleryState,
  linkRest,
  necklaceCollide,
  necklaceFront,
  necklaceNeckR,
  necklaceTargets,
  PENDANT,
} from './jewellery';

export type Metal = 'gold' | 'silver';
export const METALS: Record<Metal, number> = { gold: 0xe2b857, silver: 0xdfe3e8 };

export interface JewelleryChoice {
  necklace: boolean;
  earrings: boolean;
  bracelet: boolean;
}

const CHAIN_R = 0.0016; // metres
const BANGLE_R = 0.0045;
const PENDANT_R = 0.009;
const BEAD_R = 0.0045;
const MIN_PX = 1.2;

export class JewelleryView {
  private readonly material: THREE.MeshStandardMaterial;
  private readonly group = new THREE.Group();
  private readonly necklace: THREE.Mesh;
  private readonly pendant: THREE.Mesh;
  private readonly earChains: Record<'left' | 'right', THREE.Mesh>;
  private readonly earBeads: Record<'left' | 'right', THREE.Mesh>;
  private readonly bangles: Record<'left' | 'right', THREE.Mesh>;

  constructor(renderer: THREE.WebGLRenderer, scene: THREE.Scene) {
    const pmrem = new THREE.PMREMGenerator(renderer);
    const env = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    pmrem.dispose();
    this.material = new THREE.MeshStandardMaterial({ color: METALS.gold, metalness: 1, roughness: 0.28, envMap: env, envMapIntensity: 1.2 });
    const mesh = (g: THREE.BufferGeometry) => {
      const m = new THREE.Mesh(g, this.material);
      m.frustumCulled = false;
      m.visible = false;
      this.group.add(m);
      return m;
    };
    this.necklace = mesh(new THREE.BufferGeometry());
    this.pendant = mesh(new THREE.OctahedronGeometry(1, 0));
    this.earChains = { left: mesh(new THREE.BufferGeometry()), right: mesh(new THREE.BufferGeometry()) };
    this.earBeads = { left: mesh(new THREE.SphereGeometry(1, 12, 8)), right: mesh(new THREE.SphereGeometry(1, 12, 8)) };
    this.bangles = { left: mesh(new THREE.BufferGeometry()), right: mesh(new THREE.BufferGeometry()) };
    this.group.renderOrder = 2; // after the garment and the arm proxies (depth), so arms still hide jewellery
    scene.add(this.group);
  }

  setMetal(m: Metal): void {
    this.material.color.setHex(METALS[m]);
  }

  hide(): void {
    this.group.children.forEach((c) => (c.visible = false));
  }

  private tube(target: THREE.Mesh, pts: V3[], proj: Projection, radiusM: number, closed = false): void {
    if (pts.length < 2) {
      target.visible = false;
      return;
    }
    const scale = (Math.abs(proj.sx) + Math.abs(proj.sy)) / 2;
    const curve = new THREE.CatmullRomCurve3(pts.map((p) => new THREE.Vector3(...project(proj, p))), closed);
    const geo = new THREE.TubeGeometry(curve, Math.max(8, pts.length * 3), Math.max(MIN_PX, radiusM * scale), 6, closed);
    target.geometry.dispose();
    target.geometry = geo;
    target.visible = true;
  }

  private place(target: THREE.Mesh, p: V3, proj: Projection, radiusM: number): void {
    const scale = (Math.abs(proj.sx) + Math.abs(proj.sy)) / 2;
    target.position.set(...project(proj, p));
    target.scale.setScalar(Math.max(MIN_PX * 1.5, radiusM * scale));
    target.visible = true;
  }

  /** Draw one frame. world/img are filtered landmarks; body carries the garment fit. */
  update(
    choice: JewelleryChoice, state: JewelleryState, spec: GarmentSpec, body: Body, world: V3[], img: Pt[],
    proj: Projection, dt: number,
  ): void {
    if (choice.necklace) {
      const targets = necklaceTargets(body, spec);
      const pts = state.necklace.step(targets, linkRest(targets, state.necklace.links), body.down, dt, necklaceCollide(body, spec, necklaceNeckR(body, spec)));
      this.tube(this.necklace, necklaceFront(pts, body), proj, CHAIN_R);
      this.place(this.pendant, [pts[PENDANT][0], pts[PENDANT][1] + PENDANT_R * 0.8, pts[PENDANT][2]], proj, PENDANT_R);
      this.pendant.scale.y *= 1.5; // drop shape
    } else {
      this.necklace.visible = this.pendant.visible = false;
    }
    for (const side of ['left', 'right'] as const) {
      const anchor = choice.earrings ? earringAnchor(world, img, side, body) : null;
      if (anchor) {
        const chain = state.earrings[side];
        const targets = earringTargets(anchor, body.down);
        const pts = chain.step(targets, linkRest(targets, chain.links), body.down, dt);
        this.tube(this.earChains[side], pts, proj, CHAIN_R * 0.8);
        this.place(this.earBeads[side], pts[pts.length - 1], proj, BEAD_R);
      } else {
        this.earChains[side].visible = this.earBeads[side].visible = false;
      }
      const ring = choice.bracelet ? braceletRing(world, img, side, body.sHalf) : null;
      if (ring) this.tube(this.bangles[side], frontHalf(ring.ring, ring.centre), proj, BANGLE_R);
      else this.bangles[side].visible = false;
    }
  }
}
