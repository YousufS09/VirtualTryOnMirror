// C-0 (TypeScript side): the messages the Phase C service sends and accepts must match
// contracts/mirror-stream.schema.json (ADR-0013). Uses Ajv 2020-12 and the same live messages
// recorded from the real service (synthetic values) that the Python checks use.
/// <reference types="vite/client" />
import Ajv2020 from 'ajv/dist/2020';
import { describe, expect, it } from 'vitest';
import schemaText from './fixtures/mirror-stream.schema.json?raw';
import recordedText from './fixtures/mirror-stream.messages.json?raw';

const schema = JSON.parse(schemaText) as { $id: string };
const ajv = new Ajv2020({ allErrors: true, strict: true });
ajv.addSchema(JSON.parse(schemaText));

const DEF_FOR_KIND: Record<string, string> = {
  frame_header: 'frameHeader',
  server_text: 'serverMessage',
  client_text: 'clientMessage',
};

function check(kind: string, body: unknown): string[] {
  const validate = ajv.getSchema(`${schema.$id}#/$defs/${DEF_FOR_KIND[kind]}`);
  if (!validate) throw new Error(`no schema for ${kind}`);
  const ok = validate(body);
  return ok ? [] : (validate.errors ?? []).map((e) => `${e.instancePath} ${e.message}`);
}

type Scenario = { scenario: string; messages: { kind: string; body: Record<string, unknown> }[] };
const recorded = JSON.parse(recordedText) as Scenario[];

describe('C-0 TypeScript contract check (mirror-stream 0.1.0)', () => {
  it('recorded live messages from the real service validate', () => {
    const all = recorded.flatMap((s) => s.messages);
    expect(all.length).toBeGreaterThan(0);
    for (const m of all) expect(check(m.kind, m.body), JSON.stringify(m.body).slice(0, 120)).toEqual([]);
  });

  const pose = Array.from({ length: 33 }, () => [0.5, 0.5, 0.0, 0.9]);
  const header = { t: 5, w: 960, h: 540, pose, world: Array.from({ length: 33 }, () => [0, 0, 0]), mw: 160, mh: 90, ms: 12.5 };
  const receipt = { scope: 'mirror-service', reason: 'user_ended', categories: ['frames', 'landmarks', 'masks'], verified: true };
  const negatives: [string, string, unknown][] = [
    ['frame header with 32 pose landmarks', 'frame_header', { ...header, pose: pose.slice(0, 32) }],
    ['frame header with extra key', 'frame_header', { ...header, debugCapture: true }],
    ['frame header missing ms', 'frame_header', Object.fromEntries(Object.entries(header).filter(([k]) => k !== 'ms'))],
    ['start with old notice version', 'client_text', { type: 'start', noticeVersion: 'old' }],
    ['client sends unknown type', 'client_text', { type: 'frame' }],
    ['session_ended without verified', 'server_text', { event: 'session_ended', reason: 'user_ended', receipt: Object.fromEntries(Object.entries(receipt).filter(([k]) => k !== 'verified')) }],
    ['receipt with logs category', 'server_text', { event: 'session_ended', reason: 'user_ended', receipt: { ...receipt, categories: ['logs'] } }],
    ['receipt with retained field', 'server_text', { event: 'session_ended', reason: 'user_ended', receipt: { ...receipt, retained: [] } }],
    ['error with empty text', 'server_text', { error: '' }],
  ];
  for (const [name, kind, body] of negatives) {
    it(`rejects: ${name}`, () => {
      expect(check(kind, body).length).toBeGreaterThan(0);
    });
  }
});
