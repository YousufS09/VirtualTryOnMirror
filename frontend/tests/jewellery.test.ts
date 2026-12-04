// Phase D jewellery: placement, chain physics, collision and visibility on a synthetic upright body.
import { describe, expect, it } from 'vitest';
import { bodyFrom, type Pt, SPECS, type V3 } from '../src/garment';
import {
  braceletRing,
  earringAnchor,
  earringTargets,
  EARRING_LINKS,
  frontHalf,
  linkRest,
  makeEarring,
  makeNecklace,
  necklaceCollide,
  necklaceFront,
  necklaceNeckR,
  necklaceTargets,
  NECKLACE_POINTS,
  PENDANT,
  shellCollide,
  TO_CAMERA,
} from '../src/jewellery';

// MediaPipe world metres: y down, -z towards the camera; person facing the camera.
const world: V3[] = Array.from({ length: 33 }, () => [0, 0, 0] as V3);
world[7] = [0.07, -0.68, 0.02]; // left ear
world[8] = [-0.07, -0.68, 0.02]; // right ear
world[11] = [0.19, -0.5, 0];
world[12] = [-0.19, -0.5, 0];
world[13] = [0.24, -0.25, 0];
world[14] = [-0.24, -0.25, 0];
world[15] = [0.26, -0.02, -0.03];
world[16] = [-0.26, -0.02, -0.03];
world[23] = [0.11, 0, 0];
world[24] = [-0.11, 0, 0];
const img: Pt[] = world.map((w) => [400 * w[0] + 480, 400 * w[1] + 420, 1] as Pt);
const body = bodyFrom(world, img)!;
const dot = (a: V3, b: V3) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const dist = (a: V3, b: V3) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);

describe('necklace', () => {
  it('hangs lower and further forward at the front than at the back', () => {
    const t = necklaceTargets(body, SPECS.men);
    expect(t).toHaveLength(NECKLACE_POINTS);
    expect(dot(t[PENDANT], body.down)).toBeGreaterThan(dot(t[0], body.down) + 0.03);
    expect(dot(t[PENDANT], body.front)).toBeGreaterThan(dot(t[0], body.front));
  });

  it('chain stays connected, finite and in front of the body on a still pose', () => {
    const chain = makeNecklace();
    const t = necklaceTargets(body, SPECS.men);
    const rest = linkRest(t, chain.links);
    let p = chain.x;
    const collide = necklaceCollide(body, SPECS.men, necklaceNeckR(body, SPECS.men));
    for (let i = 0; i < 120; i++) p = chain.step(t, rest, body.down, 1 / 30, collide);
    expect(p.every((q) => q.every(Number.isFinite))).toBe(true);
    chain.links.forEach(([a, b], k) => expect(dist(p[a], p[b]) / rest[k]).toBeLessThan(1.15));
    expect(dot(p[PENDANT], body.front)).toBeGreaterThan(dot(body.sMid, body.front));
  });

  it('shell collision pushes a point inside the body back out', () => {
    // just below the shoulder line, 1 cm in front of the body axis: inside the chest
    const inside: V3 = [body.sMid[0] + body.down[0] * 0.05 + body.front[0] * 0.01, body.sMid[1] + body.down[1] * 0.05 + body.front[1] * 0.01, body.sMid[2] + body.down[2] * 0.05 + body.front[2] * 0.01];
    const out = shellCollide(body, SPECS.men)(inside);
    expect(dist(out, inside)).toBeGreaterThan(0.02);
  });

  it('only the camera-facing run is drawn', () => {
    const front = necklaceFront(necklaceTargets(body, SPECS.men), body);
    expect(front.length).toBeGreaterThan(5);
    expect(front.length).toBeLessThan(NECKLACE_POINTS);
  });
});

describe('earrings', () => {
  it('anchor below the ear point; hidden when the ear is not visible', () => {
    const a = earringAnchor(world, img, 'left', body)!;
    expect(dot(a, body.down)).toBeGreaterThan(dot(world[7], body.down));
    const hidden = img.map((p, i) => (i === 7 ? ([p[0], p[1], 0.1] as Pt) : p));
    expect(earringAnchor(world, hidden, 'left', body)).toBeNull();
  });

  it('the drop hangs straight down and keeps its length', () => {
    const e = makeEarring();
    const a = earringAnchor(world, img, 'right', body)!;
    const t = earringTargets(a, body.down);
    const rest = linkRest(t, e.links);
    let p = e.x;
    for (let i = 0; i < 90; i++) p = e.step(t, rest, body.down, 1 / 30);
    const bead = p[EARRING_LINKS];
    const total = rest.reduce((s, r) => s + r, 0);
    expect(dot(bead, body.down) - dot(a, body.down)).toBeGreaterThan(total * 0.9);
  });
});

describe('bracelet', () => {
  it('ring around the forearm near the wrist, perpendicular to it', () => {
    const r = braceletRing(world, img, 'left', body.sHalf)!;
    const axis: V3 = [world[15][0] - world[13][0], world[15][1] - world[13][1], world[15][2] - world[13][2]];
    const al = Math.hypot(...axis);
    expect(dist(r.centre, world[15])).toBeLessThan(0.04);
    for (const p of r.ring) {
      const d: V3 = [p[0] - r.centre[0], p[1] - r.centre[1], p[2] - r.centre[2]];
      expect(Math.abs(dot(d, axis) / al)).toBeLessThan(1e-6);
    }
  });

  it('front half faces the camera and is one run', () => {
    const r = braceletRing(world, img, 'right', body.sHalf)!;
    const half = frontHalf(r.ring, r.centre);
    expect(half.length).toBeGreaterThan(5);
    for (const p of half) expect(dot([p[0] - r.centre[0], p[1] - r.centre[1], p[2] - r.centre[2]], TO_CAMERA)).toBeGreaterThanOrEqual(0);
  });

  it('hidden when the forearm is not visible', () => {
    const hidden = img.map((p, i) => (i === 16 ? ([p[0], p[1], 0.1] as Pt) : p));
    expect(braceletRing(world, hidden, 'right', body.sHalf)).toBeNull();
  });
});

describe('necklace width', () => {
  it('stays about neck width (not shoulder width) and the front rests on the chest', () => {
    const t = necklaceTargets(body, SPECS.women);
    const across = t.map((p) => Math.abs(p[0] - body.sMid[0]));
    expect(Math.max(...across)).toBeLessThan(body.sHalf * 0.75);
    expect(dot(t[PENDANT], body.front) - dot(body.sMid, body.front)).toBeGreaterThan(0.03);
  });
});
