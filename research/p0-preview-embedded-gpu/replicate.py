"""Interleaved 100 proxy calls per arm, five distinct Sony files repeated, no camera I/O."""
from preview_lab import *
import csv
def main(root):
    original=json.loads((root/'results.json').read_text())
    manifest=json.loads((root/'manifest.json').read_text())
    eligible=[(r,root/'input'/r['name']) for r in manifest if (root/'input'/r['name']).exists()]
    require(len(eligible)==5,'EXPECTED_FROZEN_COHORT')
    for r,p in eligible:require(file_sha(p)==r['sha256'],'SOURCE_SHA')
    expected={m['source_sha']:m['pixels_sha'] for m in original['measurements'] if m['method']=='bounded' and 'error' not in m}
    arms=['bounded','read_all','libraw_thumbnail']
    records=[]
    for i in range(100):
        r,p=eligible[i%len(eligible)]
        # Rotate ordering deterministically; each method occupies each position ~1/3.
        for j,m in enumerate(arms[i%3:]+arms[:i%3]):
            _,meta,ms=timing(m,p)
            require(meta['pixels_sha']==expected[r['sha256']],'PIXEL_PARITY')
            records.append(dict(frame=i,position=j,method=m,camera=r['camera'],sha=r['sha256'],wall_ms=ms,pixel_sha=meta['pixels_sha'],logical_bytes=meta['logical_file_bytes'],exact=True))
    for r,p in eligible:require(file_sha(p)==r['sha256'],'SOURCE_CHANGED')
    result={'scope':'Warm interleaved matched per-frame CPU proxy replication, 100 calls per arm on 5 repeated public sources, no capture/transport; not cold-cache','n_unique':5,'cpu_affinity':sorted(os.sched_getaffinity(0)),
            'records':records,'arms':{m:stats([r['wall_ms'] for r in records if r['method']==m]) for m in arms},'exact':sum(r['exact'] for r in records),'errors':0}
    (root/'replication.json').write_text(json.dumps(result,indent=2)+'\n')
    with (root/'replication.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
    print(json.dumps(result['arms']),flush=True)
if __name__=='__main__': main(Path(sys.argv[1]))
