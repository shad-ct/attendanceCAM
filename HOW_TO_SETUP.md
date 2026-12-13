# Attendance Desk: setup, install, and run

This guide starts from a fresh Ubuntu machine, clones the `gpt` branch, installs the app in a project virtual environment, and launches it on localhost. The app stores attendance data locally. It does not send face images to cloud services.

## 1. Install system tools

Install Git, curl, pipx, build tools, and Node/npm:

```bash
sudo apt update
sudo apt install -y git curl ca-certificates build-essential pipx nodejs npm
```

Check that Node.js is version 20 or newer:

```bash
node --version
npm --version
```

If your distribution’s Node.js is older than 20, install Node 22 with nvm:

```bash
curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.3/install.sh | bash
```

Open a new terminal, then run:

```bash
nvm install 22
nvm use 22
node --version
```

Install `uv` with pipx, then install Python 3.12 without changing system Python:

```bash
pipx ensurepath
```

Open a new terminal if `pipx` asks you to refresh `PATH`, then run:

```bash
pipx install uv
uv python install 3.12
uv python find 3.12
```

## 2. Clone the `gpt` branch

```bash
mkdir -p ~/Projects
cd ~/Projects
git clone --branch gpt --single-branch https://github.com/shad-ct/attendanceCAM.git
cd attendanceCAM
```

If you already cloned the repository, update it instead:

```bash
cd ~/Projects/attendanceCAM
git fetch origin
git switch gpt
git pull --ff-only origin gpt
```

## 3. Install project dependencies

Use the Python 3.12 interpreter provided by `uv`. The setup script creates `.venv`, installs the backend packages there, installs the frontend packages, builds the React app, and prints ONNX Runtime providers.

```bash
PYTHON="$(uv python find 3.12)" ./scripts/setup.sh
```

The app currently uses CPU ONNX Runtime. CUDA is not enabled by this setup. On first enrollment or camera start, UniFace downloads the SCRFD 500M detector and MobileFace MNET V2 recognizer weights into:

```text
~/.cache/uniface
```

Allow network access and a few hundred MB of free space for the initial Python package and model downloads. The model files themselves are approximately 2.5 MB and 8.7 MB; runtime dependencies use additional space. Review upstream model-weight licences before real or commercial use.

## 4. Set an admin password and launch

Choose a password and start the local server:

```bash
ADMIN_PASSWORD='choose-a-strong-local-password' ./scripts/run.sh
```

Open this address in a browser on the same computer:

```text
http://127.0.0.1:8000
```

The default port is `8000`. If another program already uses it, choose another localhost port:

```bash
ADMIN_PASSWORD='choose-a-strong-local-password' PORT=8787 ./scripts/run.sh
```

Then open `http://127.0.0.1:8787`. The server refuses non-local bind addresses. Keep the terminal running while you use the app. Press `Ctrl+C` to stop it.

For a persistent custom signing secret as well as a password, set both at launch:

```bash
ADMIN_PASSWORD='choose-a-strong-local-password' APP_SECRET='replace-with-a-long-random-secret' ./scripts/run.sh
```

## 5. Add classes and enroll students

1. Sign in with the `ADMIN_PASSWORD` value used at launch. If it was omitted, the development default is `change-this-password`.
2. Open **Students → Manage classes → Add class**. Use the real class names from your institution; this project does not guess your school’s class catalog.
3. Choose **Add student**, enter the official name and roll/admission number, choose the class, and optionally choose a department.
4. Confirm the student agreed to enrollment and local face processing.
5. Add 3–5 clear photos by file upload or by pressing **Open camera** and capturing the suggested poses. Camera permission is requested only when you press that button. Captured images remain in browser memory until enrollment is submitted.
6. The backend checks each photo and enrolls the student only if at least one photo contains exactly one detectable face. It reports photos it could not use.

Suggested poses: look straight, turn slightly left, turn slightly right, and make one or two gentle chin-angle changes. Use soft, even light; avoid blur, extreme angles, and strong backlight. These are collection suggestions, not a guarantee of recognition accuracy.

## 6. Run a session and review attendance

1. Start a session from **Overview** or **Sessions**.
2. Open **Live Camera** and press **Start camera**.
3. Review proposed attendance under **Attendance**. Confirm or reject every candidate; unknown faces never become attendance.
4. End the session when finished. Export attendance as CSV from the Attendance page.

Get college approval before a hallway test, use consenting volunteers, and display a visible camera notice. Do not use the prototype for unattended decisions.

## 7. Verify the installation

Run the API smoke checks and rebuild the frontend:

```bash
./scripts/test.sh
```

This does not test webcam access, model accuracy with real people, or GPU performance. Those require the target computer, camera, and consenting volunteers. Check the ONNX Runtime providers printed during setup; this build is CPU-only.

## 8. Troubleshooting

- **`Python 3.12 or 3.13 is required`:** install Python 3.12 with `uv python install 3.12`, then run setup with `PYTHON="$(uv python find 3.12)" ./scripts/setup.sh`.
- **Node version error or Vite build error:** verify `node --version` is 20 or newer, switch to Node 22 with nvm, then rerun setup.
- **Port already in use:** launch with `PORT=8787` or another free port.
- **Camera does not open:** allow camera access in the browser when prompted, check OS camera permissions, close other camera apps, and try a different camera index in Settings.
- **Model download or load error:** check internet access on first use, free disk space, and write access to `~/.cache/uniface`.
- **No CUDA provider:** expected for this CPU install; recognition uses CPU.
- **Need to delete local records:** use the student deletion action for one student. To remove all local app data, stop the server and remove the project’s `data/` directory. This permanently deletes attendance and enrollment data.

## 9. Update the checkout

```bash
cd ~/Projects/attendanceCAM
git switch gpt
git pull --ff-only origin gpt
PYTHON="$(uv python find 3.12)" ./scripts/setup.sh
```

## 10. Local development and pushing changes

After editing the project, verify it and commit to `gpt`:

```bash
./scripts/test.sh
git status --short
git add -A
git commit -m "Describe the change"
git push origin gpt
```

`.gitignore` excludes `data/`, `.venv/`, installed frontend packages, generated frontend output, and Python cache files. Never force-add `data/`; it can contain photos, embeddings, and attendance records.
