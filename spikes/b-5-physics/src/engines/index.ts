// Engine factory. Each engine is loaded by dynamic import so that the production build puts it
// in its own chunk (used for the bundle-size measurement).

import type { EngineConfig, Sim } from './types';

export const ENGINE_IDS = [
  'xpbd',
  'cannon',
  'rapier-joints',
  'rapier-soft',
  'rapier-joints-nosimd',
  'rapier-soft-nosimd',
] as const;
export type EngineId = (typeof ENGINE_IDS)[number];

export async function createSim(id: string, cfg: EngineConfig = {}): Promise<Sim> {
  switch (id) {
    case 'xpbd': {
      const m = await import('./xpbd');
      return new m.XpbdSim(cfg as never);
    }
    case 'cannon': {
      const m = await import('./cannon');
      return new m.CannonSim(cfg as never);
    }
    case 'rapier-joints':
    case 'rapier-soft':
    case 'rapier-joints-nosimd':
    case 'rapier-soft-nosimd': {
      const simd = !id.endsWith('-nosimd');
      const mode = id.startsWith('rapier-soft') ? 'soft' : 'joints';
      const R = simd
        ? (await import('@dimforge/rapier3d-simd-compat')).default
        : (await import('@dimforge/rapier3d-compat')).default;
      await R.init();
      const m = await import('./rapier');
      return new m.RapierSim(R as never, simd ? '@dimforge/rapier3d-simd-compat' : '@dimforge/rapier3d-compat', {
        ...(cfg as object),
        mode,
      });
    }
    default:
      throw new Error(`unknown engine ${id}`);
  }
}
