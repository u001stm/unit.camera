# UNIT.CAPTURE / school tablet prototype V6

Open `dist/index.html` locally. The repository includes no private photographs or names and the initial local gallery is empty until the photographer imports approved files. Production camera and network integrations are not connected.

- Student: one portrait at a time, fit without crop, swipe/keyboard next and previous, symmetric SVG favorite star (up to three), one main frame, Choose, surname only, Save. The main picture and surname are shown after saving.
- Zoom: authorized hosted version requests one full-resolution source when loupe/detail opens; fit and 1:1 source pixel mode with pan, not artificial resolution enhancement. All photos remain external operator inputs, never committed.
- Photographer: mock arrival (immutable session ownership), dedup, background pipeline simulation, approved JPEG import on device, independent pinned student selection. No real student roster lookup: surname ambiguity is flagged for photographer review.
- Local state: localStorage; local import IndexedDB. The hosted private demo does not put its embedded photo bytes into browser IndexedDB or service-worker cache. It requires owner-only access. Real Android camera Wi-Fi, USB/PTP, color equalization, RAW conversion, background LTE/Yandex queue, and verified StartupFoto integration are future implementation gates.
- Source build: `python scripts/build-private-preview.py /path/to/approved-preview-input /path/to/approved-full-input`. Both directories must be outside the repository. Optional original inputs require 13 metadata-free preview JPGs, full JPGs and display JPGs. This only produces ignored `dist/client/`. Never commit generated output or source images. Do not publish it to a public Site, shared branch or external repo. Confirm owner-only access, including direct file URL denial without auth, before and after private publication.
- Test: `node tests/model.test.cjs`. This prototype has no real camera, real RAW processing, upload, or actual StartupFoto submission.

The production UNIT.CAMERA camera adapter remains authoritative for immutable roster-row binding at shutter. This separate UI is for demonstration only.

V6: the magnifier button is removed. Double-tap switches from fit to 1:1 original detail and back; pinch spreads to enter detail and pan follows a single finger while zoomed. Star is explicit and independent of image gestures. The footer has only Choose.
