# EvalUI — Project Audit Report

**Project**: EvalUI (HackWithAMYPO 2026 — PS2 + PS6)  
**Target**: Offline-first, low-resource ($\le 8$ GB RAM, Local CPU) explainable assessment evaluation platform.  
**Constraint**: Zero paid third-party APIs; preserve existing scoring logic, API contracts, database schemas, and frontend functionality.

---

## 1. Existing Architecture Overview

### 1.1 Backend Architecture (`evalui/backend/`)
- **Framework**: FastAPI (`app/main.py`) with Uvicorn ASGI server, CORS middleware, and `lifespan` startup/shutdown hooks.
- **API Layer (`app/api/`)**:
  - `health_routes.py`: `GET /api/v1/health` (model readiness, CPU execution, load times, NLI label mapping).
  - `auth_routes.py`: Authentication routes (`/api/v1/auth`).
  - `assignment_routes.py`: Assignment and rubric CRUD (`/api/v1/assignments`).
  - `submission_routes.py`: `POST /api/v1/submissions/text`, `POST /api/v1/submissions/pdf`, `GET /api/v1/submissions`.
  - `evaluation_routes.py`: `POST /api/v1/evaluations`, `POST /api/v1/evaluations/evaluate`, `GET /api/v1/evaluations/{evaluation_id}`, `POST /api/v1/evaluations/{evaluation_id}/override`, `GET /api/v1/evaluations/{evaluation_id}/report`, `GET /api/v1/evaluations`.
- **Core Services (`app/services/`)**:
  - `parser_service.py`: Digital PDF text extraction via PyMuPDF (`fitz`).
  - `text_processor.py`: Sentence segmentation and keyword extraction via `spaCy`.
  - `similarity_engine.py`: Semantic similarity via `sentence-transformers/all-MiniLM-L6-v2`.
  - `nli_engine.py`: Entailment/contradiction detection via `cross-encoder/nli-distilroberta-base`.
  - `lexical_engine.py`: Exact/word-boundary keyword coverage.
  - `scoring_engine.py`: Hybrid scoring ($0.45 \cdot \text{semantic} + 0.45 \cdot \text{entailment} + 0.10 \cdot \text{lexical}$), contradiction guardrail ($P(\text{contradiction}) > 0.60$), and mark discretization.
  - `feedback_engine.py`: Deterministic, evidence-grounded feedback and keyword-stuffing detection.
  - `reliability_engine.py`: Reference answer and rubric reliability gate.
  - `duplicate_engine.py`: TF-IDF + domain keyword overlap duplicate/plagiarism detection.
  - `confidence_engine.py`: Confidence scoring (`HIGH`, `MEDIUM`, `LOW`) and `review_required` flagging.
  - `evaluation_engine.py`: End-to-end orchestrator combining all engines.
  - `report_service.py`: PDF report generation via ReportLab.

### 1.2 Frontend Architecture (`evalui/frontend/`)
- **Stack**: React 18, TypeScript, Vite, Tailwind CSS, Axios, Lucide React (`package.json`).
- **Structure**: Teacher dashboard (assignment/rubric management, submission review, score override modal) and Student submission interface (text/PDF upload, color-coded sentence evidence, diagnostic summary, PDF report download).

### 1.3 Database Implementation (`app/database/`, `app/models/`)
- **SQLAlchemy (`app/database/database.py`, `app/models/db_models.py`)**: Supports SQLite (`sqlite:///./evalui.db`) for zero-config local dev and PostgreSQL for Docker. Models: `Assignment`, `RubricCriterion`, `Submission`, `Evaluation`, `CriterionEvaluation`, `TeacherOverride`.
- **MongoDB (`app/database/mongodb.py`)**: Async (`motor`) and sync (`pymongo`) clients with index initialization on `assignments`, `submissions`, `evaluations`, and `users`.

### 1.4 NLP Models & Loading Mechanism (`app/core/model_manager.py`, `app/core/config.py`)
- **Models**:
  - `en_core_web_sm` (spaCy)
  - `sentence-transformers/all-MiniLM-L6-v2` (Semantic Embedder)
  - `cross-encoder/nli-distilroberta-base` (NLI Guardrail)
- **Loading**: Singleton `model_manager` initialized in a non-blocking background daemon thread during FastAPI `lifespan` startup.

### 1.5 Submission & Evaluation Workflow
1. Student submits text (`POST /api/v1/submissions/text`) or digital PDF (`POST /api/v1/submissions/pdf`).
2. `ParserService` extracts text (rejecting scanned/empty PDFs).
3. `EvaluationEngine.evaluate_submission` runs `ReliabilityEngine` -> `TextProcessor` -> `SimilarityEngine` -> `LexicalEngine` -> `NLIEngine` -> `ScoringEngine` -> `FeedbackEngine` -> `ConfidenceEngine`, alongside `DuplicateEngine`.
4. Results are persisted and returned via `EvaluationResponse` with optional `TeacherOverride` and ReportLab PDF export.

### 1.6 Test Coverage & Benchmarking (`evalui/backend/tests/`, `evalui/backend/`)
- **Pytest Suite (`tests/`)**: `test_scoring.py`, `test_feedback.py`, `test_contradiction.py`, `test_duplicate_engine.py`, `test_confidence_engine.py`, `test_reliability_engine.py`, `test_reliability_integration.py`, `test_nli.py`, `test_similarity.py`, `test_text_processing.py`, `test_internal_result.py`, `test_end_to_end.py`, `test_benchmark_runner.py`.
- **Scripts**: `test_engine.py`, `run_benchmark.py`, `run_resource_benchmark.py`, `benchmark_dataset.json`.

### 1.7 Docker Configuration (`evalui/docker-compose.yml`, `evalui/backend/Dockerfile`)
- `docker-compose.yml` defines `postgres` (15-alpine), `mongo` (6.0), and `backend` (Python 3.10-slim) with HuggingFace cache volume.
- Frontend service is not yet included in `docker-compose.yml`.

---

## 2. Requirement-by-Requirement Audit

| Req | Feature | Status | Existing Files to Reuse / Modify |
| :--- | :--- | :--- | :--- |
| **A** | **Image OCR** | **NOT IMPLEMENTED** | Reuse `app/services/parser_service.py`, `app/api/submission_routes.py` |
| **B** | **Scanned PDF OCR** | **NOT IMPLEMENTED** | Modify `app/services/parser_service.py` (currently returns `is_scanned=True` and raises 400 in `submission_routes.py`) |
| **C** | **Handwritten Answer OCR** | **NOT IMPLEMENTED** | Reuse `app/services/parser_service.py`, `app/api/submission_routes.py` |
| **D** | **Audio Transcription** | **NOT IMPLEMENTED** | Reuse `app/api/submission_routes.py`, `app/services/evaluation_engine.py` |
| **E** | **Video Transcription** | **NOT IMPLEMENTED** | Reuse `app/api/submission_routes.py`, `app/services/evaluation_engine.py` |
| **F** | **Integration of Extracted Content with Evaluation Engine** | **PARTIALLY IMPLEMENTED** | `app/api/submission_routes.py`, `app/api/evaluation_routes.py`, `app/services/evaluation_engine.py` (works for text/digital PDF; needs unified ingestion for OCR/audio/video) |
| **G** | **8 GB RAM Optimization** | **PARTIALLY IMPLEMENTED** | `app/core/model_manager.py`, `app/core/config.py` (current NLP stack ~450 MB; must ensure OCR/ASR models stay within $\le 8$ GB RAM via lazy loading/unloading) |
| **H** | **Benchmark Validation** | **IMPLEMENTED** | `evalui/backend/run_benchmark.py`, `evalui/backend/run_resource_benchmark.py`, `evalui/backend/benchmark_dataset.json` |
| **I** | **Docker Deployment** | **PARTIALLY IMPLEMENTED** | `evalui/docker-compose.yml`, `evalui/backend/Dockerfile` (backend + DBs present; frontend Dockerfile/service and OCR/ffmpeg system deps needed) |
| **J** | **Static OpenAPI YAML** | **NOT IMPLEMENTED** | `evalui/backend/app/main.py` (FastAPI generates `/openapi.json`; static `openapi.yaml` not exported yet) |
| **K** | **Standalone Model Card** | **NOT IMPLEMENTED** | `evalui/README.md` (has partial metrics; needs standalone `MODEL_CARD.md`) |
| **L** | **Demo & Submission Documentation** | **PARTIALLY IMPLEMENTED** | `evalui/README.md` (needs architecture diagram PNG/PDF, 3–5 min demo video, one-page summary) |
