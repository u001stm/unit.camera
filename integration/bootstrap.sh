#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p pins
while read -r sha path; do
 git -C .. cat-file -e "$sha^{commit}" 2>/dev/null || git -C .. fetch --no-tags origin "$sha"
 git -C .. archive "$sha" "$path" | tar -x -C pins
done < modules.lock
engine=26bf7d1ceb998a10b6316ae040dc29fe7687a238
if [ -n "${UNIT_RAW_ENGINE:-}" ]; then
 mkdir -p pins/engine
 while read -r digest file; do
   if [[ "$file" == pins/engine/* ]]; then cp "$UNIT_RAW_ENGINE/${file##*/}" "$file"; fi
 done < sources.sha256
elif [ ! -d pins/engine ]; then
 git init -q pins/engine
 git -C pins/engine fetch --depth 1 --no-tags https://github.com/u001stm/crcs.srt.git "$engine"
 git -C pins/engine checkout "$engine" -- fixture.py raw_contract.py unit_raw.lock.json unit_raw.py face_review.py srgb.py windows_exif1368.py windows_omp.py school_numeric.py school_correction.py unit_raw_shadow_recipe.py
fi
sha256sum -c sources.sha256
python -m pip install -r ../p0/requirements.lock -r pins/research/school-live-color/requirements.txt
python -m pip install --target pins/rawdeps --no-deps -r pins/research/school-live-master/requirements.lock
