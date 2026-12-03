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
TOUCH_IDLE_S = 180.0  # R3: no touch for 180 s while a person is present -> "Still trying on?"
TOUCH_PROMPT_S = 20.0  # R3: no answer within 20 s ends the session


@dataclass
class Session:
    clock: Callable[[], float] = time.monotonic
    opened: float = field(init=False)
    started: float | None = None
    lost_since: float | None = None
    prompted: bool = False
    warned: bool = False
    last_touch: float | None = None
    touch_prompted_at: float | None = None

    def __post_init__(self) -> None:
        self.opened = self.clock()

    def accept_start(self, notice_version: object) -> bool:
        """Valid only once, only with the current notice version (PRIV-12)."""
        if self.started is not None or notice_version != NOTICE_VERSION:
            return False
        self.started = self.clock()
        self.last_touch = self.started  # the Start tap is a touch
        return True

    def start_expired(self) -> bool:
        return self.started is None and self.clock() - self.opened > START_TIMEOUT_S

    def observe_person(self, present: bool) -> None:
        if present:
            self.lost_since = None
            self.prompted = False
        elif self.lost_since is None:
            self.lost_since = self.clock()

    def on_touch(self) -> None:
        """Any touch or key press on the mirror (reported by the browser): restart the R3 window."""
        self.last_touch = self.clock()
        self.touch_prompted_at = None

    def on_continue(self) -> None:
        """User tapped Continue on a prompt: restart the person-lost window; it also counts as a touch."""
        if self.lost_since is not None:
            self.lost_since = self.clock()
        self.prompted = False
        self.on_touch()

    def events(self) -> list[str]:
        """Timer events due now, each reported once: person_lost, still_there, max_warning, or an end reason."""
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
        elif self.last_touch is not None:  # R3 applies only while a person is present
            if self.touch_prompted_at is not None:
                if now - self.touch_prompted_at >= TOUCH_PROMPT_S:
                    return out + ["idle_timeout"]
            elif now - self.last_touch >= TOUCH_IDLE_S:
                self.touch_prompted_at = now
                out.append("still_there")
        return out
