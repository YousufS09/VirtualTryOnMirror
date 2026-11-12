// Parser for the mirror service's binary frame message (see backend/mirror_service/protocol.py).

/** One pose landmark: x, y normalised to the mirrored frame; z relative depth; visibility 0..1. */
export type Landmark = [number, number, number, number];

export interface FrameHeader {
  t: number;
  w: number;
  h: number;
  pose: Landmark[] | null;
  /** World landmarks: metres, hip-centred, camera-aligned axes. */
  world: [number, number, number][] | null;
  mw: number;
  mh: number;
  ms: number;
}

export interface Frame {
  header: FrameHeader;
  jpeg: Uint8Array;
  mask: Uint8Array;
}

export function parseFrame(buf: ArrayBuffer): Frame {
  const dv = new DataView(buf);
  const hl = dv.getUint32(0, true);
  const header = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 4, hl))) as FrameHeader;
  let o = 4 + hl;
  const jl = dv.getUint32(o, true);
  o += 4;
  const jpeg = new Uint8Array(buf, o, jl);
  const mask = new Uint8Array(buf, o + jl);
  return { header, jpeg, mask };
}
