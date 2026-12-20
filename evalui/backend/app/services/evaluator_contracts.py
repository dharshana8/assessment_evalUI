"""
evaluator_contracts.py
======================
Shared input/output contract for all EvalUI evaluators.

Every evaluator (DESCRIPTIVE via PS6, MATHEMATICAL, WORKFLOW, STRUCTURED) must
accept an EvaluatorInput and return a CriterionResult whose shape is a strict
superset of the dict that EvaluationEngine already produces per criterion.

This means:
- The existing report_service.py, EvaluationResponse schema, and PDF export
  all continue to work without modification.
- New evaluators add fields (evaluator_type, step_evidence, ocr_review_required)
  that are ignored by existing consumers.

STRICT RULES enforced here (not in runtime code — these are documentation):
1. awarded_marks must be 0.0 if status is NOT_IMPLEMENTED or OCR_REVIEW_REQUIRED.
2. semantic_score / entailment_score / lexical_score must be 0.0 for non-descriptive
   evaluators that do not use those signals.
3. keyword_stuffing_detected must be False for non-descriptive evaluators.
4. feedback must be a non-empty human-readable string in every case.
5. evaluator_type must match the question_type that triggered the evaluator.
"""

from typing import Any, Dict, List, Optional, TypedDict


# ---------------------------------------------------------------------------
# Input contract
# ---------------------------------------------------------------------------

class EvaluatorInput(TypedDict):
    """
    Passed by EvaluatorRouter to each evaluator for a single criterion.

    student_text        : Full plain-text student answer (post-OCR if applicable).
    criterion_id        : RubricCriterion.id string.
    criterion_desc      : RubricCriterion.description.
    max_marks           : RubricCriterion.max_marks.
    keywords            : List of faculty-defined keywords / expected steps.
    question_type       : One of VALID_QUESTION_TYPES from db_models.
    reference_answer    : Assignment-level approved reference answer (may be None).
    question_text       : Assignment-level question text (may be None).
    ocr_confidence      : Float 0-100 from OCR/audio pipeline, or None for TEXT.
    """
    student_text: str
    criterion_id: str
    criterion_desc: str
    max_marks: float
    keywords: List[str]
    question_type: str
    reference_answer: Optional[str]
    question_text: Optional[str]
    ocr_confidence: Optional[float]


# ---------------------------------------------------------------------------
# Output contract
# ---------------------------------------------------------------------------

class EvidenceDict(TypedDict, total=False):
    """
    Evidence object attached to a criterion result.

    For DESCRIPTIVE: sentence_id, text, similarity, entailment, contradiction, status.
    For MATHEMATICAL / WORKFLOW / STRUCTURED: text and status are mandatory;
      all numeric fields default to 0.0; sentence_id defaults to 0.
    """
    sentence_id: int
    sentence_ids: List[int]
    text: str
    similarity: float
    entailment: float
    contradiction: float
    status: str
    supporting_sentences: List[Dict[str, Any]]


class CriterionResult(TypedDict):
    """
    The dict shape every evaluator must return for a single criterion.

    Fields marked (PS6) are populated by the existing EvaluationEngine and must
    remain present and correctly typed so existing DB persistence, schemas, and
    reports continue to work.

    Fields marked (new) are Phase 2 additions stored in the new DB columns.
    """
    # --- Core fields (PS6, required by DB schema) ---
    criterion_id: str                    # RubricCriterion.id
    description: str                     # RubricCriterion.description
    criterion_name: str                  # Same as description (PS6 compat)
    max_marks: float
    awarded_marks: float                 # 0.0 for NOT_IMPLEMENTED / OCR_REVIEW_REQUIRED
    semantic_score: float                # 0.0 for non-descriptive evaluators
    entailment_score: float              # 0.0 for non-descriptive evaluators
    contradiction_probability: float     # 0.0 for non-descriptive evaluators
    lexical_score: float                 # 0.0 for non-descriptive evaluators
    status: str                          # See STATUS_* constants below
    evidence: Optional[EvidenceDict]
    missing_concepts: List[str]
    keyword_stuffing_detected: bool      # Always False for non-descriptive
    feedback: str                        # Non-empty human-readable string

    # --- Extended fields (new, Phase 2+) ---
    evaluator_type: str                  # Mirrors question_type; stored in DB
    evidence_strength: float             # 0.0 for non-descriptive
    scoring_reason: str                  # Human-readable scoring rationale
    improvement_suggestion: str
    contradiction_detail: Optional[str]
    supporting_evidence: Optional[str]   # Plain-text best evidence sentence

    # --- OCR safety flag (new) ---
    ocr_review_required: bool            # True when ocr_confidence < threshold


# ---------------------------------------------------------------------------
# Status constants
# ---------------------------------------------------------------------------

# Existing PS6 statuses — must not be changed.
STATUS_ENTAILED    = "ENTAILED"
STATUS_PARTIAL     = "PARTIAL"
STATUS_CONTRADICTED = "CONTRADICTED"
STATUS_UNSUPPORTED = "UNSUPPORTED"
STATUS_REFERENCE_REVIEW_REQUIRED = "REFERENCE_REVIEW_REQUIRED"

# Phase 2 statuses for unimplemented evaluators.
# NOT_IMPLEMENTED   : evaluator exists in the router but has no scoring logic yet.
# OCR_REVIEW_REQUIRED: OCR confidence below threshold; human must verify text first.
STATUS_NOT_IMPLEMENTED     = "NOT_IMPLEMENTED"
STATUS_OCR_REVIEW_REQUIRED = "OCR_REVIEW_REQUIRED"

# Phase 3 statuses for the mathematical evaluator.
# MATHEMATICAL_EVALUATED      : scoring completed by MathematicalEvaluator.
# MATHEMATICAL_REVIEW_REQUIRED: evaluator ran but confidence is too low to trust result.
# MATHEMATICAL_UNAPPROVED_REF : reference answer not PS2-approved; scoring blocked.
STATUS_MATHEMATICAL_EVALUATED       = "MATHEMATICAL_EVALUATED"
STATUS_MATHEMATICAL_REVIEW_REQUIRED = "MATHEMATICAL_REVIEW_REQUIRED"
STATUS_MATHEMATICAL_UNAPPROVED_REF  = "MATHEMATICAL_UNAPPROVED_REF"

# All statuses the system may produce.
ALL_STATUSES = {
    STATUS_ENTAILED,
    STATUS_PARTIAL,
    STATUS_CONTRADICTED,
    STATUS_UNSUPPORTED,
    STATUS_REFERENCE_REVIEW_REQUIRED,
    STATUS_NOT_IMPLEMENTED,
    STATUS_OCR_REVIEW_REQUIRED,
}

# OCR confidence threshold below which evaluation is suspended pending human review.
# Matches ParserService.LOW_CONFIDENCE_THRESHOLD (50.0) used in parser_service.py.
OCR_CONFIDENCE_THRESHOLD = 50.0
