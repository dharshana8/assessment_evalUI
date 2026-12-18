# EvalUI — Handwritten OCR Accuracy Report

**Test Image**: `C:\Users\PC\Downloads\Handwritten DBMS Normalisation Notes.png`  
**Pipeline**: EXIF transpose $\rightarrow$ CLAHE contrast $\rightarrow$ adaptive thresholding + horizontal ruled-line suppression $\rightarrow$ smoothed horizontal projection line segmentation (`42` lines) $\rightarrow$ **Tesseract 5.5.3 (`--psm 7`)**.

---

## 1. Complete-Page Test Results (`Handwritten DBMS Normalisation Notes.png`)
- **Segmented Lines**: `42`
- **Status**: `LOW_CONFIDENCE`
- **Measured Word Confidence**: `49.71%`
- **Warning**: `Low handwriting recognition confidence (49.7%). Please review and correct the extracted text before evaluation.`
- **Readable Domain Content Extracted**:
  - `DBMS ... Database Normalization Test`
  - `Explain. 3NE (Third Normal Form) ... Fesolve. Fransitive dependencies.`
  - `It is already in 2NF.` / `has no_transitive dependency of non-key attributes`
  - `What is a Transitive Dependency ?` / `A_ transitive dependency occurs when a non- key attribute depends on another non-key attribute instead of directly on the primary key.`
  - `Student_ID Dept_Name | Functional_Dependencies:`
  - `Here, Student_ID determines Dept_ID, and Dept. ID determines Dept_ Name.`
  - `4. How to Resolve Transitive Dependencies`
  - `Advantages of 3NF` / `Prevents insertion and deletion anomalies` / `Improves data consistency` / `Makes database maintenance easier`

---

## 2. Limitations
- Minor character/symbol artifacts remain on ruled lines and table borders (e.g., `3NE` for `3NF`, `Fesolve` for `Resolve`).
- The `LOW_CONFIDENCE` guardrail (`49.71% < 50.0%`) ensures students review and correct these minor typos in the editable text box before evaluation.
