# UNIT.CAMERA P0 — independent local preview-stream lab

This branch is an independent comparison, not the Sony driver, student gallery, Yandex integration or a production network service. The authoritative P0 requirements are pinned at [7be3aff4](https://github.com/u001stm/unit.camera/blob/7be3aff4d6d3e2ee0cd84fcd19b9bd8d1f6fbbb4/PRO-HANDOFF-SCHOOL-TABLET-P0-20270101.md).

## Run

Python 3.12.16; Pillow 13.0.0; stdlib HTTP/SQLite/hashlib. No external internet, camera, real student image, credentials, cloud or driver. Run in a disposable directory, with available local space ≥1 GiB. Commands from this folder:

```sh
nice -n 15 taskset -c 6 python bridge_lab.py --test
nice -n 15 taskset -c 6 python test_wire_faults.py
nice -n 15 taskset -c 6 python bridge_lab.py --out evidence
nice -n 15 taskset -c 6 python bridge_separate.py --out separate-evidence
```

Choose an available CPU when core 6 is absent. Benchmark script cleans only its own disposable child directories after each recorded arm. Gate reports use data in evidence; do not apply cleanup to a production spool. Separate run is deliberately after first benchmark. Both scripts generate deterministic distinct non-person noise/text JPEG frames: 1280×853 master, downscaled 512px long-side preview. Fixture pair intentionally differs in resolution and compression; each is pinned by SHA, size, dimensions, decoded RGB digest. Neither is a RAW or a real camera. Generated files and transient keys remain local. Source manifest records hashes only. No EXIF/ICC/photo quality or exposure correctness claims from this narrower scheduling test.

One real loopback HTTP server, HMAC request authentication bound to exact path, one worker requests at most 64KiB at a time, single common software-paced 4 MiB/s budget, 200ms capture cadence, explicit bounded work credits and durable receiver SQLite WAL/FULL + atomic own-output rename + SHA + PIL full JPEG pixel verification. Rate limit is synthetic; actual CPU/filesystem/network stack work is measured on shared cloud Linux. Low-congestion discriminator is 16 MiB/s at 20 shots. FIFO sends each master's chunks before that frame's preview. Shared-credit priority sends any admitted upcoming preview before master chunks, keeping the same byte workload and common cap; additional separate-credit arm limits pending previews independently, with a separate 128-frame master cap and 8 preview credits. Source fixtures are already durable; no physical hardware shutter, browser render or Android decode. A visible-ready receipt means a JPEG has arrived complete, been decoded, checked and committed; it does not assert screen pixels have rendered. Actual terminal wall includes work up to durable receipt of all objects; independent proof readback is reported separately. Generation/setup and post-verification are not all charged to capture latency.

## Fault gates

Tests use isolated generated data: HTTP MAC rejection, unbound/wrong generation, explicit session scopes, out-of-order/truncated packet, conflicting duplicate, duplicate acknowledgement without second receipt, corrupt SHA/decode HOLD, partial restart, rename-before-ledger receipt recovery, manifest binding conflict, actual partial HTTP wire response and exact retry. Do not infer a complete Windows or Android crash-safety guarantee; sqlite/content receipts represent one local filesystem writer, no multi-client service. Partial files are never announced ready. A postcommit original change or permanent host disk failure is outside this fixture.

## Integrate only the architecture

P0 should own paired-device authorization and stable capture identity, with immutable session/generation assignment at shutter time. This fixture's session-prefixed routing key is not a claimed camera identifier. Do not rely on arrival, path/name or UI current pupil. Queue previews with their explicit source key; masters persist independently. Enforce independent preview vs master credits and a hard storage reserve, expose backpressure and fail closed. If one link cannot support multiplex/chunk or physical shutter events, use PC bridge with pre-existing approved local spool and no forced camera permissions. HMAC in loopback is insufficient for production mutual device authentication; production needs authenticated tenant-local session/device access, replay protection, encrypted transport where appropriate, no broad listener and revocation. Browser must fetch only its current pupil's authorized preview; not simply pass arbitrary session arguments like this fixture's internal verifier. Any selection or final report is outside this branch.
