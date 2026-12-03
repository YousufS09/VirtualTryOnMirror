// PRIV-10/12/14/15/20, R3, R6: browser session logic with a fake socket and a manual clock.
import { beforeEach, describe, expect, it } from 'vitest';
import { END_REPLY_TIMEOUT_MS, MESSAGES, MirrorSession, NOTICE_VERSION, R6_SILENCE_MS, type SocketLike } from '../src/session';

class FakeSocket implements SocketLike {
  binaryType = '';
  onopen: (() => void) | null = null;
  onmessage: ((e: { data: unknown }) => void) | null = null;
  onclose: ((e: { code: number }) => void) | null = null;
  sent: unknown[] = [];
  closed = false;
  send(data: string): void {
    this.sent.push(JSON.parse(data));
  }
  close(): void {
    this.closed = true;
  }
}

function harness() {
  let now = 1000;
  const timers: { id: number; at: number; every?: number; fn: () => void }[] = [];
  let nextId = 1;
  const log: string[] = [];
  const sockets: FakeSocket[] = [];
  const frames: ArrayBuffer[] = [];
  const s = new MirrorSession({
    openSocket: () => {
      const sock = new FakeSocket();
      sockets.push(sock);
      return sock;
    },
    now: () => now,
    setInterval: (fn, ms) => (timers.push({ id: nextId, at: now + ms, every: ms, fn }), nextId++),
    clearInterval: (id) => void timers.splice(0, timers.length, ...timers.filter((t) => t.id !== id)),
    setTimeout: (fn, ms) => (timers.push({ id: nextId, at: now + ms, fn }), nextId++),
    clearTimeout: (id) => void timers.splice(0, timers.length, ...timers.filter((t) => t.id !== id)),
    clear: () => log.push('clear'),
    onFrame: (buf) => frames.push(buf),
    ui: {
      started: () => log.push('started'),
      ended: (m) => log.push(`ended:${m}`),
      prompt: (t) => log.push(`prompt:${t}`),
      hint: (t) => log.push(`hint:${t}`),
      hideOverlays: () => log.push('hide'),
    },
  });
  const advance = (ms: number) => {
    const target = now + ms;
    for (;;) {
      const due = timers.filter((t) => t.at <= target).sort((a, b) => a.at - b.at)[0];
      if (!due) break;
      now = due.at;
      if (due.every) due.at += due.every;
      else timers.splice(timers.indexOf(due), 1);
      due.fn();
    }
    now = target;
  };
  const open = () => {
    s.start();
    sockets[sockets.length - 1].onopen?.();
    return sockets[sockets.length - 1];
  };
  return { s, log, sockets, frames, advance, open, msg: (sock: FakeSocket, data: unknown) => sock.onmessage?.({ data }) };
}

let h: ReturnType<typeof harness>;
beforeEach(() => {
  h = harness();
});

describe('MirrorSession', () => {
  it('opens nothing until start (PRIV-10/11)', () => {
    expect(h.sockets).toHaveLength(0);
    expect(h.s.phase).toBe('idle');
  });

  it('sends start with the notice version and becomes active (PRIV-12)', () => {
    const sock = h.open();
    expect(sock.sent[0]).toEqual({ type: 'start', noticeVersion: NOTICE_VERSION });
    expect(h.s.phase).toBe('active');
    expect(h.log).toContain('started');
  });

  it('verified receipt: clears the page before saying deleted (PRIV-20/21)', () => {
    const sock = h.open();
    h.msg(sock, JSON.stringify({ event: 'session_ended', reason: 'user_ended', receipt: { verified: true } }));
    const i = h.log.indexOf('clear');
    expect(i).toBeGreaterThanOrEqual(0);
    expect(h.log.indexOf(`ended:${MESSAGES.deleted}`)).toBeGreaterThan(i);
    expect(sock.closed).toBe(true);
    expect(h.s.phase).toBe('idle');
  });

  it('unverified receipt never says deleted', () => {
    const sock = h.open();
    h.msg(sock, JSON.stringify({ event: 'session_ended', receipt: { verified: false } }));
    expect(h.log).toContain(`ended:${MESSAGES.notConfirmed}`);
    expect(h.log).not.toContain(`ended:${MESSAGES.deleted}`);
  });

  it('R6: 3 s without any message clears and ends', () => {
    h.open();
    h.advance(R6_SILENCE_MS + 600);
    expect(h.log).toContain('clear');
    expect(h.log).toContain(`ended:${MESSAGES.silent}`);
  });

  it('messages keep the session alive', () => {
    const sock = h.open();
    for (let i = 0; i < 10; i++) {
      h.advance(1000);
      h.msg(sock, new ArrayBuffer(4));
    }
    expect(h.s.phase).toBe('active');
  });

  it('End with no reply clears and says not confirmed (PRIV-14)', () => {
    const sock = h.open();
    h.msg(sock, new ArrayBuffer(4));
    h.s.end();
    expect(sock.sent).toContainEqual({ type: 'end' });
    h.advance(END_REPLY_TIMEOUT_MS + 1);
    expect(h.log).toContain('clear');
    expect(h.log).toContain(`ended:${MESSAGES.notConfirmed}`);
  });

  it('close 1008 clears and says refused', () => {
    const sock = h.open();
    sock.onclose?.({ code: 1008 });
    expect(h.log).toEqual(expect.arrayContaining(['clear', `ended:${MESSAGES.refused}`]));
  });

  it('any other close clears the page (PRIV-20)', () => {
    const sock = h.open();
    sock.onclose?.({ code: 1006 });
    expect(h.log).toEqual(expect.arrayContaining(['clear', `ended:${MESSAGES.closed}`]));
  });

  it('frames reach the renderer only while active', () => {
    const sock = h.open();
    h.msg(sock, new ArrayBuffer(1));
    h.msg(sock, JSON.stringify({ event: 'session_ended', receipt: { verified: true } }));
    h.msg(sock, new ArrayBuffer(2));
    expect(h.frames).toHaveLength(1);
  });

  it('prompts for person_lost (hides overlays) and still_there (PRIV-15, R3)', () => {
    const sock = h.open();
    h.msg(sock, JSON.stringify({ event: 'person_lost' }));
    h.msg(sock, JSON.stringify({ event: 'still_there' }));
    expect(h.log).toEqual(expect.arrayContaining(['hide', `prompt:${MESSAGES.personLost}`, `prompt:${MESSAGES.stillThere}`]));
  });

  it('touch is sent at most once per second and only while active (R3)', () => {
    h.s.touch(); // idle: nothing
    const sock = h.open();
    h.s.touch();
    h.s.touch();
    h.advance(500);
    h.msg(sock, new ArrayBuffer(1));
    h.s.touch();
    h.advance(600);
    h.msg(sock, new ArrayBuffer(1));
    h.s.touch();
    expect(sock.sent.filter((m) => (m as { type: string }).type === 'touch')).toHaveLength(2);
  });

  it('finish is idempotent: one clear, one outcome', () => {
    const sock = h.open();
    h.msg(sock, JSON.stringify({ event: 'session_ended', receipt: { verified: true } }));
    sock.onclose?.({ code: 1000 });
    h.advance(10_000);
    expect(h.log.filter((l) => l === 'clear')).toHaveLength(1);
    expect(h.log.filter((l) => l.startsWith('ended:'))).toHaveLength(1);
  });
});
