# EvalUI — Handwritten OCR Model Comparison Report

**Test Crops**: `scratch/debug_ocr/line_00.png` through `line_04.png` (from `Handwritten DBMS Normalisation Notes.png`).

---

## 1. Line Segmentation Verification
Visual inspection of `line_00.png` (`1086x48`), `line_01.png` (`1086x48`), and `line_02.png` (`1086x48`) confirms that each crop contains **exactly one complete handwritten line** in reading order:
- `line_00.png`: *"DBMS - Database Normalization Test"*
- `line_01.png`: *"Question: Explain 3NF (Third Normal Form) and how to"*
- `line_02.png`: *"resolve transitive dependencies."*

---

## 2. Model Output Comparison (CPU Inference)

| Crop | Ground Truth | `microsoft/trocr-small-handwritten` | `Tesseract 5.5.3` (`--psm 7`) |
| :--- | :--- | :--- | :--- |
| `line_00.png` | `DBMS - Database Normalization Test` | `'the population of the 1950s'` | `'|| DBMS ae Database Normalization Test Saeeeeete -'` |
| `line_01.png` | `Question: Explain 3NF (Third Normal Form) and how to` | `'was also a successful man who is a successful man in the U S ___'` | `'i] Guestiones Explain. 3NE (Third Normal Form) and how 2 z'` |
| `line_02.png` | `resolve transitive dependencies.` | `'a b c d e f g h e f g h i j'` | `'|| Fesolve. Fransitive dependencies.'` |
| `line_03.png` | *(blank/ruled line)* | `'in the'` | `''` |
| `line_04.png` | *(partial/thin line)* | `'a b c d e f g h h i j'` | `'ERR aNe> Byres sD Pe 2  sh'` |

---

## 3. Conclusion & Recommendation
- **Root Cause**: `microsoft/trocr-small-handwritten` (60M params) hallucinates unrelated IAM/Wikipedia boilerplate on wide (`1086x48`) ruled-notebook crops.
- **Recommendation**: For neat/semi-printed ruled-notebook handwriting on CPU, **Tesseract 5.5.3** (already installed and configured) produces far more accurate, domain-relevant text (`DBMS`, `Database Normalization Test`, `Third Normal Form`, `dependencies`) than `trocr-small-handwritten`, while the `LOW_CONFIDENCE` guardrail and editable manual correction workflow ensure students review and fix any remaining character errors before evaluation.
