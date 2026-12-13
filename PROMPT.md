# Project build instructions

Ship mode is the default. Build the full application in `REQUIREMENTS.md`, following `PRIVACY.md` as the highest priority and using `ARCHITECTURE.md` for design. Record decisions in `DECISIONS.md`.

Work through roadmap trials in order, testing what can be tested in the available environment. Do not claim a check passed unless it was run. Never store raw video, unknown faces or unknown embeddings. Keep the service local, require admin authentication, and never commit `data/`.

Verify UniFace APIs against the installed package source before using them. If dependencies fail under Python 3.14, use Python 3.12. Continue on CPU if CUDA is unavailable and report it. Skip hardware or volunteer-dependent tests when unavailable and list them in the final report.
