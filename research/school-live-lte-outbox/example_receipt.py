"""Run deterministic fixture via main adapter, emit manifest + receipt + independent mock truth. No uploads."""
import json, tempfile
from pathlib import Path
from fixtures import fixture
from outbox import Outbox, LoopbackProvider, Worker
from mock_provider import LocalProvider
with tempfile.TemporaryDirectory() as d:
    path=Path(d);m,b=fixture(0);q=Outbox(path/'local.db');p=LocalProvider(path/'remote.db')
    try:
        q.enqueue(m,b)
        Worker(q,LoopbackProvider(p.port,p.token)).step()
        row=q.status()[0];assert row["state"]=="VERIFIED"
        print(json.dumps({"input_manifest":m,"receipt":json.loads(row["receipt"]),"remote_truth":p.truth()},sort_keys=True,indent=2))
    finally:q.close();p.close()
