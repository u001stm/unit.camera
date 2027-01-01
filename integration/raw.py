"""Separate interpreter for the pinned engine's NumPy ABI and module names."""

from pathlib import Path
import json, sys

base = Path(__file__).resolve().parent / "pins"
sys.path[:0] = [str(base / "rawdeps"), str(base / "research/school-live-master")]
import master

engine = master.Engine(base / "engine")
import fixture

root = Path(sys.argv[1])
if sys.argv[2] == "generate":
    fixture.make(root / "input", 4)
else:
    src = root / "input/SD/DCIM"
    request = json.loads((root / "request.json").read_text())
    results = master.Queue(src, root / "outputs").run(request, engine, workers=1)
    for row in results["rows"]:
        master.need(row["state"] == "READY", row.get("reason", "HOLD"))
    (root / "proofs.json").write_bytes(master.jsonb(results))
