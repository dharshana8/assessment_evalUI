# EvalUI — One-Page Summary

## Problem
Manual grading of descriptive assignments is slow and inconsistent, while existing auto-graders either handle only MCQs or rely on expensive cloud LLM APIs that raise privacy and per-request cost concerns.

## Innovation
EvalUI combines **semantic similarity**, **NLI contradiction guardrails**, **lexical concept coverage**, and **multi-modal local ingestion** (Text, Digital/Scanned PDF, Printed/Handwritten Images, Audio, Video) on **local CPU** within **$\le 8$ GB RAM**—with zero paid external APIs.

## Solution & Technical Approach
1. **PS2 Reliability Gate**: Validates reference answers and rubrics before grading.
2. **Unified Multi-Modal Ingestion**: Normalizes text, PyMuPDF/Tesseract OCR, TrOCR handwriting, and Faster-Whisper INT8 audio/video transcripts, with student review/editing before evaluation.
3. **PS6 Hybrid Evaluation Engine**: Scores each rubric criterion using `all-MiniLM-L6-v2` + `nli-distilroberta-base` + `spaCy`, enforces contradiction guardrails ($P(\text{contra}) > 0.60 \implies 0$ marks), detects duplicates (TF-IDF), computes confidence, and generates sentence-level evidence and PDF reports.

## Key Features
- 100% offline, local CPU execution (`866.61 MB` peak core RAM).
- Explainable Green/Yellow/Red sentence evidence & missing concept feedback.
- Instructor score override with audit trail.
- One-command Docker deployment (`docker compose up --build`).

## Technology Stack
- **Backend**: Python 3.10+, FastAPI, Uvicorn, SQLAlchemy, PyMuPDF, OpenCV, Tesseract, TrOCR, Faster-Whisper, ReportLab.
- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS.
- **Databases**: SQLite / PostgreSQL / MongoDB.
