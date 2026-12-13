# Decisions

- Use Python 3.12 in `.venv`: available locally and safer for computer-vision wheels than Python 3.14.
- Use SQLite and local filesystem storage only, honoring the privacy rules.
- Keep facial expression disabled; it is optional and outside attendance decisions.
- Use a lightweight React/Vite frontend and FastAPI backend.
- Trial sequence is an implementation and verification checklist; hardware and consent-gated checks will be reported as untested when unavailable.
- Use UniFace `SCRFD_500M_KPS` plus `MobileFace MNET_V2`: small detector and lightweight recognizer match the prototype's laptop target. Both classes, weight enums, provider arguments, `detect`, and `get_normalized_embedding` were checked in installed UniFace 4.4.1 source. Weight licences still need review before real or commercial use.
- Pin the prototype to ONNX Runtime CPU. This environment reports `AzureExecutionProvider` and `CPUExecutionProvider`; `nvidia-smi` cannot reach the driver, so CUDA was not verified.
- Use UniFace `BYTETracker` with its source-verified `(N,5)` detection input and `(M,5)` tracked-box output. Box association is by IoU.
- Keep ZIP previews in process memory and discard them on cancel or commit, so raw uploaded archives do not persist to disk.
- Use a persisted FAISS gallery rebuilt from the SQLite embedding table after enrollment, import, or deletion. Similarity is inner product of L2-normalized 512 element embeddings, with a configurable 0.45 default threshold.
- Use FastAPI cookie sessions and refuse non-loopback clients. The default password is for first launch only; operators should set `ADMIN_PASSWORD`.
- Use a Python 3.12 venv because it is installed and avoids the requested Python 3.14 fallback risk. Keep the React production build served by FastAPI for a single local origin.
- Do not prepopulate institution-specific class names: the deployment has no school/college catalog, so class names are entered by the admin and managed in the UI instead of presenting misleading defaults.
- Use a practical department dropdown (with an optional blank choice and `Other`) and omit division from the student form as requested.
- Offer camera capture only after the admin presses the camera button. Keep captured images in browser memory until enrollment submit, and show five gentle pose prompts; pose choice is guidance, not a recognition or identity claim.
