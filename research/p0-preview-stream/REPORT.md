# REPORT — independent preview-stream scheduling, 2027-01-01
  
**Scoped technical result:** independent admission credits are the promising architecture. Common-credit priority alone is rejected for sustained overloaded 100-shot previews. Physical camera/USB/Android/real-link quality and latency remain HOLD. The initial split-credit 100-shot case was one run; a second same-condition repetition now supports local repeatability (see final section). Both were sequential after the matched FIFO/shared-priority AB/BA arms, not randomized against them. No optimized whole transfer claim.

## Environment and test design

AMD EPYC 9V74, Linux 6.18.64 x86_64/glibc 2.41, CPython 3.12.16, Pillow 13.0.0. One allowed core 6, nice 15; other UNIT workloads could share the host, load sampled in receipts, no reservation claim. Local loopback HTTP requests, same 64KiB chunks, real files/SQLite WAL FULL/verification, software-paced link 4 MiB/s. This is **link emulation**, not a physical Sony USB/Wi-Fi measurement. 200ms nominal synthetic capture interval; source files exist and remain durable. The deliberate stress master is synthetic noise JPEG 1280×853 Q92 4:4:4; preview 512px long side Q85 4:4:4. 100 distinct captures generated once per benchmark, 200 distinct encoded representations, source-manifest files were byte-identical across both suites.
  
- 100-frame byte volume: 219,098,886 master +16,482,495 preview =235,581,381 bytes. The software pacing lower bound alone is 56.17s at 4 MiB/s (not measured throughput); requests and decode/storage/receipt overhead raise wall to about 66–69s. Same content for every matched arm; no suppressed masters.
- FIFO and shared-priority: same max32 active frames +32 ingress events, same chunk/link, same fixture order, two repetitions AB then BA for each n=1/10/20/100. One AB check at 16 MiB/s/20. Independent-credit: initial one run each n20/100 at same 4 MiB/s, plus one later same-condition n100 repeat; active preview cap8 and ingress cap8, separate master-active cap128. Master debt beyond cap stops admission, not silent frame drop.
- "Shot→preview" = actual synthetic producer timestamp to durable complete/decode receipt; not displayed tablet/UI. Each frame output is read and fully decoded to verify SHA, dimensions and RGB digest before receipt. Last→all preview and last→all objects are relative to the actual last synthetic shot; admission pressure can delay the producer itself. Total wall from arm start to every completed object; additional independent proof readback separately (see raw JSON). Input preparation and final audit are outside capture wall. Percentiles nearest-rank, per arm. 10/20/100 are prefixes of same 100 unique fixture frames, not independently distributed sessions. Master and preview byte/pixel parity is within each representation; no claim of identical master vs smaller preview visuals.
  
## Actual results

Times p50/p95/last→all in milliseconds; wall seconds. All arms matched encoded/pixel checks against fixed source manifest.

| n | rate MiB/s | rep | schedule | preview p50 | preview p95 | last→all previews | last→all objects | wall s | admission p95 | queue peak | producer blocks |
|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
|1|4|0|fifo|663.88|663.88|663.88|663.88|0.70|2.61|1|0|
|1|4|0|priority|49.75|49.75|49.75|642.43|0.65|0.68|1|0|
|1|4|1|priority|50.64|50.64|50.64|678.73|0.69|1.02|1|0|
|1|4|1|fifo|637.03|637.03|637.03|637.03|0.65|0.75|1|0|
|10|4|0|fifo|2466.09|4753.81|4753.81|4753.81|6.55|35.04|8|0|
|10|4|0|priority|62.71|94.47|65.51|4802.76|6.60|42.02|8|0|
|10|4|1|priority|60.25|76.84|65.43|4776.14|6.58|26.83|8|0|
|10|4|1|fifo|2575.21|4843.43|4843.43|4843.43|6.64|17.04|8|0|
|20|4|0|fifo|4875.48|9244.43|9720.72|9720.72|13.52|37.54|15|0|
|20|4|0|priority|61.49|90.28|62.51|9770.67|13.57|17.15|16|0|
|20|4|1|priority|60.92|75.34|68.13|9444.13|13.24|16.06|16|0|
|20|4|1|fifo|4859.38|9117.49|9580.93|9580.93|13.38|15.27|15|0|
|100|4|0|fifo|23437.57|42790.57|42845.14|42845.14|66.26|21641.01|64|10|
|100|4|0|priority|3592.77|21885.42|21838.60|41120.28|65.86|21824.38|64|12|
|100|4|1|priority|3618.22|21872.58|21859.16|41486.75|66.05|21821.00|64|12|
|100|4|1|fifo|23902.62|43671.11|43747.03|43747.03|67.22|22299.89|64|10|
|20|16|0|fifo|421.72|688.51|706.59|706.59|4.51|31.27|4|0|
|20|16|0|priority|24.53|51.46|21.92|870.73|4.67|31.66|4|0|
|20|4|0|separate-credit-priority|58.40|89.32|58.31|9946.99|13.75|16.32|16|0|
|100|4|0|separate-credit-priority|58.90|71.96|63.65|48839.55|68.64|17.39|77|0|

At 100, common shared credits saturate at 64 total occupancy: FIFO p95 42.79/43.67s, shared priority still 21.89/21.87s, both fail 2s/3s preview targets. Shared priority worked in 10/20-shot arms but allowed master debt to block preview admission at 100. True split credit 100-shot candidate: **58.90ms p50, 71.96ms p95; 63.65ms last→all previews**. Admission p95 17.39ms, capture span 19.787s at nominal 200ms; no producer blocks. Master debt peak77/128, preview occupancy peak1, master request max observed gap202.88ms, first master request p95 45.877s and master receipt p95 46.491s. Last→all objects48.840s, overall wall68.640s vs FIFO 66.258/67.218s or shared priority65.859/66.045s. This makes master completion slower, not faster. Keep masters durable and retained until verified arrival; show transfer status. 100-shot split effective byte throughput ~3.43 MB/s, not 4 MiB/s physical throughput. Peak sampled arm RSS 33,536 KiB (split) vs 36,392–37,072 KiB (100 common), process lifetime peaks 52,040/53,044 KiB including preparation. Do not infer hardware efficiency from these small co-loaded synthetic figures.
  
20-shot split p95 89.32ms, last→all preview58.31ms, wall13.747s, preview peak1/master peak16, master first-request p95 8.941s, request gap max129.81ms. At low congestion (16 MiB/s) the original FIFO 20 case already passes preview target (689ms p95, 707ms last); common priority is 51ms/22ms but total wall4.671 vs4.508s. Thus prioritization is latency optimization, not more bandwidth. The first 100 split run was independently repeated (see below). Repeat on target hardware before promotion.
  
## Integrity and stability

The initial two suites produced **20 arms / 684 frame observations / 1368 object receipts** (200 distinct representation SHA across arms; repeats not new files). [Audit](audit-all.json) independently recomputed expected proof digests from manifest/record IDs and source-pixel digests and matched every group, all object counts complete, no missing ledger objects. Duplicate rows excluded by unique DB keys; ordinary benchmark has no injected duplicate attempts. Cross-session exact scope and conflicting duplicate separately tested, not frontend UI. 10/10 fault tests: wrong MAC/unbound, wrong generation and late prior session, expected binding conflict, conflicting duplicate, truncated/out-of-order chunk, corrupted hash HOLD without completion, partial restart, rename-before-ledger recovery, actual interrupted HTTP response and retry, and explicit separate-credit overrun (6 synthetic shots at 2ms nominal; 5 producer blocks; master peak2/2, preview peak2 =1 active+1 ingress; 12/12 objects). Logs at [regression](regression.txt), [wire](wire-regression.txt), [credit](credit-regression.txt). No real camera disconnect, power-loss hardware, media faults or gallery authorization tested. Local concurrent writer/host failure and encryption/auth integration are production HOLD.
  
## Decision and next physical gate

- **GO for architecture investigation/integration behind P0 test adapter, not release:** place lightweight postview/companion JPEG on its own bounded interactive credit queue, reserve master spool by bytes and enforce a hard storage budget; schedule priority at chunk boundaries on a shared link, not separate radios or two competing unbounded streams. Source identity explicitly bound to session+connection-generation, and exact selected-preview-to-original mapping must be proven by actual transport. Preserve originals, no deleting camera files, no external upload.
- **HOLD camera priority strategy:** real 10–20-shot sessions and 100-shot multi-session stress, physical shutter vs remote postview, direct USB host/MTP/PC Remote or PC bridge; record actual preview size, source correlation, retention, shot→render and final→visible, battery/heat, first request/decode timings and physically bounded master debt. Avoid automatic bulk master transfer blocking the tablet. Real source and preview fidelity, orientation/ICC/EXIF, exposure adjustment and school privacy are independent P0 gates. If hardware cannot interleave data on its camera connection, use authorized PC/SD host spool and independently schedule the local tablet link.
- **No claim:** universal camera support, background GPU performance, native ETA, physical wireless bandwidth, 5fps Sony throughput, Yandex, speed world record, artistic quality or safe real-school deployment. This comparator does not contain the main P0 camera control, gallery or upload app.
  
See [SOURCES](SOURCES.md), [README](README.md), [full measured results](results.json), [separate credit](results-separate.json), [CSV](benchmarks.csv), [separate CSV](benchmarks-separate.csv), source-manifest and executable tests. Source code pinned by local SHA256: bridge_lab.py 222f6499d31b8dcb9a3f73b98215086367ed3235ed61504ecf95a287b7d7c5c0; bridge_separate.py 347edf0006b40c7d4ebdef24ee3ac50f4e390765f202c2fcfb33fab752bedf7a.

## Replication checkpoint — second independent-credit 100-shot invocation

Same exact source manifest (independent byte comparison), code, 100-file cohort, pacing 4 MiB/s, 200ms nominal cadence, core6/nice15, no overlapping own benchmark. Another process invocation (its local script rep field is 0 again; file is explicitly the second invocation). Host co-load changed: first 0.74/0.56/0.29 vs repeat0.20/0.41/0.27 sampled loads. No fresh paired baseline at this later time, no native hardware claim.

| metric | split initial | split repeat |
|---|---:|---:|
| preview p50 ms |58.90|59.88|
| preview p95 ms |71.96|69.79|
| last→all previews ms |63.65|65.58|
| last→all objects s |48.840|46.796|
| total wall s |68.640|66.597|
| capture span s |19.787|19.786|
| first preview request→receipt p95 ms |54.829|55.382|
| admission p95 ms |17.39|19.40|
| producer blocks |0|0|
| preview peak |1|1|
| master debt peak /128 |77|76|
| max observed gap between master requests ms |202.88|113.48|
| master first-request p95 s |45.877|44.076|
| master complete p95 s |46.491|44.700|
| peak sampled RSS KiB |33536|36476|
| completed objects exact proof |200/200|200/200|

Total actual lab evidence is now **21 arms, 784 frame observations, 1568 object receipts** (200 unique representation SHA). [Repeat raw receipts](results-separate-repeat.json) · [repeat CSV](benchmarks-separate-repeat.csv) · [full independent audit](audit-replicated.json). Both split-credit runs pass the synthetic preview budgets with zero producer blocks, while master total wall stays comparable/worse rather than truly faster. The original 20-arm evidence, [report](https://github.com/u001stm/unit.camera/blob/874249ff7f149464ddd706a8e45d7776d6797291/research/p0-preview-stream/REPORT.md) and raw measurement files remain immutable. Recommend split admission as the winner **within this specific modeled scheduling test**, not a proven A7RII/Wi-Fi/USB/tablet product winner. Actual physical and authorized image tests HOLD.
