# UNIT Camera · P0 host candidate

Generated charts only. No production approval, child data, raw development, vendor USB capture, real upload or report submission. The existing tablet-mvp stays untouched. This sibling UI retains the opaque frame id and source_session_id contract, replaces the single-choice browser demo with session-scoped server authorization and 3+1 selections. Operator and student use separate surfaces.

## Run from p0 on a private host

Python 3.12.16, SQLite 3.55.0, Linux x86_64. In a clean virtual environment:

    python -m pip install -r requirements.lock
    python app.py

Use a new private working directory for local.db and optional inbox/. Keep the DB, WAL, local media and drafts outside any synced folder. Startup does not show old sessions or resume a shutter target. The synthetic roster consists of numbered mock rows 1..999. For a fresh demo type one line at a time in the operator terminal:

    new 1
    chart
    shoot
    shoot
    shoot
    shoot
    show 1
    new 2
    shoot

Open the full show URL privately in a modern Chromium tab. The number after show is the session index printed after new, distinct from the confirmed row number. Keep that tab with student 1 during capture of 2. Click three numbers, choose one star, save. Click a photo for detail. Then in terminal:

    list
    confirm 1
    draft 1
    show 2

Before confirmation use verify SESSION ID1 ID2 ID3 MAIN with IDs from list to change the choice. draft runs an asynchronous synthetic all-frames worker and writes a local draft-*.json after independent mock parity. No URLs to third parties. Stop with quit. A previous session can finish before confirm. Missing tickets block planning for review. Operator must verify row, source and preview link before giving the kiosk to the next student. show rotates the key, closing the old view on revalidation. Open new URL and check previous view cleared before handover. Fragment is removed from history, no credential in localStorage, service worker caches shell only. Never share terminal or browser profile, client debug tools or logs. A leaked active link grants access until rotation. Loopback only. For a connected test tablet use an authorized private tunnel to host 127.0.0.1:8765 with identical tablet loopback port, e.g. adb reverse tcp:8765 tcp:8765 on an already authorized lab device. No LAN wildcard listener. Offline requires the local host. No OS kiosk enforcement or hardware link tested.

### Interfaces

* app.shoot(store,sid,transport) creates Store.issue before capture. CaptureTransport.connect(True), capture() returning complete JPEG bytes and disconnect() are the common interface. For asynchronous delivery hold the exact (ticket, generation) and call Store.receive on completion. Never look up the latest row at delivery. Same-ticket replay is idempotent, collisions/unknown/restarted generation fail closed. No heuristic mapping. Incomplete tickets remain visible via tickets LEFT JOIN frames USING(id) WHERE sha IS NULL for operator investigation. No automatic reassignment. Reconnect via stop then consent again. Kiosk JSON GET /gallery and POST /gallery with ids array and main string require Authorization Bearer and POST same Origin. GET /<id> returns an authorized display copy. Never expose the SQLite file.
* Operator sony IP PORTS_CSV CONSENT only after physical pairing. Numeric private IP and explicitly agreed ports for description, service and JPEG required. Sends one SSDP M-SEARCH, only accepts that source. Returned URL validation, no proxy/DNS/redirect, bounded parser and reads. Sony.observe reads actual getEvent state, no physical-shutter assumption, remote trigger only on advertised API and IDLE. 40403 goes to awaitTakePicture, never repeats actTakePicture. Source proof is JPEG bytes for this ticket, no ARW correlation. Disconnect sets cancellation flag, bounded I/O completes before next RPC. Test unavailable API, conflicting mode, startRecMode requirement and real firmware behavior physically. Do not use on other networks.
* PC fallback via Imaging Edge Desktop USB or user-directed IEM export. Operator places only one authorized completed JPEG per decision in private inbox and verifies the correct prior capture externally. import SESSION filename.jpg SHA256 checks explicit current session, basename and independently supplied hash. No scanning. Does not automate vendor app. No real software/cable test. Reject uncertainty before import.
* [Embedded comparator](https://github.com/u001stm/unit.camera/blob/8e9cdf6185e749ab47183b471964161dce716f97/research/p0-preview-embedded-gpu/HANDOFF.md) is a candidate after durable RAW receipt. Project a verified manifest's ticket, generation, source_session_id, RAW hash and exact proxy hash. Require matches before receive(ticket,proxy_bytes), use kind pc-embedded, retain RAW hash as a separately verified original_id sidecar. Current event has original_id null. No inference from filename, proxy digest or times. Missing ICC implies no correction. This comparator is separate and its timing excludes camera transfer.
* event-v1.schema.json defines both projections. frames.event stores source_id=sha256 of the received JPEG, capture_id is a local immutable ticket independent of session, capture_time null if unknown, issued_ns and arrival_ns are process monotonic times. Names never enter student API. schema.sql is SQLite state. Store.issue freezes block and light JSON. core.profile is a host chart example with pinned generated sRGB, fixed diffuse white ROI, target 242, linear-domain exposure only. chart enables it on simulator. reset disables. Missing recipe, wrong light/profile or predicted clipping means no tonal adjustment, display still oriented, resized and re-encoded without EXIF, exact source preserved. Replace profile with calibrated provider and atomically set light and block under store.lock before issue. No WB, skin or real color claims.
* pipeline.Roster.open is mock only. Verify order, revision, consent and membership externally before substituting a real provider. Bind its immutable record to session ID. pipeline.plan(all_required=True) expands the three selections to all frames after confirmation and seal. Master.render(event) is the asynchronous boundary. Real integration must gate on independent RAW proof and pinned existing UNIT 5000px/Q100/444/ICC/capture EXIF validations, no upscale. SyntheticMaster generates different chart bytes. No retouch. No master approval inferred from preview.
* pipeline.PrivateProvider.stat and put_if_absent are the ULS/Yandex integration seam. pump rejects any provider other than MockDisk. Paths disk:/mock-unit/mock/<session>/<capture>.jpg, recipe is recipe_sha. Idempotency key SHA256 of UTF-8 compact JSON [source_sha,recipe_sha,output_sha,path]. Here source_sha is the synthetic JPEG input. In real master lane project the proven RAW digest separately before planning. Receipt bytes/remote_bytes are output/remote sizes. Outbox saved with choice in SQLite, recheck on retry or expired lease. MockDisk lives in process memory, preserved across Store restarts in tests. After complete host exit the mock remote is gone, parity fails closed on missing files. No live credentials or endpoints. Mock draft portrait only, no full StartupFoto mapping. Feed verified receipt set and frozen roster revision into independent contract validator before considering any separate authorized submission.

## QA and replay

    python -m unittest -v
    python pipeline.py
    python -m playwright install chromium --only-shell
    python kiosk_test.py
    python bench.py

Alternatively export CHROME pointing at a local headless Chromium. System Chromium launcher was broken and Playwright CDN returned 403. Measured with npm @sparticuz/chromium@149.0.0 in a separate tooling directory, npm install --ignore-scripts @sparticuz/chromium@149.0.0 then node --input-type=module -e "import c from '@sparticuz/chromium';console.log(await c.executablePath())" and export CHROME to that result. Use absolute dependency paths for subprocesses. No Internet needed after setup. tests.log includes 14 Python tests (2.460s), blocked-reader start plus ticket (0.179ms), real CLI browser handover and Kotlin checks. node test.js and node tablet-mvp/tests/model.test.cjs passed at repo root. demo.json is one 4+1 synthetic flow, machine time only. Human setup, selection, exceptions, postprocessing and authorization minutes unmeasured. Zero manual minutes remains a target.

measurements.json from code 529e4b301c1bbe84ee8400d5663dc5f8e192645c, saved at 48258294fd240fc49caaf885e6b00f735d8025e1. Later UI heartbeat/CLI and HTTP deadline hardening checked separately, no repeated performance run. 196.921s total. See measurements for CPU, OS, Chromium, Python peak RSS (browser excluded), individual byte counts, digests, samples, first shot on fresh store/page and remaining warm shots. Browser process reused. 1728×1152 charts 72,297–76,686 bytes, intentionally easy to compress. PC read versus loopback UDP discovery/HTTP Sony mock using same pregenerated bytes. Setup, pairing and camera write excluded. Jitter seeded 600–900ms target intervals, serialized through browser decode, scroll and two animation frames. Host issue through visible proxy, no physical display measurement. Nearest rank, milliseconds.

| N | PC visible p50/p95 | Sony mock visible p50/p95 | PC final p50/p95 | Sony mock final p50/p95 |
|---|---|---|---|---|
|1|254.07/254.07|240.99/240.99|254.07/254.07|240.99/240.99|
|10|244.07/258.36|243.27/258.71|239.77/239.77|256.58/256.58|
|20|229.82/246.64|232.53/259.73|129.98/129.98|129.75/129.75|
|100|229.59/253.87|230.77/268.24|229.81/251.46|146.82/236.14|

100 = five pupils ×20 with 15 queued jobs per lane. Final is last shot through all visible per pupil (one sample per short run, five for 100). No missing, duplicate or wrong-session frames in 262 deliveries. No normal retries. Transform p95 for 100 was 25.60/34.55 ms respectively, decoded output white patch 240–244 each channel. PC leads 100-shot per-frame p95, Sony mock leads final p95, no physical winner. Synthetic exposure test only. Initial high-contrast JPEG caused safe clipping no-op, adjusted chart to 444 and lower contrast and retained clipping negative. Initial Playwright string wait failed CSP, replaced by locators. No security policy relaxed.

### Android and remaining gates

    export JARS="$HOME/unit-kotlin-tools"
    bash android/fetch.sh
    bash android/check.sh
    cd android
    gradle assembleDebug

First two use pinned Maven artifacts and SHA manifest, host Kotlin 2.1.10 on Java 21.0.13.1 against Robolectric Android 14 classes. Last step requires Gradle 8.9, JDK 17, SDK platform 35 and Android build tools (Gradle/SDK absent here). No APK tested. UsbActivity gates USB host, single matching Sony, explicit permission and MTP 054c:09e7 still-image bulk endpoints. Manually enter known camera-owned JPEG handle. Reads thumbnail and object, syncs and verifies private copy, holds identity. No automatic link to gallery. PC Remote 054c:0a6b vendorCapture hard HOLD until approved NDK/libusb/libgphoto2 build supports gp_port_usb_set_sys_device(fd), independent durable host retention and real device verification.

Before release follow PRO-HANDOFF-SCHOOL-TABLET-P0-20270101.md physical checklist and [workplan](https://github.com/u001stm/unit.camera/blob/2c3e977a3d2fd3589745a3222888504d88dc38ba/SCHOOL-LIVE-END-TO-END-WORKPLAN-20270101.md). Record actual versions, RAW+JPEG retention, IEM physical vs remote, Wi-Fi postview vs USB and PC, OTG/thermal/sleep/reconnect and independent camera timings 1/10/20/100 on dummy subjects. Validate real quality and hardware separately. GPU, production RAW, LTE and portal validation outstanding. No firmware changes or school work.

Remote checkpoints from research 7be3aff4d6d3e2ee0cd84fcd19b9bd8d1f6fbbb4:

* a5002939dc352a129730e94bfbb6071464fa2206 local gallery and transactions
* 30a17258bbdf6efb7381a4446e9ba50ce495fc15 transport and bench
* ad36a842b4fb8bcad4781f11ccda072ed0d31e1d schema
* 529e4b301c1bbe84ee8400d5663dc5f8e192645c snapshots, Android shell
* f6e0c74eb9cf7425579c67cc7e5471c9ad64afe6 synthetic pipeline
* 48258294fd240fc49caaf885e6b00f735d8025e1 benchmark and QA
* 94a37de3b660bdb2c3d0a6bcba9130670bd49b5d handover, CLI draft and host checks
