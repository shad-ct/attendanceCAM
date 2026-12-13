# Architecture

## The idea in one line
A face becomes a list of 512 numbers (an **embedding**). Photos of the same person
give lists pointing in nearly the same direction.
Analogy: a compass bearing for faces. Recognition asks "whose bearing is closest, and is it close enough?"

## Pipeline
```
Enrollment (occasional)
  admin form or ZIP import -> validate -> detect -> align -> embed
                          -> gallery (embeddings + student id)

Live (continuous)
  camera -> detect -> track -> quality gate -> align -> embed
         -> match against gallery -> vote per track -> candidate event
         -> human review -> confirmed
```

| Stage | What | Why | UniFace API |
|---|---|---|---|
| Detect | Find face boxes and 5 landmarks | Nothing works without a face | `SCRFD` or `RetinaFace`, `.detect(frame)` |
| Track | Keep one ID per person across frames | One person, not 30 "people" a second | `BYTETracker.update(dets)` |
| Quality gate | Skip blurry or turned faces | Bad input causes wrong matches | `EDifFIQA` |
| Align + embed | Straighten face, produce 512 numbers | Makes faces comparable | `recognizer.get_normalized_embedding(image, landmarks)` |
| Match | Cosine similarity, top 1 | Picks the closest student | `FAISS.search(embedding, threshold)` |
| Vote | Require agreement over several frames | One lucky frame is not proof | ours |
| Record | SQLite row, `pending` | A person has the final say | ours |

API notes, checked against UniFace 4.4.1 source:
- `FaceAnalyzer` bundles detect + embed. Good for trials. Live code should call the
  parts separately so it can skip embedding for already identified tracks.
- `FAISS` expects L2-normalised vectors and returns `(None, score)` below the threshold.
- `FAISS` has `remove(key, value)` for deleting a student, then `save()`.
- `BYTETracker` returns boxes with IDs; you map them back to faces yourself.

## Model choices (decide after Trial 2)
| Role | Option | Size | Trade-off |
|---|---|---|---|
| Detector | SCRFD 500M | 2.5 MB | Tiny, weaker on hard faces, non-commercial weights |
| Detector | RetinaFace MNET_V2 | 12 MB | Better on hard faces, bigger |
| Recognizer | MobileFace MNET_V2 | 8.7 MB | Light |
| Recognizer | ArcFace MNET | 13 MB | Light, non-commercial weights |
| Recognizer | AdaFace IR_18 | 92 MB | Heavier, designed to cope with poor image quality |

Changing recognizer means **rebuilding every embedding**, and re-tuning the threshold.

## Threads
- **Capture:** keeps only the newest frame, so lag never piles up.
- **Inference:** runs the pipeline.
- **API (FastAPI):** serves the React dashboard, never runs models in a request.

## Data
```
data/photos/<student_id>/*.jpg   # written by the app
data/embeddings/
data/attendance.db
```
Student details live in SQLite. Roll number is unique, because two students can share a name.

| Table | Columns |
|---|---|
| classes | id, name (unique) |
| students | id, roll_no (unique), name, class_id, division, department, consent_at, created_at |
| photos | id, student_id, path, quality |
| sessions | id, started_at, ended_at, status |
| attendance | id, student_id, session_id, timestamp, confidence, status |

`UNIQUE(student_id, session_id)` stops duplicates in the database itself.

## Enrollment design
The form and the bulk import call **one shared enrollment service**, so the rules
(see `REQUIREMENTS.md` section 4) exist in one place.
Bulk import is two steps: **preview** (check, write nothing), then **commit**.
It runs in the background and reports progress.

## Expression (optional, off by default)
- UniFace `Emotion` (AffectNet 7/8 classes) is TorchScript, so it needs PyTorch.
- It reads a facial expression, not how someone feels.
- Its upstream states no licence.
- Never stored, never used for attendance.

## Hallway risks
| Risk | Effect | Handling |
|---|---|---|
| Small, distant faces | Missed or wrong | Camera at a doorway, minimum face size |
| Motion blur | Weak embedding | Quality gate, vote across frames |
| Side angle, backlight | Missed | Camera near head height, light in front of people |
| Look-alikes, larger gallery | False match | Higher threshold, human review |
| Photo held to camera | Spoofed attendance | `MiniFASNet` later (reduces, does not eliminate) |
