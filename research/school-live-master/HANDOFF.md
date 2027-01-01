# UNIT.CAMERA / School Live — master adapter · 01.01.2027

Branch `feature/school-live-master-20270101`, base workplan `2c3e977a3d2fd3589745a3222888504d88dc38ba`. **GO for bounded local generated fixture integration; native A7RII 5000px, real calibrated quality and release HOLD.** No new converter, no live image/customer files, no upload or main changes. All originals preserved.

[Code](master.py) · [Manifest](manifest.schema.json) · [Local receipt](receipt.schema.json) · [README/reproduce/Jan4 native bridge](README.md) · [Full matched receipts](results.json) · [CSV](results.csv) · [Final regression](regression.txt)

## Actual measured runs

Existing RC3 engine commit [26bf7d1](https://github.com/u001stm/crcs.srt/tree/26bf7d1ceb998a10b6316ae040dc29fe7687a238), original 8/8 locked source hashes verified, NumPy2.6.0/Pillow13.0/rawpy0.28/LibRaw0.22.2/tifffile2026.12.12. Contract verify PASS after isolated exact NumPy installation, no system changes. CPU Linux EPYC9V74, Python3.12.16, 9 visible affinity CPUs, CPU quota not observed in this environment, one worker OMP1 nice15, other labs concurrent. Tiny generated Bayer DNG192×128 cohort sizes 3/10/20/100, 2 matched direct/queued then queued/direct repetitions; 100 unique source SHA total (cohorts share prefix), 266/266 exact JPEG SHA, decoded RGB SHA, ICC, capture EXIF, dimensions and bytes, 266/266 unchanged source rechecks. Baseline direct existing render+inspect+independent proof/source checks vs queued actual same render, source snapshot, stage/atomic output, readback and durable sqlite. Extra safety costs time; no acceleration claim. Ready count 266, local resume 266/266 reconciled, zero rerender. No output authorized for live delivery.

| n | Direct wall AB / BA (s) | Queue wall AB / BA (s) | Worker p95 AB / BA (ms) | Ready parity |
|---:|---:|---:|---:|---:|
| 3 | 0.02755 / 0.02286 | 0.03405 / 0.02986 | 11.25 / 8.80 | 6/6 |
| 10 | 0.07511 / 0.07008 | 0.08850 / 0.15855 | 7.79 / 18.05 | 20/20 |
| 20 | 0.16373 / 0.16295 | 0.18489 / 0.19264 | 8.41 / 9.40 | 40/40 |
| 100 | 0.73755 / 0.76426 | 0.93576 / 0.98619 | 8.79 / 10.44 | 200/200 |

Single-worker stage one input 0.02004s incl copy/existing render/inspect/independent proof/source revalidation vs direct 0.00814s, exact; not a completed pupil selection. 100 resume wall0.11733/0.09585s. 9,410,070 total bytes across repeated generated queue results; peak cumulative process RSS67,736KiB. No full resolution native latency, perceptual quality, GPU or human-time evidence.

Actual two previously downloaded exact public CC0 rawdb sources passed preflight source hash and original unchanged checks. Three synthetic companions continued READY. Canon20D3522×2348, 7,489,116B, typed ENGINE_OR_METADATA_HOLD (actual capture read `HOLD • ExifTool explicit path required`; cloud no ExifTool command, /usr/bin/perl uid65534, /tmp uid1000 mode0755, original trusted 13.68 contract cannot be bypassed). Sony A7RII7968×5320, 43,286,528B, typed MASTER_5000_SINGLE_ENCODE_HOLD (full-native engine larger than school policy, no second JPEG encode). Both actual source reads, not render passes; mock capture link only, no physical camera. Exact public source SHA, licensed URLs and outcomes in results.json.

## Reliability and versioned proof

Initial test logged 13/14; actual corrupt input threw LibRawIOError, normalized typed codec HOLD. 16/16 tested 1.294s at measured code commit `27ba425e09b0a03034f4ff74adb5d772a6bbfdba`. Final QA at `3c37a61f571579d7cc938b84cc819bbd90788ba9` adds Windows filename aliases and duplicate JSON keys: **18/18, 1.271s**. Actual subprocess exit77 after link before receipt, DB STAGED + no READY, restart independently reconciles without rerender, preserves other outcomes; source mutation after render, wrong proof binding, duplicate/cross-session, corrupt/unsupported/source SHA fail, immutable recipe/revision, explicit nonrequired exclusion, selected exactly 3/1 and all required group/teacher included. Final QA no new performance run, historical benchmark stays pinned. Timing code/report measured at `62d8b4c28e6e7f333536bc2f54e62d569de7c5c6` plus CSV. First benchmark ran tests but telemetry export failed missing cgroup path, exact stack trace retained; reran bounded small cohort to produce final result. [First regression fail](regression-first-fail.txt), [16-test measured contract](regression-v2.txt), [telemetry failure](bench-first-fail.txt). No private source payload in Git.

## Integration decision and remaining gate

Input binds CAMERA event + independently verified source original_id and RAW SHA, no preview SHA substitution/filename inference. Recipe SHA and contract revision frozen; local READY not remote VERIFIED. Retouch OFF (existing 50/50 counterfactual permanent-mark hazard). Output technical local proof and report draft only; quality remains HOLD_UNCALIBRATED and delivery_authorized false. Core integration and physical relation verification not executed by this isolated lane.

On Jan4 use already documented native [RT5.13 Sony 5000px one-encode historical path](https://github.com/u001stm/crcs.srt/blob/2751c3767a73fac2d924afdbd81492044be42d85/docs/research/native-school-sony-q100-parity-20261230.md) as a separate versioned adapter candidate: eight real compressed source images exact historical technical parity, 88.246→46.768s wall verified. Do not silently apply RC3 ICC contract to RTv4_sRGB or copy previous performance claim to new pipeline; bind approved profile/engine/capture metadata and one-encode geometry, independently verify actual native same-scope quality/comparison and worker resource guard. See README. ExifTool13.68 trusted native adapter must pass original trust/lock on approved host; no workaround or metadata fiction. Consented adult/reference/manual-light calibration legal scope separately, no children's private images. User workload zero manual postprocess minutes goal remains unmeasured.
