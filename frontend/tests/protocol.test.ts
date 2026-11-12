import { describe, expect, it } from 'vitest';
import { OneEuro } from '../src/filter';
import { parseFrame } from '../src/protocol';

function pack(header: object, jpeg: Uint8Array, mask: Uint8Array): ArrayBuffer {
  const h = new TextEncoder().encode(JSON.stringify(header));
  const buf = new ArrayBuffer(4 + h.length + 4 + jpeg.length + mask.length);
  const dv = new DataView(buf);
  const u8 = new Uint8Array(buf);
  dv.setUint32(0, h.length, true);
  u8.set(h, 4);
  dv.setUint32(4 + h.length, jpeg.length, true);
  u8.set(jpeg, 8 + h.length);
  u8.set(mask, 8 + h.length + jpeg.length);
  return buf;
}

describe('frame protocol', () => {
  it('parses header, jpeg and mask (same layout as backend pack_frame)', () => {
    const header = { t: 5, w: 4, h: 2, pose: null, mw: 2, mh: 1, ms: 1.5 };
    const f = parseFrame(pack(header, new Uint8Array([0xff, 0xd8, 1]), new Uint8Array([0, 255])));
    expect(f.header).toEqual(header);
    expect([...f.jpeg]).toEqual([0xff, 0xd8, 1]);
    expect([...f.mask]).toEqual([0, 255]);
  });

  it('handles an empty mask', () => {
    const f = parseFrame(pack({ pose: null }, new Uint8Array([1]), new Uint8Array()));
    expect(f.mask.length).toBe(0);
  });
});

describe('one euro filter', () => {
  it('reduces jitter on a still point', () => {
    const f = new OneEuro();
    let maxDev = 0;
    for (let i = 0; i < 200; i++) {
      const noisy = 100 + (i % 2 ? 3 : -3);
      const y = f.filter(noisy, i / 30);
      if (i > 30) maxDev = Math.max(maxDev, Math.abs(y - 100));
    }
    expect(maxDev).toBeLessThan(1.5); // input jitter is ±3 px
  });

  it('follows a fast move without large lag', () => {
    const f = new OneEuro();
    let y = 0;
    for (let i = 0; i < 30; i++) y = f.filter(i * 20, i / 30); // 600 px/s
    expect(29 * 20 - y).toBeLessThan(25);
  });
});
