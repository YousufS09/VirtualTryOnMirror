# Evidence: R3 touch-idle timer (2026-12-03)

PRIV-17 R3: while a person is in view, 180 s without a touch or key press shows "Still trying on?". No answer within 20 s ends the session (`idle_timeout`). The browser sends `{"type":"touch"}` at most once per second (no position or content). Continue answers the prompt. R3 does not run while nobody is in view (R2/R4 apply then).

Contract: mirror-stream 0.1.0 → 0.2.0 (additive: client `touch`, server event `still_there`). Frontend fixture copy updated.

Results: backend pytest 50 passed, exit 0 ([backend-pytest.log](backend-pytest.log)); frontend vitest 28 passed, exit 0 ([frontend-vitest.log](frontend-vitest.log)); `tsc --noEmit` and `npm run build` exit 0.

One existing test changed: `test_max_warning_then_max_duration` now touches before each check, because a 14-minute session with no touch is ended earlier by R3.

NOT TESTED: real browser touch events; timing at production values in a real run.
