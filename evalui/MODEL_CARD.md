# EvalUI — Model Card

## 1. Model Overview
- **Project Name**: EvalUI (HackWithAMYPO 2026 — PS2 + PS6)
- **Purpose**: Offline-first, explainable AI-powered assessment reliability and descriptive-answer evaluation platform.
- **Intended Use**: Assisting instructors in grading short-answer and descriptive student submissions (text, digital PDF, scanned PDF, printed/handwritten images, audio, and video) against structured rubrics with evidence-grounded feedback.
- **System Architecture**: Multi-modal ingestion (`IngestionService`) normalizes all inputs into text, which is evaluated by `EvaluationEngine` (combining `ReliabilityEngine`, `TextProcessor`, `SimilarityEngine`, `LexicalEngine`, `NLIEngine`, `ScoringEngine`, `DuplicateEngine`, `ConfidenceEngine`, and `FeedbackEngine`) on local CPU.

---

## 2. Models Used

| Component | Model / Engine | Repository / Source | Purpose | Input $\rightarrow$ Output | Runtime / Memory | License |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Semantic Similarity** | `sentence-transformers/all-MiniLM-L6-v2` | HuggingFace (`sentence-transformers`) | Conceptual similarity between student sentences and rubric criteria | Text sentences $\rightarrow$ 384-dim embeddings & cosine similarity $[0,1]$ | Local CPU (`torch`); loaded in core ~821 MB total stack | Apache-2.0 |
| **NLI Guardrail** | `cross-encoder/nli-distilroberta-base` | HuggingFace (`transformers`) | Entailment, contradiction, and neutral classification | `(premise, hypothesis)` pairs $\rightarrow$ `[contradiction, entailment, neutral]` probs | Local CPU (`torch.no_grad()`); loaded in core stack | Apache-2.0 |
| **Linguistic Processing** | `en_core_web_sm` | spaCy | Sentence segmentation & keyword/lemma extraction | Raw text $\rightarrow$ segmented sentences & tokens | Local CPU (`spacy`) | MIT |
| **Printed-Text OCR** | Tesseract OCR (`pytesseract`) | Tesseract OCR + OpenCV | Printed image & scanned PDF text extraction | Preprocessed grayscale/thresholded image $\rightarrow$ text & word confidences | Local CPU; external `tesseract` binary | Apache-2.0 |
| **Handwriting OCR** | `microsoft/trocr-small-handwritten` | HuggingFace (`transformers`) | Line-level handwritten answer recognition | OpenCV-segmented line crops $\rightarrow$ text & token probabilities | Local CPU; lazy-loaded on demand | MIT |
| **Speech-to-Text** | `faster-whisper` (`tiny`, INT8) | Systran / OpenAI Whisper | Audio & video spoken-answer transcription | 16 kHz mono WAV $\rightarrow$ transcript, language, timestamps, logprob confidence | Local CPU (`compute_type="int8"`); lazy-loaded | MIT |

---

## 3. Evaluation Methodology
- **Semantic Similarity (`SimilarityEngine`)**: Computes cosine similarity between precomputed student sentence embeddings and each rubric criterion description.
- **NLI Entailment & Contradiction (`NLIEngine`)**: Evaluates each student sentence as a premise against the rubric criterion as hypothesis (`0: contradiction, 1: entailment, 2: neutral`).
- **Keyword & Concept Coverage (`LexicalEngine`)**: Checks exact/word-boundary presence of rubric keywords.
- **Hybrid Scoring (`ScoringEngine`)**:
  $$\text{raw\_score} = 0.45 \cdot \text{semantic\_score} + 0.45 \cdot \text{entailment\_score} + 0.10 \cdot \text{lexical\_score}$$
- **Partial Credit**: Discretized into clean mark bands ($0.0, 0.25, 0.50, 0.75, 1.0$) mapped to criterion `max_marks`.
- **Evidence Extraction**: Selects the highest-relevance non-contradictory sentence per criterion and highlights it in the UI.
- **Confidence Scoring (`ConfidenceEngine`)**: Produces `HIGH`, `MEDIUM`, or `LOW` confidence and sets `review_required` when signals are ambiguous or borderline.

---

## 4. Reliability and Safety
- **PS2 Reliability Verification (`ReliabilityEngine`)**: Validates reference answers and rubrics before grading; suspends normal scoring with `REFERENCE_REVIEW_REQUIRED` if unreliable.
- **Contradiction Guardrail**: If $P(\text{contradiction}) > 0.60$, `status = CONTRADICTED` and `awarded_marks = 0.0` regardless of keyword overlap.
- **Low-Confidence Review**: OCR/ASR extractions below `50.0%` confidence are flagged `LOW_CONFIDENCE` for student correction; empty/failed extractions are rejected (`HTTP 400`).
- **Instructor Score Override**: `POST /api/v1/evaluations/{id}/override` allows instructors to override any criterion score with a recorded justification while preserving the original AI score.
- **Duplicate Detection (`DuplicateEngine`)**: Uses TF-IDF cosine similarity and domain keyword overlap against prior submissions to flag copied or near-duplicate answers.

---

## 5. Limitations
- **OCR & Handwriting**: Blurry, skewed, or heavily cursive handwriting can reduce recognition accuracy; `trocr-small-handwritten` is trained primarily on English IAM handwriting.
- **Speech Transcription**: Background noise, strong accents, or domain-specific jargon may cause transcription errors in `faster-whisper` (`tiny`).
- **Language**: Core NLP (`en_core_web_sm`, `all-MiniLM-L6-v2`, `nli-distilroberta-base`) is optimized for **English**.
- **Ambiguous / Domain-Specific Answers**: Highly symbolic, mathematical, or diagram-only answers are not visually interpreted.
- **Model Bias**: Pretrained transformer embeddings and NLI models inherit biases from their public training corpora.

---

## 6. Privacy
- **100% Local Processing**: All NLP, OCR, and speech-to-text inference runs locally on CPU. Zero paid third-party APIs or external cloud services are used.
- **Data Storage**: Submissions, evaluations, and overrides are stored locally in SQLite, PostgreSQL, or MongoDB.

---

## 7. Performance (Measured)
Measured on local CPU via `run_resource_benchmark.py` and `run_benchmark.py`:
- **Total Core Model Load Time**: `23.691 s` (`spaCy`: `0.857s`, `MiniLM`: `9.484s`, `NLI`: `1.611s`)
- **Peak Application RAM**: `866.61 MB` (`0.85 GB / 8.0 GB` budget — **PASS**)
- **Average Evaluation Latency**: `1455.22 ms` (`1.455 s` per submission)
- **Benchmark Dataset (12 synthetic samples)**: Exact Agreement `50.00%`, MAE `1.1667`, Pearson $r$ `0.5490`, Partial Credit Agreement `66.67%`, Duplicate F1 `1.0000`, Reliability Gate Accuracy `83.33%`.

---

## 8. Human Oversight
EvalUI is designed as an **instructor decision-support tool**, not an autonomous replacement for human judgment. Every AI score is accompanied by sentence-level evidence, confidence levels, and an explicit **Instructor Override** workflow so educators retain final authority over all grades.
