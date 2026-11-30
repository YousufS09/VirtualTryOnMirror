"""Session timers for the Phase C walkthrough (C-5, PRIV-10 to PRIV-17 subset).

Pure logic with an injectable clock so every timer is unit-tested without waiting.
Values are the proposed PoC values in privacy-requirements.md (PRIV-17), provisional until the
Privacy Engineer and human approve them (H-02). Nothing here stores data; it only measures time.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable

NOTICE_VERSION = "2026-11-30-1"  # PRIV-12: the client must send the version it showed
START_TIMEOUT_S = 30.0  # R1: a connection that does not start within 30 s is closed
PERSON_LOST_PROMPT_S = 10.0  # PRIV-15 / R4: after 10 s without a person, ask "Continue?"
PERSON_LOST_END_S = 30.0  # R2 / R4: no person and no "Continue" tap for 30 s in total ends the session
MAX_SESSION_S = 15 * 60.0  # R5: absolute maximum
MAX_WARNING_S = 14 * 60.0  # R5: warning at 14 min


@dataclass
class Session:
    clock: Callable[[], float] = time.monotonic
    opened: float = field(init=False)
    started: float | None = None
    lost_since: float | None = None
    prompted: bool = False
    warned: bool = False

    def __post_init__(self) -> None:
        self.opened = self.clock()

    def accept_start(self, notice_version: object) -> bool:
        """Valid only once, only with the current notice version (PRIV-12)."""
        if self.started is not None or notice_version != NOTICE_VERSION:
            return False
        self.started = self.clock()
        return True

    def start_expired(self) -> bool:
        return self.started is None and self.clock() - self.opened > START_TIMEOUT_S

    def observe_person(self, present: bool) -> None:
        if present:
            self.lost_since = None
            self.prompted = False
        elif self.lost_since is None:
            self.lost_since = self.clock()

    def on_continue(self) -> None:
        """User tapped Continue on the prompt: restart the person-lost window."""
        if self.lost_since is not None:
            self.lost_since = self.clock()
        self.prompted = False

    def events(self) -> list[str]:
        """Timer events due now, each reported once: person_lost, max_warning, or an end reason."""
        if self.started is None:
            return []
        now = self.clock()
        out: list[str] = []
        if now - self.started >= MAX_SESSION_S:
            return ["max_duration"]
        if now - self.started >= MAX_WARNING_S and not self.warned:
            self.warned = True
            out.append("max_warning")
        if self.lost_since is not None:
            lost = now - self.lost_since
            if lost >= PERSON_LOST_END_S:
                return out + ["idle_timeout"]
            if lost >= PERSON_LOST_PROMPT_S and not self.prompted:
                self.prompted = True
                out.append("person_lost")
        return out
