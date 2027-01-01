#!/usr/bin/env python3
"""Wire interruption test on a genuine local HTTP response, no camera or network outside loopback."""
import threading, tempfile, unittest, http.client
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from bridge_lab import Bridge, Receiver, generate, CHUNK
class WireFault(unittest.TestCase):
    def test_partial_http_response_retry(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);src=root/"src";src.mkdir()
            frames,meta=generate(src,1);k=frames[0]["master"];r=Receiver(root/"recv",meta)
            try:
                first=Bridge(meta,100*1024*1024)
                first.server.server_close()
                class Drop(BaseHTTPRequestHandler):
                    def log_message(self,*_):pass
                    def do_GET(self):
                        data=Path(meta[k]["path"]).read_bytes()[:CHUNK]
                        self.send_response(200);self.send_header("Content-Length",str(len(data)));self.end_headers()
                        self.wfile.write(data[:len(data)//2]);self.wfile.flush();self.close_connection=True
                first.server=ThreadingHTTPServer(("127.0.0.1",0),Drop)
                first.thread=threading.Thread(target=first.server.serve_forever,kwargs={"poll_interval":.01},daemon=True)
                with first:
                    try:chunk=first.fetch(k,0)
                    except (http.client.IncompleteRead, ConnectionError):pass
                    else:
                        self.assertLess(len(chunk),CHUNK)
                        with self.assertRaisesRegex(ValueError,"bad range"):r.accept(k,0,chunk)
                self.assertEqual(r.offset(k),0);self.assertEqual(r.verify_all(),{})
                with Bridge(meta,100*1024*1024) as retry:
                    for off in range(0,meta[k]["bytes"],CHUNK):r.accept(k,off,retry.fetch(k,off))
                self.assertEqual(list(r.verify_all()),[k])
            finally:r.close()
if __name__=="__main__":unittest.main(verbosity=2)

