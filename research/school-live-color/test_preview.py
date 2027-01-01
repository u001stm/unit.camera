import copy,unittest
from fixtures import *
class ColorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ref=gen(0);cls.cal=calibrate(cls.ref,ctx(cls.ref,0,ref=True))
        cls.a=gen(1);cls.c=ctx(cls.a,1,cal=cls.cal)
    def runp(self,data=None,c=None,cal=None,pin=None):
        return preview(self.a if data is None else data,self.c if c is None else c,self.cal if cal is None else cal,expected_calibration_sha256=self.cal["receipt_sha256"] if pin is None else pin)
    def held(self,data,c,reason=None):
        out,r=self.runp(data,c);self.assertEqual(out,data);self.assertEqual(r["status"],"UNCHANGED_HOLD")
        if reason:self.assertIn(reason,r["reasons"])
        self.assertFalse(r["can_release"]);self.assertIsNone(r["shadow_raw"]["controls"]["temperature_k"])
    def test_calibrated_positive_and_metadata(self):
        out,r=self.runp();self.assertEqual(r["status"],"PREVIEW_CORRECTED_CANDIDATE");self.assertNotEqual(out,self.a)
        self.assertEqual(decode(out)[1],decode(self.a)[1]);self.assertEqual(r["source_sha256"],sha(self.a));self.assertEqual(r["output_sha256"],sha(out))
        m=r["metrics"];self.assertTrue(90<=m["white_B"]<=99);self.assertLessEqual(m["white_spread_p95"],3);self.assertLessEqual(m["white_hi_clip"],.01);self.assertLessEqual(m["neutral_de00"],2);self.assertLessEqual(max(map(abs,m["residual_EV"].values())),.15)
        self.assertEqual(r["shadow_raw"]["status"],"HOLD");self.assertFalse(r["auto_apply_master"])
    def test_creative_and_authored(self):
        for mod in ({"intent":"CREATIVE_DARK"},{"authored_settings":True},{"same_light_verified":False},{"operator_confirmed_normal_light":False}):
            self.held(self.a,{**self.c,**mod})
    def test_swapped_reference(self):
        self.held(self.a,{**self.c,"reference_sha256":sha(b"other")},"REFERENCE_CONTEXT_SWAP")
    def test_source_hash_and_context(self):
        self.held(self.a,{**self.c,"source_sha256":sha(b"wrong")},"SOURCE_JPEG_BINDING")
    def test_tampered_calibration(self):
        cal=copy.deepcopy(self.cal);cal["display_linear_gains"][0]=1.5
        for fake in (cal,seal({k:v for k,v in cal.items() if k!="receipt_sha256"})):
            out,r=self.runp(cal=fake);self.assertEqual(out,self.a);self.assertIn("CALIBRATION_BINDING",r["reasons"])
    def test_changed_ev(self):
        a=gen(3,bright=-.35);self.held(a,ctx(a,3,cal=self.cal),"CHANGED_LIGHT_OR_MATERIAL_EV")
    def test_colored_witness(self):
        a=gen(4,witness_color=True);self.held(a,ctx(a,4,cal=self.cal))
    def test_mixed_reference_refused(self):
        a=gen(4,witness_color=True)
        with self.assertRaises(Hold):calibrate(a,ctx(a,4,ref=True))
    def test_independent_reference_required(self):
        self.held(self.ref,ctx(self.ref,0,cal=self.cal),"REFERENCE_NOT_INDEPENDENT")
    def test_missing_or_unconfirmed_roi(self):
        c=copy.deepcopy(self.c);del c["rois"]["witness"];self.held(self.a,c,"REFERENCE_ROI_REQUIRED")
        c=copy.deepcopy(self.c);c["rois"]["white"]["diffuse_only"]=False;self.held(self.a,c,"ROI_UNVERIFIED")
    def test_overlapping_roi(self):
        c=copy.deepcopy(self.c);c["rois"]["white"]["rect"]=c["rois"]["neutral"]["rect"];self.held(self.a,c,"ROI_OVERLAP")
    def test_clipping_after_encode(self):
        a=gen(5,clip=True);self.held(a,ctx(a,5,cal=self.cal),"POST_ENCODE_CLIPPING_GROWTH")
    def test_low_clip_growth_after_encode(self):
        im,meta=decode(self.a)
        ImageDraw.Draw(im).rectangle((400,200,700,400),fill=(1,1,1))
        b=io.BytesIO();im.save(b,'JPEG',quality=95,subsampling=0,icc_profile=meta['icc'],exif=meta['exif'])
        source,meta=decode(b.getvalue())
        with self.assertRaisesRegex(Hold,'POST_ENCODE_CLIPPING_GROWTH'):
            make_candidate(source,meta,lut_for([.5,.5,.5]))
    def test_missing_profile_and_rotation(self):
        a=gen(6,icc=None);self.held(a,ctx(a,6,cal=self.cal),"ICC_UNVERIFIED")
        a=gen(7,orientation=6);self.held(a,ctx(a,7,cal=self.cal),"GEOMETRY_OR_ORIENTATION")
    def test_truncated(self):
        b,r=self.runp(self.a[:-500]);self.assertIsNone(b);self.assertEqual(r["status"],"HOLD_INVALID_SOURCE")
    def test_uncalibrated_reference(self):
        with self.assertRaises(Hold):calibrate(self.ref,{**ctx(self.ref,0,ref=True),"independent_D65_calibration_confirmed":False})
    def test_identity_recipe(self):
        ref=gen(11,(1,1,1));cal=calibrate(ref,ctx(ref,11,ref=True))
        a=gen(12,(1,1,1));out,r=self.runp(a,ctx(a,12,cal=cal),cal,cal["receipt_sha256"])
        self.assertEqual(out,a);self.assertEqual(r["status"],"UNCHANGED_BASELINE")
    def test_capture_late_A_after_B(self):
        ta,ea=ticket_event(self.a,self.c)
        ref=gen(50,gains=(1.18,1.10,1.06));cb=calibrate(ref,ctx(ref,50,ref=True,light="L2"))
        b=gen(51,gains=(1.18,1.10,1.06));c2=ctx(b,51,cal=cb,light="L2");tb,eb=ticket_event(b,c2,generation="gen-2")
        bout,br=capture_preview(eb,b,tb,c2,cb,expected_ticket_sha256=tb["receipt_sha256"])
        aout,ar=capture_preview(ea,self.a,ta,self.c,self.cal,expected_ticket_sha256=ta["receipt_sha256"])
        self.assertEqual(br["status"],"PREVIEW_CORRECTED_CANDIDATE");self.assertEqual(ar["status"],"PREVIEW_CORRECTED_CANDIDATE")
        self.assertEqual(ar["capture_id"],ea["capture_id"]);self.assertEqual(ar["source_session_id"],ea["source_session_id"])
        self.assertEqual(ar["calibration_sha256"],self.cal["receipt_sha256"])
        self.assertEqual(ar["output_sha256"],sha(aout));self.assertNotEqual(ar["calibration_sha256"],br["calibration_sha256"])
        projection=project_correction(ea,ar)
        self.assertEqual({k:v for k,v in projection.items() if k!="correction"},ea)
        for tt,cc,cal,expected in ((tb,self.c,cb,tb["receipt_sha256"]),(ta,c2,cb,ta["receipt_sha256"]),(ta,self.c,self.cal,tb["receipt_sha256"])):
            out,r=capture_preview(ea,self.a,tt,cc,cal,expected_ticket_sha256=expected)
            self.assertIsNone(out);self.assertEqual(r["status"],"HOLD_CAPTURE_BINDING")
    def test_wrong_generation_and_capture_event_sha(self):
        t,e=ticket_event(self.a,self.c)
        for mod in ({"generation":"gen-late"},{"source_id":sha(b"bad")},{"source_session_id":"another"}):
            out,r=capture_preview({**e,**mod},self.a,t,self.c,self.cal,expected_ticket_sha256=t["receipt_sha256"]);self.assertIsNone(out);self.assertEqual(r["status"],"HOLD_CAPTURE_BINDING")
    def test_self_declared_ticket_not_trusted(self):
        t,e=ticket_event(self.a,self.c); forged=seal({**{k:v for k,v in t.items() if k!="receipt_sha256"},"light_block_id":"L2"})
        out,r=capture_preview(e,self.a,forged,self.c,self.cal,expected_ticket_sha256=t["receipt_sha256"])
        self.assertIsNone(out);self.assertEqual(r["status"],"HOLD_CAPTURE_BINDING")
    def test_skin_is_review_only_and_not_an_independent_edit(self):
        c=copy.deepcopy(self.c)
        c["rois"]["skin"]={"rect":[500,500,540,540],"operator_confirmed":True,"diffuse_only":True,"same_material_and_subject_plane":True,"owner_B87_appropriate":True}
        a,r=self.runp(c=c);b,base=self.runp()
        self.assertEqual(a,b);self.assertTrue(r["skin_review"]["review_only"])
        self.assertFalse(r["can_release"]);self.assertFalse(r["auto_apply_master"])
        self.assertIsNone(base["skin_review"])
        c["rois"]["skin"]["owner_B87_appropriate"]=False
        self.held(self.a,c,"SKIN_REVIEW_ANCHOR_REQUIRED")
    def test_summary_no_denominator_gaming(self):
        _,a=self.runp();_,b=self.runp(c={**self.c,"intent":"CREATIVE_DARK"})
        m=block_summary([a,a,b]);self.assertEqual(m["observed"],3);self.assertEqual(m["unknown_or_hold"],1);self.assertFalse(m["can_release"])
        self.assertIsNone(block_summary([b])["all_measured_blocks_target_met"])
if __name__=="__main__":unittest.main(verbosity=2)

