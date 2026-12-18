# EvalUI | Local assessment and evidence review

This release updates the existing React and FastAPI application. Start here. Earlier documentation and historical benchmarks under docs/previous describe older versions and may include obsolete credentials or services. Use the running API at /docs for current routes.

## Local setup

Tested on Linux with Python 3.12 and Node 24. Install Tesseract with English language data and FFmpeg for media. Run these commands from the directory containing this file.

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install torch==2.3.0 --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r requirements.txt
python -m app.cli.bootstrap_admin
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The bootstrap command prompts for credentials and skips creation when an admin exists. Choose a unique password. Local SQLite data persists in backend/evalui.db. Development sessions expire when the process restarts unless you export a persistent EVALUI_SECRET_KEY. For HTTPS deployments set EVALUI_ENV=production and provide a random key of at least 32 characters in the process environment. Use one worker on small CPUs.

In a second terminal from the project root run

```bash
cd frontend
npm ci
npm run dev
```

Open http://localhost:3000. Vite proxies /api/v1 to FastAPI. Wait for models_loaded at http://127.0.0.1:8000/api/v1/health. The first model load needs internet and disk space. The archive excludes weights. For offline use, set SEMANTIC_MODEL_NAME, NLI_MODEL_NAME and WHISPER_MODEL_SIZE to local model directories and export HF_HUB_OFFLINE=1. Use all-MiniLM-L6-v2, cross-encoder/nli-distilroberta-base and a CTranslate2 Faster-Whisper tiny model. spaCy falls back to an English sentencizer when en_core_web_sm is absent, as in the release tests.

## Demonstration

1. Use the terminal command below to create a STAFF account with the administrator credentials.
2. Sign in to the frontend as staff. Upload a trusted PDF covering a single subject. Create a question such as “How does TCP establish a connection?” and an answer describing SYN, SYN-ACK and ACK. Check the retrieved pages, edit the answer, verify again, approve and publish.
3. Register a student in a separate browser profile. Submit an answer, inspect evidence and compare the automated score with the rubric. As faculty, review the submission, record a justified change and export the PDF.
4. In the reliability inspector compare “Water freezes at 20 degrees Celsius.” with “Water freezes at 0 degrees Celsius at normal atmospheric pressure.” Inspect the highlighted passage. Remove the source and rerun to show what cannot be verified.

### Create staff from a terminal

Run this inside backend with the virtual environment active and the API running locally. It uses the admin credentials you chose.

```bash
python -m app.cli.create_staff
```

## Verification

Run `python -m pytest tests -q` from backend and `npm run build` from frontend. The tests use a disposable SQLite database. Read RELEASE.md for results, scope and limitations.

## Interview summary

EvalUI lets an instructor check answer keys against uploaded course material before publishing a task. It then evaluates student responses criterion by criterion. The two workflows share CPU models for semantic retrieval and inference. A teacher can inspect the cited evidence, correct a mark and download the final report. The central tradeoff is that fast retrieval can omit relevant evidence, so uncertain results need review.
