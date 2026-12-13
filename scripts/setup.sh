#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PYTHON:-}"
if [[ -z "$PY" ]]; then
  if command -v python3.12 >/dev/null; then PY=python3.12
  elif command -v python3.13 >/dev/null; then PY=python3.13
  else echo 'Python 3.12 or 3.13 is required.' >&2; exit 1; fi
fi
if [[ ! -d .venv ]]; then "$PY" -m venv .venv; fi
.venv/bin/python -m pip install --upgrade pip
.venv/bin/pip install -r requirements.txt
node --version >/dev/null
npm --prefix frontend install
npm --prefix frontend run build
mkdir -p data/photos data/embeddings models
.venv/bin/python - <<'PY'
import onnxruntime as ort
print('ONNX Runtime providers:', ', '.join(ort.get_available_providers()))
print('CUDA provider available:', 'CUDAExecutionProvider' in ort.get_available_providers())
PY
printf '\nSetup complete. Default local admin password: change-this-password\nSet ADMIN_PASSWORD before launch to replace it.\n'
