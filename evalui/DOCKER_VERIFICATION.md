# EvalUI — Docker Deployment Verification Report

**Date**: 2026-12-17  
**Status**: **NOT VERIFIED (Blocked by Host Environment)**

---

## 1. Configuration & Syntax Checks
- `docker compose config`: **PASS** (after copying `.env.example` to `.env`).
- `backend/Dockerfile`: Configured with `python:3.10-slim`, `tesseract-ocr`, `ffmpeg`, `libgl1`, `libglib2.0-0`, `en_core_web_sm`, and `HEALTHCHECK` on `/api/v1/health`.
- `frontend/Dockerfile` & `frontend/nginx.conf`: Configured with multi-stage `node:20-alpine` build + `nginx:1.27-alpine` serving SPA and proxying `/api/` to `http://backend:8000/api/`.
- `docker-compose.yml`: Configured with `mongo` (`mongo_data` volume), `backend` (`hf_cache` and `evalui_data` volumes, `healthcheck`), and `frontend` (port `3000:80`).

---

## 2. Execution Results
- **`docker info` / `docker compose up --build -d`**: **FAILED**
  - **Exact Error**: `failed to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine; check if the path is correct and if the daemon is running: open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified.`
  - **Additional Host Limitation**: `C:` drive previously reported `OSError: [Errno 28] No space left on device` during package downloads.

---

## 3. Remaining Verification Steps (Once Docker Desktop is Running & Disk Space is Available)
1. Start Docker Desktop and run `docker compose up --build -d` in `evalui/`.
2. Verify `GET http://localhost:8000/api/v1/health` and `http://localhost:3000`.
3. Create assignment, submit text & scanned PDF, run evaluation, download PDF report, and verify persistence across `docker compose restart`.
