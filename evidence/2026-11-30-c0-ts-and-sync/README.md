# Evidence: C-0 TypeScript check and fixture sync (2026-11-30)

- Backend pytest (incl. contract tests and fixture sync): 40 passed, exit 0 (backend-pytest.log).
- Frontend vitest: 28 passed in 4 files, exit 0 (frontend-vitest.log). Includes tests/contract.test.ts (Ajv 2020-12, ajv 8.20.0, MIT): recorded live messages validate; 9 negative cases rejected.
- Frontend tsc: exit 0 (frontend-tsc.log).

Fixture copies: frontend/tests/fixtures holds the schema and recorded messages; a backend test fails if they differ from contracts/ and evidence/.

Earlier runner failure (all frontend files "reading 'config'") was caused by a test importing files outside frontend/; fixed by the fixtures folder.
Not tested: real browser session.
