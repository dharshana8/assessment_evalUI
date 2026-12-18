# EvalUI — User Guide

## 1. Teacher Workflow
1. **Open the Instructor Portal** at `http://localhost:3000`.
2. **Create an Assignment & Rubric**:
   - Enter the title, subject, question, optional reference answer, and total marks.
   - Add rubric criteria with descriptions, `max_marks`, and domain `keywords`.
3. **Review Evaluations**:
   - View student submissions, AI-assigned scores, sentence-level evidence highlights, confidence levels (`HIGH` / `MEDIUM` / `LOW`), and duplicate flags.
4. **Override Scores (Human-in-the-Loop)**:
   - Click **Override** on any criterion, enter the new score and justification, and save. The original AI score is preserved for auditability.

---

## 2. Student Workflow
1. **Open the Student Evaluation Portal** and select an assignment.
2. **Choose an Input Format**:
   - **Text Answer Input**: Type or paste your descriptive answer.
   - **Upload PDF Document**: Upload a digital or scanned PDF.
   - **Upload Image (OCR)**: Upload a `.jpg`, `.jpeg`, `.png`, `.bmp`, `.tiff`, or `.webp` image. Toggle **Handwritten Answer Mode** for handwritten sheets.
   - **Upload Audio**: Upload `.wav`, `.mp3`, `.m4a`, `.ogg`, `.flac`, or `.webm`.
   - **Upload Video**: Upload `.mp4`, `.mov`, `.avi`, `.mkv`, or `.webm`.
3. **Review & Correct Extracted Text (Recommended for OCR/Audio/Video)**:
   - Click **Extract & Review Text** (or **Transcribe & Review**).
   - Inspect the extraction status, confidence percentage, warnings, and timestamped segments (for audio/video).
   - Edit any OCR or transcription mistakes in the text box.
4. **Evaluate & Download Report**:
   - Click **Evaluate Submission** to view your score, evidence highlights, missing concepts, and improvement suggestions.
   - Click **Download PDF Report** to save the formal evaluation report.
