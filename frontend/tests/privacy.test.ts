// PRIV-24: the production frontend must not persist or record camera-derived data.
// Static scan of the source files (imported as text with Vite's ?raw); fails if a banned API appears.
/// <reference types="vite/client" />
import { describe, expect, it } from 'vitest';
import filterSrc from '../src/filter.ts?raw';
import garmentSrc from '../src/garment.ts?raw';
import mainSrc from '../src/main.ts?raw';
import materialSrc from '../src/material.ts?raw';
import protocolSrc from '../src/protocol.ts?raw';
import sessionSrc from '../src/session.ts?raw';
import jewellerySrc from '../src/jewellery.ts?raw';
import jewelleryViewSrc from '../src/jewelleryView.ts?raw';

const sources: Record<string, string> = {
  'filter.ts': filterSrc,
  'garment.ts': garmentSrc,
  'main.ts': mainSrc,
  'material.ts': materialSrc,
  'protocol.ts': protocolSrc,
  'session.ts': sessionSrc,
  'jewellery.ts': jewellerySrc,
  'jewelleryView.ts': jewelleryViewSrc,
};

const BANNED = [
  /\blocalStorage\b/,
  /\bsessionStorage\b/,
  /\bindexedDB\b/,
  /\bcaches\b/,
  /navigator\.serviceWorker/,
  /\bMediaRecorder\b/,
  /\bcaptureStream\b/,
  /\.toBlob\(/,
  /\.toDataURL\(/,
  /document\.cookie/,
];

describe('PRIV-24 no persistent browser storage or recording APIs', () => {
  for (const [file, text] of Object.entries(sources)) {
    it(`${file} uses none of the banned APIs`, () => {
      for (const re of BANNED) expect(text, `${re} in ${file}`).not.toMatch(re);
    });
  }
});
