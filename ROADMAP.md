# Roadmap

Build and verify the full prototype in order. Record actual results; do not claim unrun tests passed.

1. Setup: create a virtual environment, install dependencies, report available ONNX Runtime providers.
2. Webcam detection: detect and draw faces with FPS; requires a camera and consenting tester.
3. Recognition: enroll consenting volunteers and test enrolled versus unenrolled people; record similarity scores.
4. Tracking and voting: verify one identity and one candidate event per pass.
5. Sessions and SQLite: verify no duplicate attendance in a session and new-session recording.
6. Registration and bulk import: verify form, consent, preview, validation and import behavior.
7. Dashboard: verify pages, local-only binding, login, and smooth browsing.
8. Hallway test: requires college approval, visible notice and volunteers; set target metrics before running.
9. Additional checks: camera unplug, CPU fallback, deletion of student data. Report anything hardware-dependent that could not be tested.
