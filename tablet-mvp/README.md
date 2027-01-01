# UNIT.CAPTURE / synthetic offline-first MVP

Open `dist/index.html`. No real photos, real camera, actual RAW processing, authentication, network transfer, or StartupFoto integration. All portraits are original geometric fixtures. Use fictional names only.

- Student: tap one frame, tap again or use magnifier for detail; pinch, drag, zoom buttons. Provide first and last name and confirm. Change choice before starting the next student.
- Photographer: simulate individual and burst arrival; retry last frame to verify dedup; finish/cancel before next session. Export a local mock JSON/CSV manifest. Current session and queue persist in browser localStorage; no cross-device synchronization or secure kiosk authentication. Two tabs of the same browser origin receive storage updates.
- Static offline assets are service worker-cached after initial load on HTTPS/localhost; direct file use works with no service worker. If localStorage fails, UI warns that state isn't saved. Do not use real child data in this demo.
- Camera Wi-Fi ingest, RAW/JPEG generation, per-device session authentication, verified roster import and StartupFoto submission are separate production integrations. JSON/CSV are manifests only; filename is synthetic, not an actual JPEG downloaded from camera.
- Test: `node tests/model.test.cjs`.

The existing UNIT.CAMERA adapter is the intended production source of immutable roster-row binding at shutter. This isolated UI demo only uses synthetic source session IDs; it rejects another session’s frame and does not change or duplicate the real camera adapter.

Simulated delivery stage: selected → RAW local → rendered (minimal retouch/cull demonstration only) → verified JPEG → Yandex queue → mock done. The test network toggle is not actual LTE/Wi-Fi detection. Local stages continue with simulated network OFF; queued upload waits until simulated LTE/Wi-Fi returns. State persists across reload. Progress runs while the app is open; a real screen-off/background Android worker, actual RAW converter, Yandex credentials/upload and actual StartupFoto integration require further implementation. No real upload occurs, and "mock done" never asserts actual transfer.

## V2 gallery-first / local-only image import
The owner-approved real sample is delivered separately as a private offline HTML and JPEG ZIP. No real portraits, original filenames, image bytes, or child names are stored in this Git tree or the hosted Site. In photographer mode, import JPEGs from the device. Browser canvas normalizes dimensions and re-encodes JPEG to strip metadata; it does not claim automatic color quality. Local image bytes are stored in IndexedDB only, never uploaded. The student sees the gallery and up to three stars, first main by default, change main, Choose, first/last name, Save. Photographer can start the next capture while the prior pinned student session stays separate. Production preview equalization, live a7R II, full RAW/background processing, Yandex and StartupFoto are not implemented. Mock status only.
