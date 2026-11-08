# Ground-Truth Accuracy Check — Consent Protocol ("measure, compare, discard")

> **DRAFT — NOT APPROVED. No session with a real person may run under this document.**
> It **requires human approval** by the project owner before any use, plus (2) legal review for the jurisdiction where the checks run and (3) ethics review if a university or other research institution is involved. The approval must be recorded on the task board with date, approver and protocol version before any tester is contacted (task-board item PD-3, [PRIV-31](privacy-requirements.md#priv-31--ground-truth-collection-only-under-an-approved-protocol)). This is an engineering outline, not legal advice.

- **Version**: 0.2 (draft) · **Date**: 2026-11-08 · **Authors**: Privacy Engineer (A-4, rewritten under A-12)
- **Binding human decision (2026-11-08, [ADR-0008](../decisions/0008-no-storage-of-peoples-data.md))**: people's data is never stored anywhere, not even for consenting testers. This version replaces the v0.1 study design (recordings, a study store DS13, participant codes, a key file, retention of images and body data). Nothing of that design remains.
- **Related**: [data-inventory.md](data-inventory.md) element D28 · [privacy-requirements.md](privacy-requirements.md) PRIV-29, PRIV-30, PRIV-31, retention R15 and R17 · accuracy targets in [poc-targets.md](../poc-targets.md#accuracy-targets-estimates-until-validated)

## 1. Principle: measure, compare, discard
In a consented session, the tester's physical (tape and stadiometer) measurements and self-reported best-fit size are entered on the mirror and **compared live, in memory**, with the system's estimates. Inputs and estimates are **discarded with the session purge** (R15). The only thing kept is a set of **anonymous error numbers**, for example:

```text
waist: +2.1 cm   (within the reported uncertainty interval: yes)
height: -0.8 cm  (within interval: yes)
size: one size up
```

Nothing else is retained: **no images or video, no names, no participant codes linkable to people, no absolute body measurements, no landmarks, masks or meshes, no timestamps finer than the day, no session order**.

## 2. Purpose and scope
- **Purpose**: measure the accuracy of the system's height, girth and size-recommendation estimates against physical ground truth, as required by the provisional accuracy targets (height ≤ 3 cm MAE; chest/waist/hip ≤ 5 cm MAE with uncertainty; size recommendation matching the self-reported best-fit size in ≥ 70 % of cases). Results are reported honestly, including failures.
- **In scope**: try-on sessions with consenting adult testers (team members or invited testers) in front of the PoC machine (the dev laptop; internal only); tape and stadiometer measurements; a short best-fit-size question.
- **Out of scope**: members of the public; any recording, screenshot or photo; any test fixture made from a tester; identification, demographic or health analysis; any AI training or evaluation set built from testers; any external service.
- **Sample size**: set by the Body Reconstruction & Measurement Engineer with a statistical justification before approval (the 70 % size-match target needs enough testers for a useful confidence interval). No more testers than that justification needs.

## 3. Roles
| Role | Who (to fill in at approval) | Responsibility |
|---|---|---|
| Owner (accountable) | Human project owner | Approves the protocol; controller-side decisions |
| Lead | Body Reconstruction & Measurement Engineer (with a named human operator) | Comparison design and analysis |
| Measurer(s) | Named people, trained on the tape protocol | Physical measurements; enters them on the mirror |
| Privacy contact | Privacy Engineer (protocol) + a named human | Questions from testers |
| Legal / ethics reviewer | To be named | Review before approval |

## 4. Testers
- **Eligibility**: adults (18+, or the jurisdiction's age of majority if higher) who can give informed consent themselves. No children. No members of the public (PoC demos are internal only).
- **Recruitment**: volunteers. If employees or contractors take part, they are not recruited by their line manager, and taking part or stopping has no effect on employment or evaluation; the information sheet says so (freely given consent, LQ-10).
- **Incentives**: none, or a small fixed token that does not depend on finishing (to be decided with Legal).
- **Diversity**: aim for a spread of body sizes and heights so that accuracy is not measured on one body type only. **Nothing about the tester is recorded to achieve this**, not even a size-chart category, gender or body type.

## 5. Information sheet (contents)
Plain language, available in advance (at least 24 hours before the session where practical) and on paper at the session.
1. Who runs the check and who the controller is; contact for questions.
2. Why: testing how accurately the mirror estimates body measurements and clothing size.
3. What happens: duration (target ≤ 20 min); standing in front of the mirror in a few poses; tape measurements of height, chest/bust, waist and hip (each optional, others only if the analysis plan needs them); one question about best-fit size.
4. Clothing: form-fitting clothing of the tester's choice; no undressing; measurements over light clothing following the written tape protocol.
5. Setting: a screened area with no one else in the camera's view; a measurer of a gender the tester is comfortable with where possible; the tester may bring a companion.
6. **What is kept**: only anonymous error numbers (§ 1). **Nothing is recorded, photographed or saved** about the tester: no images, no names, no codes, no body measurements. Everything else is deleted from the mirror's memory when the session ends.
7. That nothing leaves the machine; the session runs with the network disconnected. MediaPipe, if used, sends anonymous usage metrics (no images or body data) to Google only when the machine is online, which it is not during sessions (G36).
8. That taking part is voluntary, any measurement can be skipped, and the tester can stop at any time with End, which discards everything.
9. **Withdrawal**: during the session, End discards everything. After the session, the error numbers cannot be linked to the tester, so there is nothing to withdraw or delete; the sheet says this clearly before the tester agrees.
10. Rights and lawful basis (filled in after legal review).
11. Risks: low; possible discomfort with being measured; mitigations above.

## 6. Consent
- Separate, unticked choices: (A) taking part in a try-on session in which the system estimates body measurements and size from the camera image in memory; (B) physical measurements and the best-fit-size question entered on the mirror for comparison. Both are required to take part.
- The tester confirms they have read the information sheet, had the chance to ask questions, are 18+, and understand that nothing linkable is kept. If Legal confirms that any processed data is special-category or biometric (LQ-02, LQ-03), item A becomes an **explicit** consent statement naming that category, and any jurisdiction-specific written-release requirement is added.
- **Consent record (needs a human/legal decision, LQ-10)**: by default the project keeps **no** consent record, because nothing else may be retained. If Legal says a record is required, it is kept on paper by the owner, outside the system and the repository, contains no measurements or results, and has no field that links it to any error number.

## 7. Session procedure
1. Confirm eligibility and that the tester has read the information sheet; answer questions; obtain consent (§ 6).
2. The operator starts the service **normally**. There is no recording or capture mode (PRIV-29). The network is disconnected (SEC-18). The area is screened so that no one else is in view. Nobody takes photos, screenshots or screen recordings (PRIV-29 item 4).
3. The tester taps Start after the notice (the internal-tester notice, PRIV-12) and follows the pose script. They can stop at any time.
4. The measurer takes tape measurements following the written protocol (two per site, a third if they differ by more than a set tolerance) and enters the values, and the tester's best-fit size, into the comparison panel (§ 8) during the same session. They are not written down anywhere else (no paper sheet, no notes app).
5. The comparison module computes the error numbers in memory and shows them to the operator.
6. The session ends (End or any end trigger). The purge discards the tape values, the size answer, the system's estimates and everything else of the session (R15). Only the anonymous error record (§ 8) has been kept.
7. Operator checklist: no files other than the anonymous error records were written (the PRIV-29 no-write-path check), no photos or screenshots exist, nothing on paper.

## 8. The comparison and the only record kept
- **Comparison module**: a test-build-only module that never ships in a store or demo build. It is a new flow under PRIV-09 and needs a Privacy Engineer review and a data-inventory entry before it is built. It holds its inputs in memory only, clears them in the session purge and never logs them (PRIV-27).
- **Output record** (the only thing written, through one reviewed writer that accepts nothing else; it is on the PRIV-29 allow-list): protocol version; camera calibration id and scale method (not personal); and per measurement name the **signed error** (system estimate minus ground truth) rounded to 0.1 cm and whether the ground truth fell inside the system's reported uncertainty interval; for size, the class `match` / `one size up` / `one size down` / `other`. No absolute measurement, no size label, no size-chart category, no time of day, no sequence number, no tester attribute.
- **Location**: an accuracy evidence folder (`evidence/<date>-accuracy-*/`); records carry no order (the writer shuffles the file on every append).
- **Anonymity is a claim to prove**: the error numbers describe the system's error, not the person's body. Before any result is published, the lead documents a re-identification check (could a colleague who knows who tested on that day link a record to a person?) and Legal confirms the standard (LQ-10). Published results are aggregates only (MAE, bias, confidence intervals, size-match rate per measurement); breakdowns only where each cell has ≥ 5 testers.

## 9. Retention
| Data | Retention | Then |
|---|---|---|
| Tape values, size answer, system estimates, frames, landmarks and everything else of the session (D28 inputs and all session data) | Memory only, for the session (R15) | Discarded by the session purge |
| Anonymous error records (D28 output) | Persistent, as evidence | Kept; aggregates published |
| Consent record | None by default (§ 6) | n/a |

## 10. Approvals required before any session
- [ ] Sample-size justification and analysis plan (lead)
- [ ] Tape measurement protocol and measurer training record
- [ ] Information sheet and consent text, versioned
- [ ] Legal review: lawful basis, special-category/biometric question (LQ-02, LQ-03), consent record (§ 6), employee participation, incentives, anonymity standard of the error records (LQ-10)
- [ ] Ethics review if a research institution is involved
- [ ] DPIA for the checks, or the checks covered in the project DPIA (PRIV-36)
- [ ] Comparison module reviewed under PRIV-09; PRIV-29 no-write-path tests pass with it enabled
- [ ] **Human approval recorded on the task board (PD-3: date, approver, protocol version)**

## 11. Open points
- Whether the comparison needs a short averaging window (several frames) before the error is computed; inside R9 only.
- Measurement sites for jewellery (wrist, finger) may need a ring sizer and a separate protocol.
- Who acts as controller if checks ever run in a retailer's premises (LQ-01); not in PoC scope.

## Change log
- 2026-11-08: v0.1 outline drafted (A-4), Privacy Engineer. Not approved.
- 2026-11-08: A-9 wording alignment with session-api 0.3.0 / ADR-0006, Privacy Engineer. Not approved.
- 2026-11-08: **v0.2**, rewritten under A-12 as "measure, compare, discard" after the binding human decision that people's data is never stored ([ADR-0008](../decisions/0008-no-storage-of-peoples-data.md)): recordings, debug capture, the study store, participant codes, key file, image retention, fixtures from testers and the withdrawal-deletion process removed; only anonymous error numbers are kept. Still DRAFT; requires human approval before use.
