// Browser side of a mirror session (C-5), with no DOM access so it can be unit-tested.
// PRIV-10/11: nothing connects until start(). PRIV-12: start sends the shown notice version.
// PRIV-14: end() always works. PRIV-15 / R3: prompts. PRIV-20: the page clears its own copies on every end
// path, before the outcome is shown. R6: 3 s without any service message ends the session on the page.

export const NOTICE_VERSION = '2026-11-30-1'; // must match backend/mirror_service/session.py
export const R6_SILENCE_MS = 3000;
export const END_REPLY_TIMEOUT_MS = 3000; // fallback only: server end-to-receipt measured 0.18-0.31 s (R10 <= 1 s)
export const TOUCH_MIN_INTERVAL_MS = 1000;

export const MESSAGES = {
  deleted: 'Your session has ended and your data has been deleted from this mirror.',
  notConfirmed: 'Your session has ended. The mirror could not confirm deletion; please tell staff.',
  refused: 'Access refused. Open the link printed by the mirror service again.',
  closed: 'The session ended because the connection to the mirror closed.',
  silent: 'The session ended because the mirror stopped responding. The page has cleared its copies.',
  personLost: 'Continue your session?',
  stillThere: 'Still trying on?',
  maxWarning: 'This session ends in one minute',
} as const;

export type Phase = 'idle' | 'starting' | 'active' | 'ending';

export interface SocketLike {
  binaryType: string;
  onopen: (() => void) | null;
  onmessage: ((e: { data: unknown }) => void) | null;
  onclose: ((e: { code: number }) => void) | null;
  send(data: string): void;
  close(code?: number): void;
}

export interface SessionDeps {
  openSocket(): SocketLike;
  now(): number;
  setInterval(fn: () => void, ms: number): number;
  clearInterval(id: number): void;
  setTimeout(fn: () => void, ms: number): number;
  clearTimeout(id: number): void;
  /** PRIV-20: clear every browser copy of the session's data. */
  clear(): void;
  onFrame(buf: ArrayBuffer): void;
  ui: {
    started(): void;
    ended(message: string): void;
    prompt(text: string): void;
    hint(text: string): void;
    hideOverlays(): void;
  };
}

export class MirrorSession {
  phase: Phase = 'idle';
  private ws: SocketLike | null = null;
  private lastMsgAt = 0;
  private lastTouchSent = -Infinity;
  private watchdog = 0;
  private endTimer = 0;

  constructor(private readonly d: SessionDeps) {}

  start(): void {
    if (this.phase !== 'idle') return;
    this.phase = 'starting';
    const sock = this.d.openSocket();
    sock.binaryType = 'arraybuffer';
    this.ws = sock;
    sock.onopen = () => {
      sock.send(JSON.stringify({ type: 'start', noticeVersion: NOTICE_VERSION }));
      this.phase = 'active';
      this.lastMsgAt = this.d.now();
      this.d.ui.started();
      this.watchdog = this.d.setInterval(() => this.checkSilence(), 500);
    };
    sock.onmessage = (e) => {
      this.lastMsgAt = this.d.now();
      this.onMessage(e.data);
    };
    sock.onclose = (e) => {
      if (this.phase === 'idle') return;
      if (e.code === 1008) this.finish(MESSAGES.refused);
      else this.finish(this.phase === 'ending' ? MESSAGES.notConfirmed : MESSAGES.closed);
    };
  }

  end(): void {
    if (!this.ws || this.phase !== 'active') return;
    this.phase = 'ending';
    this.ws.send(JSON.stringify({ type: 'end' }));
    this.endTimer = this.d.setTimeout(() => this.finish(MESSAGES.notConfirmed), END_REPLY_TIMEOUT_MS);
  }

  continueSession(): void {
    this.ws?.send(JSON.stringify({ type: 'continue' }));
  }

  /** R3: report interaction (no position or content), at most once per second, only while active. */
  touch(): void {
    const now = this.d.now();
    if (this.phase !== 'active' || !this.ws || now - this.lastTouchSent < TOUCH_MIN_INTERVAL_MS) return;
    this.lastTouchSent = now;
    this.ws.send(JSON.stringify({ type: 'touch' }));
  }

  private onMessage(data: unknown): void {
    if (typeof data !== 'string') {
      if (this.phase === 'active') this.d.onFrame(data as ArrayBuffer); // frames after the end are dropped
      return;
    }
    const msg = JSON.parse(data) as { error?: string; event?: string; receipt?: { verified?: boolean } };
    if (msg.error) {
      this.d.ui.hint(`Camera error: ${msg.error}`);
    } else if (msg.event === 'person_lost') {
      this.d.ui.hideOverlays();
      this.d.ui.prompt(MESSAGES.personLost);
    } else if (msg.event === 'still_there') {
      this.d.ui.prompt(MESSAGES.stillThere);
    } else if (msg.event === 'max_warning') {
      this.d.ui.hint(MESSAGES.maxWarning);
    } else if (msg.event === 'session_ended') {
      this.finish(msg.receipt?.verified === true ? MESSAGES.deleted : MESSAGES.notConfirmed);
    }
  }

  private checkSilence(): void {
    if (this.phase === 'active' && this.d.now() - this.lastMsgAt > R6_SILENCE_MS) this.finish(MESSAGES.silent);
  }

  /** Every end path: stop timers, close the socket, clear browser copies, then show the outcome. */
  private finish(message: string): void {
    if (this.phase === 'idle') return;
    this.phase = 'idle';
    this.d.clearInterval(this.watchdog);
    this.d.clearTimeout(this.endTimer);
    const sock = this.ws;
    this.ws = null;
    sock?.close(1000);
    this.d.clear();
    this.d.ui.ended(message);
  }
}
