# EvalUI — Live Demonstration Script

Follow this end-to-end sequence during the HackWithAMYPO 2026 presentation:

- **A. Teacher Creates Assignment & Rubric**: Open Instructor Portal $\rightarrow$ create an assignment (e.g., *TCP Three-Way Handshake*) with rubric criteria, `max_marks`, and `keywords`.
- **B. PS2 Reliability Check**: Show that `ReliabilityEngine` validates the reference answer and rubric before grading.
- **C. Student Submits Text Answer**: Open Student Portal $\rightarrow$ paste a descriptive answer $\rightarrow$ click **Evaluate Submission**.
- **D. Student Submits Scanned / Image Answer**: Switch to **Upload Image (OCR)** (or scanned PDF) $\rightarrow$ upload a sample sheet.
- **E. OCR Extracts Text**: Click **Extract & Review Text** $\rightarrow$ show extracted text, OCR confidence, and editable review box.
- **F. Student Submits Audio Answer**: Switch to **Upload Audio** $\rightarrow$ upload a `.wav`/`.mp3` spoken answer.
- **G. Speech-to-Text Generates Transcript**: Click **Transcribe & Review** $\rightarrow$ show Faster-Whisper transcript with timestamps and editable review box.
- **H. PS6 Evaluates the Answer**: Click **Evaluate Submission** $\rightarrow$ show hybrid score and discretized marks.
- **I. Evidence & Missing Concepts Displayed**: Point out Green/Yellow/Red sentence-level evidence highlights and missing concepts.
- **J. Duplicate Detection**: Submit a near-identical answer from another student ID $\rightarrow$ show `duplicate_flag` and `duplicate_score`.
- **K. Low-Confidence Evaluation Flagged**: Show `confidence_level: LOW` and `review_required: true` on an ambiguous/low-confidence submission.
- **L. Teacher Overrides a Score**: In Instructor Portal, click **Override** on a criterion, enter a new score + reason, and save.
- **M. Student Downloads Final PDF Report**: Click **Download PDF Report** (`GET /api/v1/evaluations/{id}/report`) to show the generated ReportLab PDF.
