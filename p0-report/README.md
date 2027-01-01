# UNIT.CAMERA P0 — school report and exception management

**Measured:** Python 3.12.16 / SQLite 3.55.0, shared Dot Linux host Linux-6.18.64-x86_64-with-glibc2.41; stdlib only, serial process nice 15, no network. Mock metadata workload and independent opaque byte readback, no real JPEG/RAW processing, no portrait data. Main and independent UI unchanged. Tested at owner plan [2c3e977](https://github.com/u001stm/unit.camera/blob/2c3e977a3d2fd3589745a3222888504d88dc38ba/SCHOOL-LIVE-END-TO-END-WORKPLAN-20270101.md). Reuses UNIT.LAB [school QA](https://github.com/u001stm/unit.lab/tree/00d520a802f36f70ed85f79ebf255c9d2edc7e74/experiments/sprint-09-school-manifest) canonical digest and independent roster/frame provenance contract. Its real tiny synthetic JPEG decode stage remains upstream; this report does not duplicate decoding or invent visual trust.

## Run

```bash
cd p0-report
nice -n 15 python -B test_report_gate.py --bench
# A new output DB in an isolated scratch directory; example fixture contains opaque synthetic IDs only.
rev=$(python -c 'import json;print(json.load(open("DEMO-INPUT.json"))["roster"]["revision"])')
python -B report_gate.py --input DEMO-INPUT.json --revision "$rev" --db demo-local.db
```

Example [actual CLI draft](DEMO-DRAFT.json): 10 unique capture metadata records, 5 applicable output slots (3 student's selected incl. 1 main, 1 teacher, 1 class group), 1 absent; 5/5 exact expected refs, no exceptions, no send. [Input](DEMO-INPUT.json), [schema mapping](SCHEMA.md). The fixture uses no image bytes or identities. Report output must remain operator-side, not kiosk-facing.

## Actual measurements
12/12 test methods, **114/114 repeated fault injections HOLD** (38 distinct fault types ×3 separate simulated orders), 0 erroneous drafts. Also actual child process killed with os._exit(73) after UPDATE before SQLite commit: previous committed draft survived reopen exactly; subsequent incomplete/complete revalidation switched HOLD→DRAFT_READY. Revision CAS rejects stale authority; failed transaction preserved previous snapshot. One generated pupil with only one selected frame is deliberately held (1-shot clean cohort is a teacher-only category, not a false three-photo acceptance). Captures reordered without altering associations; injected wrong-source/time/group/orientation, malformed receipt, consent denied, missing remote or remote mutation, duplicate path/output/ID, scope/recipe/version tampering, foreign account, unselected upload, stale selection and roster all held. Independent source authority and remote truth prevent a fabricated consistent receipt from supplying proof.

| Capture records / run | Required refs / run | Exact expected refs over 5 runs | Read-only validator ms p50/p95 | Validator + SQLite WAL FULL durable commit ms p50/p95 |
|---:|---:|---:|---:|---:|
| 1 | 1 | 5/5 | 0.123 / 0.177 | 0.158 / 0.179 |
| 10 | 5 | 25/25 | 0.288 / 0.471 | 0.296 / 0.416 |
| 20 | 5 | 25/25 | 0.304 / 0.483 | 0.405 / 1.015 |
| 100 | 29 | 145/145 | 1.283 / 1.432 | 1.471 / 2.230 |
| 600 | 179 | 895/895 | 8.409 / 27.386 | 9.151 / 15.000 |
| 1000 | 299 | 1495/1495 | 12.667 / 14.602 | 13.978 / 14.233 |

[Raw results](results.json), [CSV](BENCHMARK.csv): actual wall measurements, nearest rank p95 at five runs (max), not physical latency. Test setup, fixture generation/remote observation, file ingest, RAW→JPEG, actual LTE and report submission excluded. Workload n=600/1000 has 179/299 required uploads under mock category rules; denominator is captured vs required separately, not assuming all frames publish. Baseline read-only vs durable run measures scope/overhead only; no comparable old full workflow, real human minutes null. No world-best or zero-human-minute claim. Real pilot/actual portal mapping remain HOLD.

## What fails closed / limitations
- Trust anchors: strict authoritative roster SHA/revision, separately loaded trusted capture/selection snapshot and selected source→original link, expected per-frame recipe, independently accepted master proof, separately verified private destination and provider readback. Mock status always true. Untrusted client must never supply the authority parameters in production; actual integration requires server-side authenticated loader, approval, and role gate. This code does not prove actual source pixels, EXIF, ICC or person identity; current trust is fixture-only. Unknown/ambiguous source/time is HOLD.
- Required student 3/1, teacher and class group with explicit membership and orientation, absent/consent outcomes independently. Reject any unselected extra output; a real contract may require all approved frames via additional categories; not yet a StartupFoto contract. No external call capability; explicit independent owner approval still necessary for any future send. Preserve original sources and prior committed results. No raw deletion.
- Hold errors typed; no draft refs on any error. Local persistence stores latest candidate with roster revision and explicit authority, transactional WAL FULL. Source authority is trusted separately at the time of prepare; actual production multi-process competing selection/policy updates require synchronized authoritative snapshot/CAS across stores and independent approval, not merely this local draft. No crash after actual external side effect, because no external side effect exists.
- Developer fixtures store no real media. Do not publish actual input, database, private path, secret, customer, or real report. Do not merge without review.
