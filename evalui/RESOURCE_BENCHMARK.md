# EvalUI — Resource & 8 GB RAM Benchmark Report

**Execution Environment**: Local CPU (`torch.set_num_threads(2)`, `TOKENIZERS_PARALLELISM=false`, zero GPU / zero paid cloud APIs).  
**Target Budget**: $\le 8.0$ GB (`8192` MB) RAM.

---

## 1. Measured Core NLP Benchmark (`run_resource_benchmark.py`)

| Metric | Measured Value |
| :--- | :--- |
| **Initial Baseline Memory** | `12.44 MB` |
| **Total Model Load Time** | `23.691 s` (spaCy: `0.857s`, MiniLM: `9.484s`, NLI: `1.611s`) |
| **Total Model RAM Overhead** | `821.11 MB` |
| **Total Memory Post Load** | `833.55 MB` |
| **Average Evaluation Latency** (5 iterations) | `1455.22 ms` (`1.455 s`) |
| **Min / Max Evaluation Latency** | `1398.70 ms` / `1544.54 ms` |
| **Peak Application Memory** | `866.61 MB` (`0.85 GB`) |
| **8 GB RAM Constraint Status** | **PASS** (`0.85 GB / 8.0 GB` used) |

---

## 2. Multi-Modal Optimization Strategy
- **Core NLP (Always-Ready Singleton)**: `en_core_web_sm`, `all-MiniLM-L6-v2`, and `nli-distilroberta-base` are loaded once in a background daemon thread (`ModelManager`).
- **Lazy Loading for Heavy Optional Models**:
  - `HandwritingOCRService` (`microsoft/trocr-small-handwritten`) is loaded only when `handwritten=True`.
  - `AudioService` (`faster-whisper` `tiny`, `device="cpu"`, `compute_type="int8"`) is loaded only when audio/video transcription is requested.
- **Explicit Unloading & Cleanup**: `ModelManager.unload_optional_models()` clears optional multi-modal models and invokes `gc.collect()`.
- **Page-by-Page & Chunked Processing**: PDFs are processed page-by-page (`MAX_PDF_PAGES=500`, OCR capped at `50` pages); audio/video uses `vad_filter=True` and segment streaming.

---

## 3. Configurable Resource Limits (`app/core/config.py`)

| Setting | Default | Description |
| :--- | :--- | :--- |
| `MAX_UPLOAD_SIZE_MB` | `100` | Maximum upload size |
| `MAX_PDF_PAGES` | `500` | Maximum digital PDF pages |
| `MAX_AUDIO_DURATION_SECONDS` | `600` | Maximum audio duration |
| `MAX_VIDEO_SIZE_MB` | `100` | Maximum video upload size |
| `MAX_VIDEO_DURATION_SECONDS` | `600` | Maximum video duration |
| `MAX_CONCURRENT_JOBS` | `2` | Semaphore-enforced concurrent inference limit |

---

## 4. Live Resource Monitoring
`GET /api/v1/health` exposes `resource_usage` via [`ResourceMonitor`](file:///d:/Amypo/assessment_evalUI/evalui/backend/app/core/resource_monitor.py) (`current_ram_mb`, `peak_ram_mb`, `within_8gb_budget`, `last_inference_time_s`, `last_processing_time_s`, `active_jobs`).
