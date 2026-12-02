# PoC machine runbook (C-3 and C-4, PoC scope)

- **Status**: Draft 2026-12-02. The human applies every step; nothing here was applied by an agent.
- **Scope**: the dev laptop as the PoC machine, internal demos with team members and consenting testers only (human decision 2026-11-08). Items marked **[future public deployment]** in the [threat model](threat-model.md) (kiosk lockdown, URL allowlist, kiosk account, enclosure, Assigned Access) are **out of scope** here.
- **Check script**: [scripts/poc_posture_check.ps1](../../scripts/poc_posture_check.ps1) reads the current state (no changes, no admin needed for most lines). Keep its output out of the public repository: it describes this laptop's security posture.

## Before every session with a real person

| # | Step | Why | How to check |
|---|---|---|---|
| 1 | Disconnect: Wi-Fi off, Ethernet unplugged, Bluetooth off | SEC-18: no customer data can leave | `scripts/poc_posture_check.ps1` → "Network adapters up" lists none |
| 2 | Close screen recording and screenshot tools (Game Bar, Snipping Tool, OBS, Teams sharing) | SEC-06: nothing of people is saved | Visual check; Game Bar off in Settings → Gaming |
| 3 | Start the service, open the printed link once, confirm the notice shows | C-5, PRIV-12 | Start button appears only after the notice |
| 4 | After the session, press End & delete and wait for "deleted" | PRIV-21 | Message shows `verified` outcome |

## One-time machine settings (PoC scope)

| # | Setting | Source | How to apply (human) | How to check |
|---|---|---|---|---|
| M1 | Hibernation off | SEC-16 | `powercfg /h off` (admin) | `powercfg /a` does not list Hibernate |
| M2 | Windows Error Reporting: no local dumps for `python.exe` and the browser; no upload | SEC-16, PRIV-32 | Settings or registry `HKLM\SOFTWARE\Microsoft\Windows\Windows Error Reporting` (`Disabled`=1) (admin) | check script reads `Disabled` |
| M3 | Kernel memory dump at most "small" | SEC-16 | System Properties → Startup and Recovery | check script reads `CrashDumpEnabled` (3 = small) |
| M4 | Full-disk encryption (BitLocker / Device Encryption) | SEC-15 (recommended for tester sessions; required for public) | Settings → Privacy & security → Device encryption | `manage-bde -status C:` (admin): record "Protection On/Off" only |
| M5 | Host firewall on for all profiles | SEC-18 fallback | Windows Security → Firewall | check script: `netsh advfirewall show allprofiles state` |
| M6 | No remote access tools active (RDP host, Quick Assist, third-party) | SEC-23 | Settings → System → Remote Desktop off | check script reads `fDenyTSConnections` (1 = off) |
| M7 | Camera: only the mirror service uses it | SEC-24, **amended**: since 2026-11-12 the Python service owns the camera (ADR-0001 amendment), not the browser | Settings → Privacy → Camera: allow desktop apps (needed for Python); close other camera apps | Visual check before a session |

## PoC browser policies (C-3, PoC scope of SEC-12)

Apply to the browser used for demos (Edge recommended, because it is already on the machine; browser choice H3 is still open). Machine scope, registry `HKLM\SOFTWARE\Policies\Microsoft\Edge`. **Verify each name against the current Microsoft Edge policy list before applying** (policy names change between versions; ADR-0005).

| Policy | Value | Purpose |
|---|---|---|
| `MetricsReportingEnabled` | 0 | No usage metrics |
| `DiagnosticData` | 0 | No diagnostic data |
| `SyncDisabled` | 1 | No sync of browsing data |
| `BrowserSignin` | 0 | No sign-in |
| `PasswordManagerEnabled` | 0 | No saved passwords |
| `AutofillAddressEnabled` / `AutofillCreditCardEnabled` | 0 | No autofill |
| `SearchSuggestEnabled` | 0 | No search suggestions sent |
| `TranslateEnabled` | 0 | No page text sent for translation |
| `SpellcheckEnabled` | 0 | No text sent to a spellcheck service |
| `HubsSidebarEnabled` | 0 | No sidebar or cloud assistant |
| `PersonalizationReportingEnabled` | 0 | No personalisation data |
| `ScreenCaptureAllowed` | 0 | No screen capture from pages (SEC-06) |

Check: open `edge://policy` and confirm each value shows as applied. The check script lists the values present under the policy key.

## Not covered here
- Kiosk mode, URL allowlist, devtools/downloads off, kiosk account, enclosure, USB lockdown: **[future public deployment]**.
- Packet capture (`pktmon`) for egress (E-2): see [evidence/2026-12-02-e2-egress](../../evidence/2026-12-02-e2-egress/README.md) for the partial check.
