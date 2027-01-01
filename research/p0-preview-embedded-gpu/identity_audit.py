"""Independent metadata provenance. Report booleans, never expose GPS or personal images."""
from preview_lab import *
import tifffile
def audit(root):
    manifest=json.loads((root/'manifest.json').read_text())
    rows=[]
    for r in manifest:
        p=root/'input'/r['name'];require(file_sha(p)==r['sha256'],'SOURCE_SHA')
        with tifffile.TiffFile(p) as t:
            pg=t.pages[0];tags=pg.tags
            model=str(tags[272].value);orientation=int(tags[274].value)
            exif=tags[34665].value if 34665 in tags else {}
            # Tifffile returns dict for parsed EXIF. No timestamps or GPS are recorded.
            date_present=isinstance(exif,dict) and bool(exif.get('DateTimeOriginal'))
        with p.open('rb') as f:
            rd=Reader(f,p.stat().st_size)
            _,m=best_candidate(rd)
            b=rd.exact(m['offset'],m['span_bytes'])
        def exif_fields(b):
            with Image.open(io.BytesIO(b)) as im:
                ex=im.getexif(); nested=ex.get_ifd(34665)
                return {'model':ex.get(272),'orientation':ex.get(274),'capture_date_present':bool(ex.get(36867) or nested.get(36867)),'icc':bool(im.info.get('icc_profile'))}
        with rawpy.imread(str(p)) as raw:th=raw.extract_thumb()
        direct=exif_fields(b); wrapped=exif_fields(th.data)
        rows.append(dict(sha=r['sha256'],camera=r['camera'],tiff_model=model,tiff_model_match=r['camera']=='Sony '+model,tiff_orientation=orientation,tiff_capture_date_present=date_present,direct=direct,libraw_wrapped=wrapped))
    require(all(file_sha(root/'input'/r['name'])==r['sha256'] for r in manifest),'SOURCE_CHANGED')
    (root/'identity-audit.json').write_text(json.dumps(rows,indent=2)+'\n');print(json.dumps(rows),flush=True)
if __name__=='__main__':audit(Path(sys.argv[1]))
