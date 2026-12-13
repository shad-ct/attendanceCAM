# Hallway Attendance prototype

See [HOW_TO_SETUP.md](HOW_TO_SETUP.md) for complete clone, install, launch, test, privacy, and troubleshooting commands.

A localhost-only attendance prototype for consenting volunteers. A human reviews every proposed attendance entry. Unknown faces are never written to disk or logged; camera frames are processed in memory only.

## Requirements

- Python 3.12 or 3.13 (setup chooses 3.12, then 3.13; no system Python packages are changed)
- Node.js 20 or newer and npm
- Webcam for camera trials
- Internet access for initial package and model-weight download; runtime is local after setup

## Setup and launch

```bash
./scripts/setup.sh
ADMIN_PASSWORD='choose-a-local-password' ./scripts/run.sh
```

Open http://127.0.0.1:8000. Default password is `change-this-password`; set `ADMIN_PASSWORD` before launching. The app refuses non-local bind addresses. It uses a temporary random signing secret if `APP_SECRET` is not set, so active login cookies expire when the process restarts.

`./scripts/setup.sh` creates `.venv`, installs CPU UniFace, FAISS and the API dependencies, and builds the React dashboard. `./scripts/run.sh` starts the backend on localhost. `PORT` can change the port; `HOST` is restricted to localhost. `./scripts/test.sh` runs API smoke checks and builds the frontend.

## Models and runtime

The app uses UniFace 4.4.1 `SCRFD_500M_KPS` and `MobileFace MNET_V2`; model files download on first model use into `~/.cache/uniface`. The detector is roughly 2.5 MB; the recognizer is roughly 8.7 MB. The first enrollment or camera start may take longer while weights download. The prototype pins UniFace to CPU execution; check `/api/status` for the actual ONNX Runtime provider list. GPU execution is not enabled in this build until a CUDA runtime and compatible provider are validated locally. Check each model weight's upstream licence before real or commercial deployment.

The match threshold defaults to 0.45. Change it in Settings only after testing consenting people, including an unenrolled volunteer. Raising it makes acceptance stricter. Enrollment is advised to use 3–5 images per person; no identity is inferred from a filename.

## Enrollment and attendance

1. Create a class from Students.
2. Add a student, record consent, and upload one or more photos. The service checks images for exactly one face and saves only usable photos and embeddings.
3. Start a session from Overview or Sessions.
4. Start camera from Live Camera. Recognized candidates require repeated agreement and appear as pending attendance.
5. Review and confirm or reject pending records in Attendance. Unknowns are never attendance.

Bulk import accepts a ZIP containing `students.json` and the referenced `photos/` images. Preview reports valid, invalid and duplicate rows; commit writes valid rows only. Class creation during commit is an explicit checkbox. The ZIP is deleted after commit. Cancelled previews remain under ignored `data/imports/`; remove the preview in the UI by committing or delete its ZIP file locally.

Deleting a student removes their photos, embeddings, and attendance rows. To delete all local data, stop the app and remove the ignored `data/` directory. Keep it out of version control.

## Privacy and limits

- Obtain consent at enrollment and college permission before any hallway trial; post a visible camera notice.
- Keep the app on localhost and change the default admin password.
- No raw video is recorded. Avoid using real student data in this prototype.
- A single lightweight detector/recognizer pass is used; BYTETracker associates face boxes across frames, but the hallway trial is still needed to measure track continuity in real camera conditions. Use a doorway setup and human review; this is not suitable for unattended decisions.
- No liveness detection. A photograph may fool recognition.
- Expression prediction is omitted.
- Recognition accuracy, webcam performance, memory use and GPU performance depend on the target machine and must be measured there.

## Troubleshooting

- Camera unavailable: check OS camera permission, try another camera index in Settings, and verify no other app owns the webcam.
- Model initialization/download error: check network access on first use, disk space and `~/.cache/uniface` permissions.
- No GPU provider: this CPU build continues on CPU; CUDA is not claimed or verified.
- To test API and dashboard build: `./scripts/test.sh`.

## Student form details

Classes are institution-specific, so the app does not seed made-up class names. Use **Manage classes** or **Add a class** to create and rename the classes used at your institution; classes with enrolled students cannot be deleted. The department field is an optional dropdown. Enrollment supports file selection or browser camera capture, up to 10 photos, with five gentle angle prompts. Captures remain in browser memory until enrollment is submitted. Aim for 3–5 clear, naturally lit views; these prompts are suggestions and do not guarantee recognition accuracy.
