# Test Fixtures

Deterministic inputs for unit, contract, regression and benchmark tests.

## Rules
1. **Synthetic or licensed data only. No real people's data, ever.** Fixtures are synthetic (rendered or procedural) or licensed third-party material used under its recorded licence (with a [technology register](../../docs/architecture/technology-register.md) row). No fixture may contain data of a real person captured by this project (images, video, landmarks, masks, meshes, measurements, or anything derived from them), **not even of consenting testers and not by hash reference** (binding human decision 2026-11-08, [ADR-0008](../../docs/architecture/decisions/0008-no-storage-of-peoples-data.md); [PRIV-29](../../docs/architecture/privacy/privacy-requirements.md#priv-29--no-feature-saves-data-of-people), [PRIV-30](../../docs/architecture/privacy/privacy-requirements.md#priv-30--evidence-and-fixture-rules)). There is no study store. Ground-truth checks with testers follow "measure, compare, discard" and produce only anonymous error numbers, which are evidence, not fixtures ([consent protocol](../../docs/architecture/privacy/ground-truth-consent-protocol.md), DRAFT; [PRIV-31](../../docs/architecture/privacy/privacy-requirements.md#priv-31--ground-truth-collection-only-under-an-approved-protocol)).
2. **Provenance for every fixture.** Each subfolder has a `PROVENANCE.md` stating whether the content is synthetic (generator, script, seed) or licensed (source, licence, register row), its creation date, and how to regenerate or re-obtain it.
3. **Licensed material showing people** is used only within its licence, is never mixed with project-captured material, and is never extended with captures of real people.
4. **Ground truth alongside input.** For example: annotated landmarks next to synthetic or licensed images; analytically known measurements next to synthetic bodies; catalogue dimensions next to product images.
5. **Keep fixtures small.** Large media is kept out of git (see `.gitignore`) and referenced by hash.

## Planned layout
| Folder | Contents | Owner |
|---|---|---|
| `perception/` | Images/clips with annotated 2D landmarks and masks | Human Perception Engineer |
| `bodies/` | Synthetic meshes with analytically known measurements (no sets from real people) | 3D Body Reconstruction & Measurement Engineer |
| `products/` | Rights-cleared product images with known dimensions, per category | Product Digitisation Engineer |
| `motion/` | Synthetic or licensed landmark trajectories (incl. noisy) for filtering and physics; never recorded from real people by the project | Fitting & Physics / Perception |
| `contracts/` | Valid and invalid example messages for each schema | Test Automation Engineer |

No fixtures exist yet.
