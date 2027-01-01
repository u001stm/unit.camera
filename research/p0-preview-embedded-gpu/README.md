# UNIT.CAMERA P0: embedded JPEG and GPU alternative experiment
Private branch research/p0-preview-embedded-gpu-20270101, base 7be3aff4d6d3e2ee0cd84fcd19b9bd8d1f6fbbb4. Main P0 implementation branch and independent UI work untouched. No camera, native Android, owner PC, firmware, real upload, production or school data. No media bytes committed.

## Actual scope
- Five SHA-pinned CC0 public Sony ARW from the prior RAW corpus, exact ILCE-7RM2 and 7RM3/7M2/7S/7; 149,117,440 B. Not five sessions/student images. First call for each of five files and four methods. Full AHD benchmark 5 renders (one per distinct input); never a 100-unique RAW claim.
- Initial block sequences: 1/10/20/100 calls per preview arm (1/5/5/5 distinct), all matched output. Warm-cache (hash preflight warmed files), one CPU affinity 0, OMP/BLAS1 nice15, Linux x86_64 AMD EPYC 9V74, Python 3.12.16, rawpy 0.28.0/LibRaw0.22.2, Pillow13.0.0, NumPy2.3.5; shared VM other workloads not controlled. Peak process RSS 611108 KiB includes full render; per-arm RSS unavailable. No isolated cold physical storage.
- Interleaved replication 100 each of three methods, five repeated identities, deterministic rotating order, per-frame SHA receipts in replication.json and CSV. p50 ordinary median, p95 nearest-rank, monotonic wall includes local read/parse/JPEG full decode/Lanczos/canvas/SHA. Full AHD camera-WB, no auto-bright, sRGB output. Canvas 1200×800 landscape, 800×1200 if oriented portrait; fit/letterbox, no stretch/crop. Different raw active rectangle reported. No per-frame correction/retouch, no render-to-device/lossy display re-encode/transfer/disk acquisition; pre/post full-file SHA audit outside timer. Audit separately measured 8.87–30.47ms per file. Logical reads reflect application bytes, not physical storage sectors or network; file buffered readahead and OS cache can differ.
- Accept only top-level classic TIFF IFD chain and JPEG tags 513/514 with Compression6, explicit TIFF orientation, validated bounds/limits, full JPEG decode, no upscale from too-small thumbnail. Narrow adapter, not generalized hostile-input decoder. Only approved immutable snapshot input after hash gate; no TOCTOU-proof lock for hostile writers. Do not seek camera using assumed random reads; physical API proof required. Source binding supplied by capture ledger; no capture ID or students guessed from JPEG.
 
## Reproduce
Use a new isolated directory/virtual environment with requirements.txt pinned; no installation on owner PC. Checked-in manifest is five exact prior-authorized public CC0 inputs. To manually obtain the files, review source URLs and rights afresh, place files under `input/` by SHA-named manifest name, and verify exact size/SHA. The executed downloader used urllib public HTTPS without credentials, 35 s timeout, 1 MiB chunks, cap at manifest size, exclusive-create and final count/SHA check; no download is required inside measured runner. Optional equivalent preparation (run in clean private test dir only after reviewing manifest):
```bash
mkdir -m 700 input
python -B - <<'PY'
import json,pathlib,hashlib,urllib.request
for row in json.load(open('manifest.json')):
 assert row['license']=='CC0 1.0' and row['url'].startswith('https://rawdb.dnglab.org/api/download/')
 p=pathlib.Path('input')/row['name']; h=hashlib.sha256(); n=0
 with urllib.request.urlopen(row['url'], timeout=35) as r,p.open('xb') as out:
  assert r.geturl().startswith('https://rawdb.dnglab.org/')
  while b:=r.read(1<<20):
   n+=len(b); assert n<=row['size']
   h.update(b);out.write(b)
 assert n==row['size'] and h.hexdigest()==row['sha256']
PY
```
Then on Linux, in the lab directory, with pinned dependencies in isolated Python:
```bash
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
CPU=$(python -B -c 'import os; print(min(os.sched_getaffinity(0)))')
nice -n 15 taskset -c "$CPU" python -B test_preview_lab.py
nice -n 15 taskset -c "$CPU" python -B -u preview_lab.py .
nice -n 15 taskset -c "$CPU" python -B -u identity_audit.py .
nice -n 15 taskset -c "$CPU" python -B -u replicate.py .
```
Preserve prior committed receipts; reproduce in new directory rather than overwrite published results. Do not transfer RAW/JPEG to Git or remote services. The local GPU probe is in GPU-HOLD.txt.

## Outcome
[HANDOFF](HANDOFF.md) · [benchmark-summary.csv](benchmark-summary.csv) · [results.json](results.json) · [replication.csv](replication.csv) · [identity-audit.json](identity-audit.json) · [FAILED-HYPOTHESES.md](FAILED-HYPOTHESES.md) · [sources](SOURCES.md).
