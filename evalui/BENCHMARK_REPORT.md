# EvalUI — Benchmark Report

All results below are **actual measured outputs** from `python run_benchmark.py` (12 synthetic human-graded samples in `evalui/backend/benchmark_dataset.json`) and `python run_resource_benchmark.py` on local CPU.

---

## 1. Scoring, Duplicate & Reliability Metrics (`run_benchmark.py`)

| Metric | Measured Result |
| :--- | :--- |
| **Samples Evaluated** | `12` |
| **Exact Agreement Rate** | `50.00%` |
| **Mean Absolute Error (MAE)** | `1.1667` |
| **Score Correlation (Pearson $r$)** | `0.5490` |
| **Partial Credit Agreement** | `66.67%` |
| **Contradiction F1-Score** | `0.4000` |
| **Duplicate F1-Score** | `1.0000` |
| **Reliability Gate Accuracy** | `83.33%` |

Full per-sample outputs are saved in:
- `evalui/backend/benchmark_results/benchmark_results.json`
- `evalui/backend/benchmark_results/benchmark_results.csv`
- `evalui/backend/benchmark_results/benchmark_report.md`

---

## 2. CPU & Memory Performance (`run_resource_benchmark.py`)

| Metric | Measured Result |
| :--- | :--- |
| **Initial Baseline Memory** | `12.44 MB` |
| **Total Model Load Time** | `23.691 s` |
| **Peak Application Memory** | `866.61 MB` (`0.85 GB / 8.0 GB` — **PASS**) |
| **Average Evaluation Latency** | `1455.22 ms` (`1.455 s`) |

---

## 3. Limitations
- Benchmark samples are synthetic and English-only.
- Multi-modal OCR/ASR unit tests mock `pytesseract` / `TrOCR` / `faster-whisper` when host binaries (`tesseract.exe`, `ffmpeg`) are not installed on Windows PATH; Docker includes both binaries.
