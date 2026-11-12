// One Euro filter (Casiez et al., 2012) to steady landmark jitter without much lag.

class LowPass {
  private y: number | null = null;
  filter(x: number, alpha: number): number {
    this.y = this.y === null ? x : alpha * x + (1 - alpha) * this.y;
    return this.y;
  }
  last(): number | null {
    return this.y;
  }
  reset(): void {
    this.y = null;
  }
}

const alpha = (cutoff: number, dt: number) => 1 / (1 + 1 / (2 * Math.PI * cutoff * dt));

export class OneEuro {
  private x = new LowPass();
  private dx = new LowPass();
  private tPrev: number | null = null;
  constructor(
    private minCutoff = 1.2,
    private beta = 0.01,
    private dCutoff = 1.0,
  ) {}

  /** t in seconds. */
  filter(value: number, t: number): number {
    if (this.tPrev === null || t <= this.tPrev) {
      this.tPrev = t;
      this.dx.filter(0, 1);
      return this.x.filter(value, 1);
    }
    const dt = t - this.tPrev;
    this.tPrev = t;
    const prev = this.x.last() ?? value;
    const edx = this.dx.filter((value - prev) / dt, alpha(this.dCutoff, dt));
    const cutoff = this.minCutoff + this.beta * Math.abs(edx);
    return this.x.filter(value, alpha(cutoff, dt));
  }

  reset(): void {
    this.x.reset();
    this.dx.reset();
    this.tPrev = null;
  }
}

/** Filters x and y of every landmark; returns pixel coordinates [x, y, visibility]. */
export class PoseFilter {
  private fx: OneEuro[] = [];
  private fy: OneEuro[] = [];

  apply(pose: [number, number, number, number][], w: number, h: number, tSec: number): [number, number, number][] {
    if (this.fx.length !== pose.length) {
      this.fx = pose.map(() => new OneEuro());
      this.fy = pose.map(() => new OneEuro());
    }
    return pose.map(([x, y, , v], i) => [this.fx[i].filter(x * w, tSec), this.fy[i].filter(y * h, tSec), v]);
  }

  reset(): void {
    this.fx = [];
    this.fy = [];
  }
}

/** Filters MediaPipe world landmarks (metres). Depth is noisier, so it is smoothed more. */
export class WorldFilter {
  private f: OneEuro[][] = [];

  apply(world: [number, number, number][], tSec: number): [number, number, number][] {
    if (this.f.length !== world.length) {
      this.f = world.map(() => [new OneEuro(1.0, 4), new OneEuro(1.0, 4), new OneEuro(0.5, 2)]);
    }
    return world.map((p, i) => [0, 1, 2].map((k) => this.f[i][k].filter(p[k], tSec)) as [number, number, number]);
  }

  reset(): void {
    this.f = [];
  }
}
