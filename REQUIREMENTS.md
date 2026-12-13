# Requirements

## 1. Goal
A local attendance app: webcam detects and recognises consenting, enrolled people,
marks others `UNKNOWN`, tracks them, and proposes attendance for a human to confirm.
All data stays local. No cloud APIs, API keys or paid services.
A controlled prototype, not covert surveillance.

## 2. Environment
- i5-12450HX, RTX 2050, 12 GB RAM, Ubuntu 26.04
- CUDA when available, CPU fallback
- Check Python and CUDA before installing. Use a virtual environment; never change system Python.
- Light models, low memory

## 3. Stack
FastAPI, React, Tailwind CSS, SQLite, UniFace, OpenCV.

## 4. Enrollment (admin page)
The admin never has to create folders by hand. The app manages photo storage.

### 4.1 Register one student
| Field | Rule |
|---|---|
| Name | required |
| Roll / admission number | required, unique |
| Class | required, chosen from a dropdown |
| Division, department | optional |
| Photos | 1 or more (3 to 5 advised), JPG/JPEG/PNG/WEBP, file upload or webcam capture |
| Consent | required checkbox, stored with date |

- Admin can add, rename and remove classes. A class with students cannot be removed.
- Check each photo on upload: 0 faces = reject, 2+ faces = reject for review, low quality = warn.
- Save the student only if at least one photo is usable. Always show why a photo failed.

### 4.2 Bulk import
Upload a ZIP:
```
import.zip
  students.json
  photos/
```
```json
[
  {
    "roll_no": "CS001",
    "name": "Example Student",
    "class": "BSc CS S1",
    "division": "A",
    "consent": true,
    "photos": ["photos/cs001_1.jpg", "photos/cs001_2.jpg"]
  }
]
```
- Validate everything first and show a preview: valid, invalid, duplicate.
- Nothing is written until the admin confirms.
- An existing roll number is skipped by default; updating it must be chosen explicitly.
- An unknown class is flagged; the admin chooses whether to create it.
- `consent` must be `true`, otherwise the row is rejected.
- Offer a downloadable template and an error report.
- Reject unsafe paths inside the ZIP, non-images and oversized files.

### 4.3 Manage
Search and filter by class, view and add photos, edit details, delete a student,
rebuild embeddings, refresh the recognition database.

## 5. Recognition
Frame -> detect -> track -> quality check -> align -> embed -> match -> attendance event.
- Configurable threshold. Never force a match; below it is `UNKNOWN`.
- Never identify someone from a file name.
- Resize frames, skip frames where possible, do not block the UI.

## 6. Live camera
- Start/Stop, camera selection, visible "camera active" indicator
- Box, name or `UNKNOWN` (different colours), track ID, confidence, FPS
- Side panel: identity, track ID, status, confidence, time
- Handle camera open failure, disconnection and model load failure

## 7. Attendance
- Start and stop sessions
- One record per student per session, enforced by the database
- States: Detected, Recognized, Pending review, Confirmed
- A reviewer confirms or rejects; `UNKNOWN` is never attendance
- History, filter by date, student and class, CSV export

## 8. Dashboard
Pages: Overview, Live Camera, Students (register, bulk import), Attendance, Sessions, Settings.
Overview: enrolled total, confirmed today, pending reviews, unknowns this session,
camera status, session status. Modern and responsive.

## 9. Settings
Data directory, camera, threshold, detection interval, processing resolution,
CPU/GPU preference. Validate before applying.

## 10. Facial expression (optional)
Off by default. Label it "predicted facial expression", show confidence.
Never stored, never used for attendance or to judge a student.
Omit it if unsupported.

## 11. Project layout
```
backend/   main.py config.py database.py
  vision/      detector, recognizer, tracker, enrollment
  attendance/  service, session
  api/         students, classes, imports, attendance, camera, settings
frontend/  React app
data/      photos/ embeddings/ attendance.db   (git-ignored)
models/
scripts/   setup.sh run.sh test.sh
config.yaml requirements.txt .gitignore
```

## 12. Scripts
- `./scripts/setup.sh`: installs only what is needed, in a virtual environment
- `./scripts/run.sh`: checks dependencies, starts backend and frontend, stops both cleanly
- Document model downloads, location and disk size

## 13. Tests (report only what was really run)
Backend and frontend start; webcam opens; faces detected; registration creates embeddings;
bulk import handles valid, invalid and duplicate rows; known people match; strangers stay
`UNKNOWN`; no duplicates in a session; a new session records again; CSV export;
deletion invalidates embeddings; camera unplug handled; CPU fallback.

## 14. Development rules
Inspect UniFace first, reuse it, invent no APIs, no mock recognition in the app,
no TODOs in core features, handle errors, verify GPU use before claiming it,
function before decoration, optional features must not break the app.

## 15. Final report
README (install, GPU/CPU, enrollment, sessions, threshold, camera troubleshooting,
limits, privacy), models chosen, GPU verified or not, measured FPS, RAM and VRAM,
tests passed, known limits, launch command.
