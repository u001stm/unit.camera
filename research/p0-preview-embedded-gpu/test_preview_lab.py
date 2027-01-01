import io,struct,unittest
from PIL import Image
from preview_lab import *

def fake_jpeg(w=1200,h=800,orientation=None):
    im=Image.new('RGB',(w,h),(30,100,220))
    f=io.BytesIO(); kwargs={}
    if orientation is not None:
        ex=Image.Exif();ex[274]=orientation;kwargs['exif']=ex
    im.save(f,format='JPEG',quality=80,**kwargs)
    return f.getvalue()

def make_tiff(b=None,ori=1,off=256,length=None,nextifd=0,extra=()):
    if b is None:b=fake_jpeg()
    tags=[(259,3,1,6),(513,4,1,off),(514,4,1,len(b) if length is None else length)]
    if ori is not None:tags.append((274,3,1,ori))
    tags.extend(extra); tags.sort()
    t=b'II'+struct.pack('<HI',42,8)+struct.pack('<H',len(tags))+b''.join(struct.pack('<HHII',*v) for v in tags)+struct.pack('<I',nextifd)
    return t+b'\0'*max(0,off-len(t))+b

def rr(b):return Reader(io.BytesIO(b),len(b))

class TestPreview(unittest.TestCase):
    def test_parse_valid_and_exact(self):
        b=fake_jpeg();r=rr(make_tiff(b)); im,m=best_candidate(r)
        self.assertEqual(im.size,(1200,800));self.assertEqual(m['jpeg_sha'],sha(b))
        self.assertEqual(m['span_bytes'],len(b));self.assertLess(r.read,r.n)
    def test_small_thumbnail_rejected(self):
        with self.assertRaisesRegex(Hold,'NO_SUITABLE_PREVIEW'):best_candidate(rr(make_tiff(fake_jpeg(160,120))))
    def test_truncated_range_rejected(self):
        with self.assertRaisesRegex(Hold,'JPEG_BOUNDS'):best_candidate(rr(make_tiff(length=2**24)))
    def test_truncated_markers(self):
        with self.assertRaisesRegex(Hold,'NO_SUITABLE_PREVIEW'):best_candidate(rr(make_tiff(fake_jpeg()[:-2])))
    def test_malformed_payload(self):
        with self.assertRaisesRegex(Hold,'NO_SUITABLE_PREVIEW'):best_candidate(rr(make_tiff(b'\xff\xd8junk\xff\xd9')))
    def test_missing_orientation(self):
        with self.assertRaisesRegex(Hold,'ORIENTATION'):best_candidate(rr(make_tiff(ori=None)))
    def test_conflicting_orientation(self):
        with self.assertRaisesRegex(Hold,'JPEG_TIFF_ORIENTATION_CONFLICT'):best_candidate(rr(make_tiff(fake_jpeg(1200,800,3),ori=1)))
    def test_rotated_orientation(self):
        im,m=best_candidate(rr(make_tiff(fake_jpeg(1200,800,6),ori=6)));self.assertEqual(im.size,(800,1200));self.assertEqual(fit(im)[0].size,(800,1200))
    def test_duplicate_tag(self):
        with self.assertRaisesRegex(Hold,'DUPLICATE_TAG'):best_candidate(rr(make_tiff(extra=((274,3,1,1),))))
    def test_cycle(self):
        with self.assertRaisesRegex(Hold,'CYCLE'):best_candidate(rr(make_tiff(nextifd=8)))
    def test_invalid_tiff(self):
        with self.assertRaisesRegex(Hold,'ENDIAN'):best_candidate(rr(b'zz'+b'0'*30))
    def test_metadata_no_pair(self):
        b=make_tiff(extra=((513,4,2,8),))
        with self.assertRaises(Hold):best_candidate(rr(b))
    def test_bounded_does_not_read_extra_raw_payload(self):
        j=fake_jpeg();src=make_tiff(j)+b'0'*1_000_000;r=rr(src);best_candidate(r);self.assertLess(r.read,100_000)
    def test_fit_no_stretch(self):
        a=Image.new('RGB',(1616,1080));out,rect=fit(a);self.assertEqual(out.size,(1200,800));self.assertLessEqual(abs((rect[2]-rect[0])/(rect[3]-rect[1])-1616/1080),0.002)
if __name__=='__main__':unittest.main(verbosity=2)
