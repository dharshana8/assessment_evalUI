# EvalUI — Implementation Roadmap

This roadmap outlines the incremental steps to complete **EvalUI** for HackWithAMYPO 2026 (PS2 + PS6) while strictly preserving existing scoring logic, API contracts, database schemas, and frontend functionality.

---

## Phase 1: Multi-Modal Ingestion & Preprocessing (Reqs A, B, C, D, E, F)

### 1.1 Image, Scanned PDF & Handwritten OCR (Reqs A, B, C)
- **Approach**: Use lightweight, offline CPU-compatible OCR (`pytesseract` + Tesseract OCR engine or `rapidocr-onnxruntime`) with OpenCV/Pillow preprocessing (grayscale, thresholding, deskewing) for handwritten and scanned inputs.
- **Files to Modify**:
  - `evalui/backend/requirements.txt`: Add `pytesseract`, `Pillow` (and `pdf2image` or PyMuPDF `fitz` pixmap rendering, which is already installed).
  - `evalui/backend/app/services/parser_service.py`:
    - Add `extract_text_from_image_bytes(image_bytes: bytes) -> str`.
    - Update `extract_text_from_pdf_bytes(pdf_bytes: bytes)` so that when `is_scanned` is true (no embedded text), it renders pages via PyMuPDF (`page.get_pixmap()`) and runs OCR instead of failing.
  - `evalui/backend/app/api/submission_routes.py`:
    - Update `POST /api/v1/submissions/pdf` to accept OCR-extracted text from scanned PDFs.
    - Add `POST /api/v1/submissions/image` (supporting `.png`, `.jpg`, `.jpeg`) and `POST /api/v1/submissions/multimodal` if needed, storing extracted text in `Submission.content` with `input_type="IMAGE"` / `"SCANNED_PDF"`.

### 1.2 Audio & Video Transcription (Reqs D, E)
- **Approach**: Use `faster-whisper` (`tiny` or `base` int8 quantized model on CPU, ~150–300 MB RAM) + `ffmpeg` for extracting audio from video files.
- **Files to Modify**:
  - `evalui/backend/requirements.txt`: Add `faster-whisper`.
  - `evalui/backend/app/services/parser_service.py` (or a new `media_service.py`):
    - Add `transcribe_audio_bytes(audio_bytes: bytes) -> str`.
    - Add `transcribe_video_bytes(video_bytes: bytes) -> str` (extract audio track via `ffmpeg` subprocess, then transcribe).
  - `evalui/backend/app/api/submission_routes.py`:
    - Add `POST /api/v1/submissions/audio` and `POST /api/v1/submissions/video` storing transcripts in `Submission.content`.

### 1.3 Unified Evaluation Integration (Req F)
- **Approach**: Because all ingestion endpoints normalize extracted text into `Submission.content`, `POST /api/v1/evaluations/evaluate` and `EvaluationEngine.evaluate_submission` will evaluate OCR and transcribed submissions identically without altering scoring logic or DB schemas.

---

## Phase 2: 8 GB RAM Optimization & Benchmark Validation (Reqs G, H)

### 2.1 Memory Budget & Lazy Loading (Req G)
- **Target**: Keep peak RSS $\le 8$ GB RAM (current NLP core is ~450 MB).
- **Files to Modify**:
  - `evalui/backend/app/core/model_manager.py`: Lazy-load OCR/Whisper models only when an image/audio/video submission is processed, using `int8` quantization for `faster-whisper` on CPU.
  - `evalui/backend/run_resource_benchmark.py`: Run memory and latency profiling under simulated multi-modal load.

### 2.2 Benchmark Validation (Req H)
- **Files to Reuse**: `evalui/backend/run_benchmark.py`, `evalui/backend/benchmark_dataset.json`, `evalui/backend/tests/test_scoring.py`.
- **Action**: Run full `pytest` suite and `run_benchmark.py` after Phase 1 to verify zero regressions in scoring accuracy, contradiction detection, and duplicate detection.

---

## Phase 3: Docker & Submission Deliverables (Reqs I, J, K, L)

### 3.1 Docker Deployment (Req I)
- **Files to Modify**:
  - `evalui/backend/Dockerfile`: Install `tesseract-ocr` and `ffmpeg` via `apt-get`.
  - `evalui/frontend/Dockerfile` (new): Multi-stage Node + Nginx build for serving the React frontend.
  - `evalui/docker-compose.yml`: Add `frontend` service and verify one-command `docker-compose up --build`.

### 3.2 Static OpenAPI Spec (Req J)
- **Action**: Export FastAPI's generated OpenAPI schema from `app.main.app.openapi()` to `evalui/openapi.yaml` (using `pyyaml`).

### 3.3 Standalone Model Card & Submission Docs (Reqs K, L)
- **Files to Create**:
  - `evalui/MODEL_CARD.md`: Document `all-MiniLM-L6-v2`, `nli-distilroberta-base`, `en_core_web_sm`, OCR/Whisper models, resource footprint, and known limitations.
  - `evalui/SUBMISSION_SUMMARY.md`: One-page summary of the approach.
  - Architecture diagram (`PNG`/`PDF`) and 3–5 minute end-to-end demo video.
