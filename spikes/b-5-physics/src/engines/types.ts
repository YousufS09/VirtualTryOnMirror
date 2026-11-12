import type { Pose } from '../math';
import type { SceneDef } from '../scene';

export type EngineConfig = Record<string, number | string | boolean>;

/** Common interface every evaluated physics approach implements. */
export interface Sim {
  readonly name: string;
  /** Build the simulation for a scene; particles start at pose0 * restLocal. dt in seconds. */
  init(scene: SceneDef, pose0: Pose, dt: number): Promise<void> | void;
  /** Advance by one frame (dt), with the body proxy moving to `pose` by the end of the frame. */
  step(pose: Pose): void;
  /** Copy world particle positions (n * 3 floats) into out, as a renderer would need them. */
  read(out: Float32Array): void;
  /** Effective configuration (solver settings) for the evidence. */
  info(): EngineConfig;
  dispose(): void;
}
