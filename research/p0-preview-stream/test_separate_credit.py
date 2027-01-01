#!/usr/bin/env python3
"""Hard credit bound regression: deliberately overrun input queue without loss."""
import tempfile,unittest
from pathlib import Path
from bridge_lab import generate
from bridge_separate import run_arm_separate
class Credits(unittest.TestCase):
    def test_credit_guard_and_drain(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);src=root/"src";src.mkdir();frames,meta=generate(src,6)
            r=run_arm_separate(root/"out",frames,meta,"priority",16*1024*1024,.002,0,1,2)
            self.assertGreater(r["producer_blocked"],0)
            self.assertLessEqual(r["master_queue_peak_frames"],2)
            self.assertLessEqual(r["preview_queue_peak_frames"],2) # one active + one incoming
            self.assertEqual(r["completed"],12)
            self.assertEqual(r["lost"],0)
            self.assertEqual(len({x["id"] for x in r["records"]}),6)
            for x in r["records"]:
                self.assertGreaterEqual(x["preview_first_request_ms"],x["admission_ms"]-.01)
                self.assertGreaterEqual(x["master_first_request_ms"],x["admission_ms"]-.01)
            print("BACKPRESSURE",r["producer_blocked"],"master_peak",r["master_queue_peak_frames"],"preview_peak",r["preview_queue_peak_frames"],"objects",r["completed"])
if __name__=="__main__":unittest.main(verbosity=2)

