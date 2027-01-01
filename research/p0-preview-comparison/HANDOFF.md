# UNIT.CAMERA — P0 alternatives benchmark · 2027-01-01 16:22 MSK

Official owner base: [P0 implementation](https://github.com/u001stm/unit.camera/blob/7be3aff4d6d3e2ee0cd84fcd19b9bd8d1f6fbbb4/PRO-HANDOFF-SCHOOL-TABLET-P0-20270101.md). This is a practical comparator, not a second product, research overview or deployment.

Owner addendum, verbatim:
> Дополнение для Pro: проработай самые интересные гипотезы, а не только стандартный Wi-Fi Sony. Сравни прямой USB-OTG, Remote API с postview, извлечение JPEG из RAW, поток через локальный мост, отдельный канал превью и фоновый GPU-конвейер. Исследуй решения спортивной и студийной съёмки, киноиндустрии и медицинской визуализации. Для каждого варианта нужны реальные замеры скорости, качества и стабильности. Выбери победителя по результатам тестов, а не по описанию технологии.

Three ongoing independent work packages, no conflicting branch writes:
- Main implementation: feature/school-tablet-p0-pro, actual local end-to-end adapter/galley/simulator/security/recovery. Physical Sony/Android USB/Wi-Fi HOLD until real devices.
- Embedded preview + CPU/GPU: research/p0-preview-embedded-gpu-20270101: permitted public RAW/exact embedded source, decode/transform/I/O and quality tradeoffs; GPU actual availability only.
- Bridge + separate priority preview lane: research/p0-preview-stream-20270101: matched local loopback queue + bounded concurrency, fault/recovery, exact content and session gates; cross-industry concrete mechanisms.

## Comparability contract
Direct hardware latency and stability require the actual camera/tablet/connection; local API mock and loopback measure software overhead only. No estimates presented as real hardware throughput. Distinguish physical shutter, remote shutter, standalone postview dimensions/quality and RAW embedded preview; full rendered master never replaced with preview. Output match includes aspect/orientation/ICC/provenance/capture-to-session binding, source byte integrity, exact/appropriate quality metric, unchanged source, and no cross-child leakage. Report actual input count, distinct source SHA, repeat count, timing boundary, p50/p95, final-to-all, bytes, memory and resource conditions. No architecture “winner” where comparable quality/stability not measured. If concurrent load or different corpora prevent a direct speed ranking, present scoped candidates and exact physical decision experiment. No camera firmware, client/child photos, unapproved provider calls, production or main changes.

Status: IN_PROGRESS; no experiment results or hardware claims yet. Exact commits and quantitative outcomes will be appended after verified remote readback.

## Measured embedded-preview result
[Exact handoff](https://github.com/u001stm/unit.camera/blob/8e9cdf6185e749ab47183b471964161dce716f97/research/p0-preview-embedded-gpu/HANDOFF.md) · [parent independent receipt calculation](EMBEDDED-PARENT-READBACK.json). 5 distinct CC0 Sony RAW incl exact A7R II; 393/393 block outputs +300/300 interleaved repeated exact proxy pixels, 14/14 regressions. A7RII 43,286,528-byte RAW has 1616×1080 (1.745MP) embedded JPEG564,782 B; bounded logical read576,196 B, 75.125× fewer bytes than whole read; **not actual camera wire reduction**. 100 repeated on same five sources interleaved p50/p95 bounded42.078/47.307ms, read-all50.573/70.094ms, LibRaw thumbnail42.246/49.316ms; all 100 trial triplets have exact same pixel hashes. Bounded vs LibRaw near tie; prefer proven LibRaw preview path for broad formats after gate, bounded seek candidate for controlled Sony TIFF. Full AHD first A7R II4390.93ms vs proxy59.56ms but MAE RGB8≈57, not same-quality acceleration; neither ICC nor capture date in direct JPEG; do not substitute for master or apply untrusted color. Repeated local warm CPU only; physical transport, 100 distinct and GPU HOLD. A genuine postview avoids full RAW render on selection critical path only when supported camera/API identity proven. Bridge comparison pending.

## Measured local bridge / separate preview admission winner
[Exact handoff](https://github.com/u001stm/unit.camera/blob/cf18ee4c7df25f7007be9f7c6affb6fc02118cb8/research/p0-preview-stream/HANDOFF.md) · [full report](https://github.com/u001stm/unit.camera/blob/cf18ee4c7df25f7007be9f7c6affb6fc02118cb8/research/p0-preview-stream/REPORT.md) · [parent independent raw receipt check](BRIDGE-PARENT-READBACK.json). 21 actual loopback paced arms/784 frame observations/1568 exact object receipts, 100 distinct captured fixtures/200 distinct representation SHA, all literal source manifest associations and same group proof hash; 10/10 fault checks. 100 frames, 4MiB/s emulated shared link, 200ms cadence, 235,581,381 bytes incl preview16,482,495. Table p95 from actual synthetic producer event to local durable/decoded preview (not UI):

| mode | p95 repeat1/2 | last shot to all previews | total all bytes wall | producer blocks |
|---|---|---|---|---|
| FIFO shared credits |42.791/43.671s|42.845/43.747s|66.258/67.218s|10/10|
| Priority shared credits |21.885/21.873s|21.839/21.859s|65.859/66.045s|12/12|
| Independent bounded preview/master credits |71.964/69.790ms|63.652/65.582ms|68.640/66.597s|0/0|

**Winner for local congestion responsiveness**: independent admission credits, 8 active+8 ingress preview and128 master credits in bounded test, preemptible 64KiB chunk, master debt76–77; master p95 44.70–46.49s, whole delivery no faster. A second same-condition run confirms effect, not randomized against older baselines; shared host co-load and physical link distinct. Explicit overrun caused backpressure not loss. No actual Sony/USB/Wi-Fi/LTE/Android timing or 5fps Sony claim. Spool reserve by bytes needed for 600–1000 masters. Independent source binding before exposure, no actual raw deletion.

## Bounded recommendation / remaining comparison
1. Camera-generated verified JPEG postview/companion if physical test supports actual shutter and matches sufficient preview quality; PC fallback durable RAW→embedded without full master conversion. Embedded profile and metadata missing, keep proven origin/quality gate. USB-OTG native MTP existing objects only; vendor PTP and physical transfer HOLD. P0 core actual local browser/PC vs mock Sony p95 measured 254/268ms n100 (different corpus/boundary, not direct ranking).
2. Use **independent bounded preview admission and separate durable master backlog**; this is the actual bottleneck discovery, not a faster master transfer. Apply only after P0 integration and physical proof that camera/host can retain RAW independently; otherwise separate local tablet link after authorized host spool.
3. GPU available in neither current lab nor physical test, actual CUDA init fails; no winner. Actual camera, 100 unique real, supported RAW/5000 final, natural color/retouch and human minutes HOLD. Jan4 actual small controlled tests; selection UI and transfer must be measured end-to-end, not add incompatible p95s. All software work remains private candidate.

Status: BOUNDED LAB COMPLETE, native tests HOLD. Six-route scope not falsely marked physical PASS.
