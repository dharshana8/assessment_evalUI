# EvalUI — System Architecture

## 1. High-Level Overview
EvalUI is an offline-first, CPU-only assessment evaluation platform built for **HackWithAMYPO 2026 (PS2 + PS6)** within an $\le 8$ GB RAM budget and zero paid third-party APIs.

```mermaid
flowchart TD
    UI["React + TypeScript + Tailwind Frontend"] -->|REST /api/v1| API["FastAPI Backend (app/main.py)"]
    API --> Ingest["IngestionService (Text, PDF, Image, Handwriting, Audio, Video)"]
    Ingest --> Rel["PS2 ReliabilityEngine"]
    Rel --> Eval["PS6 EvaluationEngine"]
    Eval --> Dup["DuplicateEngine (TF-IDF + Keywords)"]
    Eval --> Conf["ConfidenceEngine"]
    Eval --> FB["FeedbackEngine"]
    Eval --> DB[("SQLite / PostgreSQL / MongoDB")]
    API --> PDF["ReportService (ReportLab PDF)"]
```

---

## 2. Frontend Architecture (`evalui/frontend/`)
- **Framework**: React 18, TypeScript, Vite, Tailwind CSS, Axios, Lucide React.
- **Key Views**:
  - `InstructorDashboard.tsx` / `CreateAssignmentPage.tsx`: Assignment & rubric creation, submission review, and score override modal (`OverrideModal.tsx`).
  - `StudentSubmission.tsx` / `SubmissionPortal.tsx`: Unified 5-tab submission portal (Text, PDF, Image OCR, Audio, Video) with **Handwritten Answer Mode**, **Extract & Review Text / Transcribe & Review**, timestamped segments, and editable text before evaluation.
  - `EvaluationResult.tsx`: Displays score summary, color-coded sentence evidence (`EvidenceViewer.tsx`), missing concepts, duplicate/confidence flags, and PDF report download.

---

## 3. Backend Architecture (`evalui/backend/`)
- **Entrypoint**: `app/main.py` (FastAPI with `lifespan` initializing SQL/MongoDB and launching `ModelManager.initialize_models` in a background daemon thread).
- **Routers (`app/api/`)**: `health_routes.py`, `auth_routes.py`, `assignment_routes.py`, `submission_routes.py`, `evaluation_routes.py`.
- **Multi-Modal Ingestion (`app/services/ingestion_service.py`)**:
  - `ParserService`: Digital PDF (`PyMuPDF`), printed image & scanned PDF (`OpenCV` + `pytesseract`).
  - `HandwritingOCRService`: OpenCV line segmentation + `microsoft/trocr-small-handwritten` (lazy-loaded).
  - `AudioService`: `ffmpeg` 16 kHz mono normalization + `faster-whisper` (`tiny`, INT8 CPU, lazy-loaded).
  - `VideoService`: `ffmpeg` audio track extraction + `AudioService` delegation.

---

## 4. PS2 Reliability & PS6 Evaluation Engines
- **PS2 `ReliabilityEngine`**: Validates reference answers and rubrics before grading; suspends normal scoring (`REFERENCE_REVIEW_REQUIRED`) if unreliable.
- **PS6 `EvaluationEngine`**:
  - `TextProcessor` (`en_core_web_sm`): Sentence segmentation.
  - `SimilarityEngine` (`all-MiniLM-L6-v2`): Cosine similarity.
  - `NLIEngine` (`nli-distilroberta-base`): Entailment & contradiction guardrail ($P(\text{contradiction}) > 0.60 \implies 0$ marks).
  - `LexicalEngine`: Keyword/concept coverage.
  - `ScoringEngine`: Hybrid score ($0.45 \cdot \text{sem} + 0.45 \cdot \text{ent} + 0.10 \cdot \text{lex}$) + discrete mark bands.
  - `DuplicateEngine` & `ConfidenceEngine` & `FeedbackEngine`: Plagiarism detection, confidence levels, and evidence-grounded feedback.

---

## 5. Database & Model Management
- **Databases**: SQLAlchemy (`SQLite` local / `PostgreSQL` Docker) + `MongoDB` (`motor`/`pymongo`).
- **Model Management (`app/core/model_manager.py`, `app/core/resource_monitor.py`)**: Singleton loading, `torch.set_num_threads(2)`, lazy loading for TrOCR/Whisper, `unload_optional_models()`, and `ResourceMonitor` exposed via `GET /api/v1/health`.
