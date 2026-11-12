// Rapier adapters (WASM). Two approaches:
//  - "joints": each particle is a dynamic rigid body with a ball collider, edges are rope joints
//    (max-distance constraints), pins are kinematic bodies.
//  - "soft":   Rapier 0.21's native soft body (particles + edges + bend edges), with a triangle
//    surface (cloth) or a wire (chain) colliding with the body proxy; pins use kinematic targets.
// The body proxy is one kinematic position-based rigid body with capsule/ball colliders.
// Both the plain and the SIMD WASM builds can be passed in as the module.
// B-5 spike code: not production code.

import type RAPIER_T from '@dimforge/rapier3d-compat';
import type { Pose } from '../math';
import { EDGE_BEND, EDGE_STRUCTURAL, type SceneDef } from '../scene';
import { capsuleFrame, particleWorld } from './common';
import type { EngineConfig, Sim } from './types';

type R = typeof RAPIER_T;

export interface RapierConfig {
  mode: 'joints' | 'soft';
  /** Rapier solver iterations (substeps in its TGS-soft solver); default 4. */
  solverIterations: number;
  ccd: boolean;
  linearDamping: number;
  friction: number;
  /** soft mode: natural frequency (Hz) and damping ratio of edges and bend edges. */
  edgeHz: number;
  bendHz: number;
  dampingRatio: number;
}

export const RAPIER_DEFAULTS: RapierConfig = {
  mode: 'joints',
  solverIterations: 4,
  ccd: false,
  linearDamping: 0.1,
  friction: 0.3,
  edgeHz: 60,
  bendHz: 5,
  dampingRatio: 1,
};

/** Per-mode, per-scene overrides chosen by the B-5 tuning sweep (Node, plain WASM build). */
export function rapierOverrides(mode: 'joints' | 'soft', kind: 'cloth' | 'chain'): Partial<RapierConfig> {
  if (mode === 'joints') return kind === 'chain' ? { solverIterations: 16 } : { solverIterations: 8 };
  return kind === 'chain' ? { edgeHz: 240, solverIterations: 8 } : { edgeHz: 240 };
}

// interaction groups: (membership << 16) | filter
const GROUP_PARTICLE = (0x0001 << 16) | 0x0002;
const GROUP_BODY = (0x0002 << 16) | 0x0001;

export class RapierSim implements Sim {
  readonly name: string;
  cfg: RapierConfig;
  private R: R;
  private pkg: string;
  private world!: InstanceType<R['World']>;
  private proxy!: InstanceType<R['RigidBody']>;
  private bodies: InstanceType<R['RigidBody']>[] = [];
  private soft: InstanceType<R['SoftBody']> | null = null;
  private scene!: SceneDef;
  private jointCount = 0;
  private tmp = [0, 0, 0];

  private userCfg: Partial<RapierConfig>;

  constructor(rapier: R, pkg: string, cfg: Partial<RapierConfig> = {}) {
    this.R = rapier;
    this.pkg = pkg;
    this.userCfg = cfg;
    this.cfg = { ...RAPIER_DEFAULTS, ...cfg };
    this.name = `rapier-${this.cfg.mode}`;
  }

  init(scene: SceneDef, pose0: Pose, dt: number): void {
    const R = this.R;
    this.scene = scene;
    const mode = this.userCfg.mode ?? RAPIER_DEFAULTS.mode;
    this.cfg = { ...RAPIER_DEFAULTS, ...rapierOverrides(mode, scene.kind), ...this.userCfg };
    const world = new R.World({ x: 0, y: -9.81, z: 0 });
    world.timestep = dt;
    world.integrationParameters.numSolverIterations = this.cfg.solverIterations;
    this.world = world;

    const proxy = world.createRigidBody(
      R.RigidBodyDesc.kinematicPositionBased()
        .setTranslation(pose0.p[0], pose0.p[1], pose0.p[2])
        .setRotation({ x: pose0.q[0], y: pose0.q[1], z: pose0.q[2], w: pose0.q[3] }),
    );
    for (const c of scene.colliders) {
      let d: InstanceType<R['ColliderDesc']>;
      if (c.kind === 'sphere') {
        d = R.ColliderDesc.ball(c.r).setTranslation(c.c[0], c.c[1], c.c[2]);
      } else {
        const f = capsuleFrame(c);
        d = R.ColliderDesc.capsule(f.halfHeight, c.r)
          .setTranslation(f.mid[0], f.mid[1], f.mid[2])
          .setRotation({ x: f.q[0], y: f.q[1], z: f.q[2], w: f.q[3] });
      }
      d.setCollisionGroups(GROUP_BODY).setFriction(this.cfg.friction);
      world.createCollider(d, proxy);
    }
    this.proxy = proxy;

    if (this.cfg.mode === 'joints') this.initJoints(scene, pose0);
    else this.initSoft(scene, pose0);
  }

  private initJoints(scene: SceneDef, pose0: Pose): void {
    const R = this.R;
    const world = this.world;
    const tmp = this.tmp;
    this.bodies = [];
    for (let i = 0; i < scene.n; i++) {
      particleWorld(scene, pose0, i, tmp);
      if (scene.isPinned[i]) {
        this.bodies.push(world.createRigidBody(R.RigidBodyDesc.kinematicPositionBased().setTranslation(tmp[0], tmp[1], tmp[2])));
      } else {
        const b = world.createRigidBody(
          R.RigidBodyDesc.dynamic()
            .setTranslation(tmp[0], tmp[1], tmp[2])
            .lockRotations()
            .setLinearDamping(this.cfg.linearDamping)
            .setCanSleep(false)
            .setCcdEnabled(this.cfg.ccd),
        );
        world.createCollider(
          R.ColliderDesc.ball(scene.particleRadius)
            .setMass(scene.mass[i])
            .setCollisionGroups(GROUP_PARTICLE)
            .setFriction(this.cfg.friction),
          b,
        );
        this.bodies.push(b);
      }
    }
    const zero = { x: 0, y: 0, z: 0 };
    for (let e = 0; e < scene.rest.length; e++) {
      world.createImpulseJoint(
        R.JointData.rope(scene.rest[e], zero, zero),
        this.bodies[scene.edges[2 * e]],
        this.bodies[scene.edges[2 * e + 1]],
        true,
      );
    }
    this.jointCount = scene.rest.length;
  }

  private initSoft(scene: SceneDef, pose0: Pose): void {
    const R = this.R;
    const tmp = this.tmp;
    const pos = new Float32Array(3 * scene.n);
    for (let i = 0; i < scene.n; i++) {
      particleWorld(scene, pose0, i, tmp);
      pos[3 * i] = tmp[0];
      pos[3 * i + 1] = tmp[1];
      pos[3 * i + 2] = tmp[2];
    }
    const structural: number[] = [];
    const bend: number[] = [];
    for (let e = 0; e < scene.rest.length; e++) {
      const k = scene.edgeKind[e];
      (k === EDGE_BEND ? bend : structural).push(scene.edges[2 * e], scene.edges[2 * e + 1]);
    }
    const mat = new R.SoftBodyMaterial();
    mat.edgeSoftness = { naturalFrequency: this.cfg.edgeHz, dampingRatio: this.cfg.dampingRatio };
    mat.bendSoftness = { naturalFrequency: this.cfg.bendHz, dampingRatio: this.cfg.dampingRatio };
    const desc = new R.SoftBodyDesc(pos)
      .setEdges(structural)
      .setMasses(scene.mass)
      .setPinnedParticles(scene.pinned)
      .setParticleRadius(scene.particleRadius)
      .setLinearDamping(this.cfg.linearDamping)
      .setCanSleep(false)
      .setMaterial(mat)
      .setSurfaceCollider(R.ColliderDesc.ball(scene.particleRadius).setCollisionGroups(GROUP_PARTICLE).setFriction(this.cfg.friction));
    if (bend.length) desc.setBendEdges(bend);
    if (scene.kind === 'cloth') desc.setSurface(scene.triangles).setOriented(false);
    else {
      const seg: number[] = [];
      for (let e = 0; e < scene.rest.length; e++)
        if (scene.edgeKind[e] === EDGE_STRUCTURAL) seg.push(scene.edges[2 * e], scene.edges[2 * e + 1]);
      desc.setWire(seg);
    }
    this.soft = this.world.createSoftBody(desc);
    this.jointCount = scene.rest.length;
  }

  step(pose: Pose): void {
    const scene = this.scene;
    const tmp = this.tmp;
    this.proxy.setNextKinematicTranslation({ x: pose.p[0], y: pose.p[1], z: pose.p[2] });
    this.proxy.setNextKinematicRotation({ x: pose.q[0], y: pose.q[1], z: pose.q[2], w: pose.q[3] });
    const v = { x: 0, y: 0, z: 0 };
    for (let j = 0; j < scene.pinned.length; j++) {
      const i = scene.pinned[j];
      particleWorld(scene, pose, i, tmp);
      v.x = tmp[0];
      v.y = tmp[1];
      v.z = tmp[2];
      if (this.soft) this.soft.setParticleKinematicTarget(i, v);
      else this.bodies[i].setNextKinematicTranslation(v);
    }
    this.world.step();
  }

  read(out: Float32Array): void {
    if (this.soft) {
      out.set(this.soft.particlePositions());
      return;
    }
    const b = this.bodies;
    for (let i = 0; i < b.length; i++) {
      const t = b[i].translation();
      out[3 * i] = t.x;
      out[3 * i + 1] = t.y;
      out[3 * i + 2] = t.z;
    }
  }

  info(): EngineConfig {
    return {
      ...this.cfg,
      package: this.pkg,
      rapierVersion: this.R.version(),
      constraint: this.cfg.mode === 'joints' ? 'rope joint (max distance)' : 'soft-body edges + bend edges',
      constraints: this.jointCount,
      language: 'Rust -> WASM',
      threads: 1,
    };
  }

  dispose(): void {
    this.world?.free();
    this.bodies = [];
    this.soft = null;
  }
}
