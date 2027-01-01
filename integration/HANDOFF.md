# School Live integrated fixture · mock only

Based on accepted UNIT.CAMERA [7f698ad](https://github.com/u001stm/unit.camera/tree/7f698ad790c2f7cec15d1770e9c37947dadaf766/p0). Only integration/ added. The saved [run](result.json) is from c61b782a4f6ad3a873195841fc16b6ae4a6d1469. Replay now writes to ignored replay.json and invokes a separate standard-library audit.

## Entry points

From the Git checkout root, offline inspection of the archived evidence requires only Python:

    python integration/audit.py

Full replay after setup:

    bash integration/run.sh

One-time setup with Python 3.12.16 on Linux x86_64, git origin pointing to unit.camera, in a new private worktree:

    python -m venv .venv
    source .venv/bin/activate
    export UNIT_RAW_ENGINE=/absolute/path/to/approved/crcs.srt-checkout
    bash integration/bootstrap.sh
    python -m playwright install chromium --only-shell

Use the authorized [RC3 checkout](https://github.com/u001stm/crcs.srt/tree/26bf7d1ceb998a10b6316ae040dc29fe7687a238) at the exact pin. Bootstrap copies only allowlisted modules to ignored pins/engine, or attempts the pinned Git checkout if the variable is unset. Anonymous Git access to crcs.srt was unavailable. The run used an existing local authorized source set, matching the engine hashes and fixture.py Git blob cfe253f9afff6366869e2dddd3d914bc66b9b1ba. Bootstrap uses git archive from the exact four commits in modules.lock and verifies sources.sha256. Never transfer restricted engine sources to a public repository. Install dependencies only into a disposable virtual environment. Measured host already had P0 dependencies and color NumPy 2.3.5. RC3 runs in an isolated interpreter subprocess with pins/rawdeps first, NumPy 2.6.0, rawpy 0.28.0, tifffile 2026.12.12 and Pillow 13.0.0. Original engine lock verify executes before generation and conversion. Full clean online bootstrap not tested. If already provisioned, set CHROME to an approved Chromium executable instead of the Playwright install. This host used the headless 149.0.7827.0 binary described in ../p0/HANDOFF.md. Only loopback sockets during replay, generated payloads in a temporary directory.

## Exact adapters

* [Color](https://github.com/u001stm/unit.camera/tree/81603ccd087b2fb938dc5c475432cdd5ab5446b1/research/school-live-color) · core.Store.issue freezes the session/generation/monotonic time. A trusted SQLite pair row records the preview digest, independently generated original and sealed light ticket before receive. Fixed L1 reference chart 999, frames 1000–1003. capture_preview checks ticket and material witness, project_correction keeps source identity. P0 first makes its own display copy, then this adapter installs the verified color output before issuing the student key. Two decodes are possible. A live concurrent ingest would require a single atomic display publication boundary. No preview corrections applied to RAW.
* Kiosk serves real local P0 gallery in Chromium. Verify decoded blob hashes against SQLite and click indexes 0,2,3 with index 2 main. Confirm and seal, check transactional selection jobs and snapshot authority from the DB. Mock roster is one present student with portrait category allowing any orientation and one absent. These chart fixtures do not establish vertical portrait, teacher or group support. Each preview and DNG is an explicitly assigned synthetic pair, not the same scene or camera file. Timestamp 2026-12-29T11:30:00+03:00 from the DNG generator specification checked against actual output EXIF. No inference from arrival.
* [Master](https://github.com/u001stm/unit.camera/tree/bb2586ad10bab4709ab013e8597f003de621a2f4/research/school-live-master) · exact RC3 generated DSC_0001–4.DNG via fixture.make, Queue.run on all four required frames. Each source and output, decoded pixels, ICC, EXIF, byte count, recipe and dimensions must match independent previous approved technical oracle from pinned master/results.json first n=10 cohort. Outbox reopens the final JPEG and verifies it independently. Q100, 444, original 192×128. Original master proofs preserved with HOLD_UNCALIBRATED, OFF_UNQUALIFIED and delivery_authorized=false. Only the explicitly synthetic byte-parity scope projects fixture-exact and quality_state VERIFIED to the mock gate. No real visual judgment or delivery authority is conferred.
* [LTE](https://github.com/u001stm/unit.camera/tree/2e6aab8f2f0c9560447c77ff9d917371e0eab4f0/research/school-live-lte-outbox) · delivery contract selects three, fourth rendered locally only. Stable compact tuple key, private mock root disk:/mock-unit/fixture-order/. Actual localhost HTTP PUT, lose one response after commit, SQLite close/reopen, 60s virtual retry advance, full original GET and independent DB blob hash readback. Three PUTs, three exact independent objects (107183 bytes), zero retransmits. No real Yandex calls.
* [Report](https://github.com/u001stm/unit.camera/tree/6bc923993c5de20819feadaed7f6bc81849865fe/p0-report) · Store.prepare uses mock roster revision, frozen source + selection authority, recipe plan and independently observed remote truth. Missing revision NO_AUTHORITY. Six mismatches (session, recipe, destination, receipt hash, quality, remote bytes digest) return HOLD and no draft refs. Color rejects foreign session and changed light. Positive draft 3/3 cells, one main, one absent, no exceptions, submit and deletion forbidden. No third-party portal or production authorization.
* [Optional separate preview bridge](https://github.com/u001stm/unit.camera/commit/cf18ee4c7df25f7007be9f7c6affb6fc02118cb8) and [comparison](https://github.com/u001stm/unit.camera/commit/8022f8b420f526ef44ab4800ddd6caa64d2f177c) remain outside this local integration. No new 100-frame load run.

## Measured evidence and limits

Archived wall 3533.856 ms including Chromium, subprocess starts, teardown and negative tests. DNG generation 365.491 ms, JPEG generation + color + store 899.931 ms, kiosk including shutdown 1041.260 ms (automated choice 166.654 ms included), RC3 subprocess 516.151 ms, verification + fault/reopen + readback 105.886 ms, report + negatives 3.054 ms. Unattributed wall includes startup and cleanup. Separate run.sh replay with audit 3427.711 ms. No percentiles from this tiny sample. Four corrected chart candidates, white B 95.294%, p95 channel spread 2, high clipping 0, max absolute EV residual 0.011563 or less, witness ΔE00 1.151 or less. Not calibrated skin or camera quality.

Initial browser assertion counted both HTTP fetches and browser blob responses. Playwright exposed empty fetch bodies for this path. The check now uses exactly the four decoded display blob responses and compares all four byte hashes. Full DNG/preview bytes and transient credentials excluded from Git. Audit reads stored evidence and cannot replace a replay or independently authenticate a live roster.

Real A7R II, Android APK and camera transfer, 5000px qualified single encode, physical retention, actual LTE, retouch acceptance and human minutes remain HOLD. Production, client data, external submit, deletion and automatic approval stay disabled.
