# EvalUI audit and release notes

## What changed

- The original Vite build skipped TypeScript checks. Fixed an unmatched JSX element and missing user-management import. Production builds now check types. Removed embedded quick-login credentials and role selectors that disagreed with server-side student registration. Registration now scrolls on short screens.
- Added bcrypt, PyJWT and psutil to backend requirements. Updated Pydantic to fix spaCy initialization on Python 3.12. Aligned environment templates with SQLAlchemy and SQLite. The active database is selected by DATABASE_URL. Legacy database probes are optional.
- Replaced the shared development token key with a process-random default. Enforced submission ownership on uploads, draft access, evaluation and instructor overrides before mutation. Preserved reviewed scores on re-evaluation, recorded the authenticated reviewer and checked criterion limits.
- Faculty questions now use their private reference answers as grading targets. Ordinary rubric assignments still use their criterion descriptions. Partial marks stay strictly inside the range even for fractional maxima.
- Dashboard counts include submissions, completed and pending evaluations, average automated percentage before overrides, potential duplicates and faculty verification runs. Each submission contributes its latest evaluation. Standalone inspector checks are not saved in faculty history.
- Limited source inference to the eight most similar sentences per claim, required additional entailment evidence for similarity-based support and penalized unresolved factual claims. The inspector highlights flagged passages in the actual checked text. Faculty PDF citations identify matching claims where evidence text occurs verbatim. Other pages are labelled retrieved context.
- Bounded application upload reads, PDF pages and FFmpeg processing. Handwritten OCR reuses a single Tesseract pass for text and confidence. Updated the obsolete TrOCR test expectation. Added a shared disposable database for the CLI and API tests after finding bootstrap previously used a different database.

## Verification record

| Check | Observed result |
| --- | --- |
| Python 3.12, CPU PyTorch, MiniLM and DistilRoBERTa, English spaCy sentencizer | 108 passed in 36.91 seconds, 89 warnings including deprecations |
| Node 24, npm ci, TypeScript and Vite | Production build passed |
| Headless Chromium on the built UI with FastAPI | Student registration and dashboard loaded at 1280 × 720 and 390 × 844 |
| API integration | Faculty PDF indexing, verification, editing, approval and publication. Student submission, scoring, access checks, override persistence and PDF response |
| Local staff creation | First admin and staff created using an isolated database |
| Synthetic English speech as WAV and MP4 | Both returned the expected Paris and freezing-point statements using FFmpeg and Faster-Whisper tiny INT8 |

## Limits and deployment decisions

The automated suite uses mocks for some media paths. The two real speech samples contain the same clear sentence. Handwriting accuracy, varied accents, concurrent load and memory ceilings remain unmeasured. The full faculty flow was tested through the API. Docker image builds and a full browser walkthrough of every role remain unverified. The runtime dependencies were installed in stages using CPU PyTorch. Model weights, user databases and credentials are excluded.

Treat the scores as review aids. Verification compares submitted material to supplied sources and cannot authenticate external citations. Unrelated or missing sources, long multi-part answers and OCR errors can affect results. The verifier accepts 64 claims and 1,000 source sentences per check. The standalone endpoint limits input to 12,000 response and 100,000 evidence characters. FFmpeg processes only the configured initial duration, default ten minutes. Review transcripts before grading.

Before public deployment, upgrade and audit pinned dependencies, enforce HTTPS and server upload limits, add rate limiting, validate institution isolation and benchmark with representative human-marked work. This release targets local demonstrations.

## Integrated workflow update

Faculty verification records now mark questions inconclusive when no trusted source is retrieved. Those questions cannot be approved or published. With a source, the report remains visible for faculty review, including its reliability verdict. The student evaluation response includes a source provenance summary for each faculty question. The result screen links source pages, student evidence and the awarded or overridden mark. The source page list describes retrieved evidence and does not claim that every page proves every mark.
