// cannon-es adapter: particles are small sphere bodies linked by DistanceConstraints; the body
// proxy is one kinematic compound body (capsule = cylinder + two spheres); pins are kinematic
// bodies without shapes. Kinematic bodies are driven by velocity so contacts see their motion.
// B-5 spike code: not production code.

import * as CANNON from 'cannon-es';
import { type Pose, lerpPose } from '../math';
import type { SceneDef } from '../scene';
import { angularVelocity, capsuleFrame, particleWorld } from './common';
import type { EngineConfig, Sim } from './types';

export interface CannonConfig {
  iterations: number;
  substeps: number;
  linearDamping: number;
  friction: number;
}

export const CANNON_DEFAULTS: CannonConfig = { iterations: 20, substeps: 2, linearDamping: 0.1, friction: 0.3 };
/** Chain overrides chosen by the B-5 tuning sweep (2 substeps: mean link stretch about 80 %). */
export const CANNON_CHAIN_OVERRIDES: Partial<CannonConfig> = { substeps: 6 };

const G_PARTICLE = 1;
const G_BODY = 2;

export class CannonSim implements Sim {
  readonly name = 'cannon-es';
  cfg: CannonConfig;
  private world!: CANNON.World;
  private bodies: CANNON.Body[] = [];
  private proxy!: CANNON.Body;
  private scene!: SceneDef;
  private pose!: Pose;
  private dt = 1 / 60;
  private constraintCount = 0;

  private userCfg: Partial<CannonConfig>;

  constructor(cfg: Partial<CannonConfig> = {}) {
    this.userCfg = cfg;
    this.cfg = { ...CANNON_DEFAULTS, ...cfg };
  }

  init(scene: SceneDef, pose0: Pose, dt: number): void {
    this.scene = scene;
    this.dt = dt;
    this.pose = pose0;
    this.cfg = { ...CANNON_DEFAULTS, ...(scene.kind === 'chain' ? CANNON_CHAIN_OVERRIDES : {}), ...this.userCfg };
    const world = new CANNON.World({ gravity: new CANNON.Vec3(0, -9.81, 0) });
    world.broadphase = new CANNON.SAPBroadphase(world);
    (world.solver as CANNON.GSSolver).iterations = this.cfg.iterations;
    world.allowSleep = false;
    const mat = new CANNON.Material('m');
    world.defaultContactMaterial.friction = this.cfg.friction;
    world.defaultContactMaterial.restitution = 0;
    this.world = world;

    // body proxy
    const proxy = new CANNON.Body({ mass: 0, type: CANNON.Body.KINEMATIC, material: mat });
    proxy.collisionFilterGroup = G_BODY;
    proxy.collisionFilterMask = G_PARTICLE;
    for (const c of scene.colliders) {
      if (c.kind === 'sphere') {
        proxy.addShape(new CANNON.Sphere(c.r), new CANNON.Vec3(...c.c));
      } else {
        const f = capsuleFrame(c);
        proxy.addShape(
          new CANNON.Cylinder(c.r, c.r, 2 * f.halfHeight, 16),
          new CANNON.Vec3(...f.mid),
          new CANNON.Quaternion(...f.q),
        );
        proxy.addShape(new CANNON.Sphere(c.r), new CANNON.Vec3(...c.a));
        proxy.addShape(new CANNON.Sphere(c.r), new CANNON.Vec3(...c.b));
      }
    }
    proxy.position.set(...pose0.p);
    proxy.quaternion.set(...pose0.q);
    world.addBody(proxy);
    this.proxy = proxy;

    const tmp = [0, 0, 0];
    this.bodies = [];
    for (let i = 0; i < scene.n; i++) {
      particleWorld(scene, pose0, i, tmp);
      let b: CANNON.Body;
      if (scene.isPinned[i]) {
        b = new CANNON.Body({ mass: 0, type: CANNON.Body.KINEMATIC });
        b.collisionResponse = false;
        b.collisionFilterGroup = 0;
        b.collisionFilterMask = 0;
      } else {
        b = new CANNON.Body({
          mass: scene.mass[i],
          shape: new CANNON.Sphere(scene.particleRadius),
          linearDamping: this.cfg.linearDamping,
          fixedRotation: true,
          material: mat,
        });
        b.collisionFilterGroup = G_PARTICLE;
        b.collisionFilterMask = G_BODY;
      }
      b.position.set(tmp[0], tmp[1], tmp[2]);
      world.addBody(b);
      this.bodies.push(b);
    }
    for (let e = 0; e < scene.rest.length; e++) {
      const c = new CANNON.DistanceConstraint(
        this.bodies[scene.edges[2 * e]],
        this.bodies[scene.edges[2 * e + 1]],
        scene.rest[e],
      );
      world.addConstraint(c);
    }
    this.constraintCount = scene.rest.length;
  }

  step(pose: Pose): void {
    const k = this.cfg.substeps;
    const h = this.dt / k;
    const tmp = [0, 0, 0];
    const scene = this.scene;
    for (let s = 1; s <= k; s++) {
      const target = lerpPose(this.pose, pose, s / k);
      const prev = lerpPose(this.pose, pose, (s - 1) / k);
      // drive kinematic proxy by velocity, then integrate
      const p = this.proxy;
      p.position.set(...prev.p);
      p.quaternion.set(...prev.q);
      p.velocity.set((target.p[0] - prev.p[0]) / h, (target.p[1] - prev.p[1]) / h, (target.p[2] - prev.p[2]) / h);
      const w = angularVelocity(prev.q, target.q, h);
      p.angularVelocity.set(w[0], w[1], w[2]);
      for (let j = 0; j < scene.pinned.length; j++) {
        const i = scene.pinned[j];
        const b = this.bodies[i];
        particleWorld(scene, prev, i, tmp);
        b.position.set(tmp[0], tmp[1], tmp[2]);
        particleWorld(scene, target, i, tmp);
        b.velocity.set((tmp[0] - b.position.x) / h, (tmp[1] - b.position.y) / h, (tmp[2] - b.position.z) / h);
      }
      this.world.step(h);
    }
    // snap kinematics exactly onto the target
    this.proxy.position.set(...pose.p);
    this.proxy.quaternion.set(...pose.q);
    for (let j = 0; j < scene.pinned.length; j++) {
      const i = scene.pinned[j];
      particleWorld(scene, pose, i, tmp);
      this.bodies[i].position.set(tmp[0], tmp[1], tmp[2]);
    }
    this.pose = pose;
  }

  read(out: Float32Array): void {
    const b = this.bodies;
    for (let i = 0; i < b.length; i++) {
      const p = b[i].position;
      out[3 * i] = p.x;
      out[3 * i + 1] = p.y;
      out[3 * i + 2] = p.z;
    }
  }

  info(): EngineConfig {
    return {
      ...this.cfg,
      broadphase: 'SAPBroadphase',
      constraint: 'DistanceConstraint (equality)',
      constraints: this.constraintCount,
      language: 'JavaScript',
      threads: 1,
    };
  }

  dispose(): void {
    this.bodies = [];
  }
}
