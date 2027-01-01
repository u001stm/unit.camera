# School Live — operational development coordination
2027-01-01 16:27 MSK. Owner exact [six-lane workplan](https://github.com/u001stm/unit.camera/blob/2c3e977a3d2fd3589745a3222888504d88dc38ba/SCHOOL-LIVE-END-TO-END-WORKPLAN-20270101.md) · [P0 base](https://github.com/u001stm/unit.camera/blob/7be3aff4d6d3e2ee0cd84fcd19b9bd8d1f6fbbb4/PRO-HANDOFF-SCHOOL-TABLET-P0-20270101.md) · [six-route comparison contract](https://github.com/u001stm/unit.camera/blob/6d017079931c1af7c3f69a084419b50b9d7c5319/research/p0-preview-comparison/HANDOFF.md).

Goal: **zero normal human manual post-processing minutes**, measured only under comparable real workflow after capture; student selection and photographer confirmation during capture, exception work and explicit send authorization measured separately. No reduction claim before actual observed human baseline and accepted final quality. No live photos/children, secrets, provider submission, production or main changes. All native gates HOLD until camera/tablet/approved host available starting Jan4; first 1/10/20/100, then 600/1000 only after gates. No firmware, unsafe SD writes/deletions, unauthorized uploads.

| Workstream | Parallel delivery and bridge |
|---|---|
| 1 Sony → tablet transport | Main P0 branch feature/school-tablet-p0-pro, shared interface; embedded/GPU comparison research/p0-preview-embedded-gpu-20270101; independent bridge research/p0-preview-stream-20270101 |
| 2 Student gallery / Android host | Same main P0 core: session-bound ticket, three distinct / exactly one main, previous gallery not visible next, no data loss. Preview priority lane comparison. Explicit independent QA: delayed A under pinned L1 after B(L2), and slow reader must not block next pupil. |
| 3 Light / color | Dedicated independent integration feature/school-live-color-20270101, verified reference binding; no per-frame chase, fallback unchanged, actual JPEG numeric QA; real calibration HOLD |
| 4 RAW→master / retouch | Independent feature/school-live-master-20270101 in existing repo; reuse proven master engine, no new converter; real edit OFF pending empirical natural comparator, no unsafe release |
| 5 Yandex / unreliable LTE | Independent feature/school-live-lte-outbox-20270101 in existing repo; actual local throttled mock, durable outbox, exact remote reconciliation, no live write |
| 6 Verified roster/report draft | Independent feature/school-live-report-20270101 in existing repo; exact report cells, categories/absent/group/teacher, typed exception and no external send |

Shared core schema expected from main P0; adapters must bind capture ID/source SHA/session/revision and immutable light block at shutter (not arrival), keep raw/preview/master separate, queue output destination/source/recipe/bytes/verification, draft only verified correct scope. Separate cross-branch integration mapping; no overwrite of independently developed UI. No claiming six separate packages automatically form an integrated product; run actual end-to-end host path, verify restart and wrong-session, source integrity, receipt count, coverage/failures. Actual data and durations to be appended after remote readback. Native real performance and actual human time unknown.

Status: active six directions. Current bounded work will be reviewed at checkpoints, not repeated without new evidence.

### Checkpoint: embedded preview completed
[Comparison handoff](https://github.com/u001stm/unit.camera/blob/c0b55bfa1a18bc715679944703460c84c34a1374/research/p0-preview-comparison/HANDOFF.md): parent recalculated 693 exact proxy results across five distinct CC0 Sony source files; A7RII bounded logical read0.576MB vs RAW43.29MB, repeated p95 47.31ms near LibRaw49.32ms. This is local proxy decode/fit, not physical camera transfer or accepted master. GPU absent. Remaining independent lanes active; main integration steered with code link and constraints.
