"""
evaluator_router.py
===================
Phase 3: Per-question evaluation routing.

Routing rules
-------------
DESCRIPTIVE  → EvaluationEngine.evaluate_submission() called exactly as before.
               Zero changes to PS6 scoring, NLI, semantic similarity, PS2 gate,
               contradiction guardrails, confidence, or feedback.

MATHEMATICAL → MathematicalEvaluator.evaluate() — SymPy-based symbolic/numerical
               evaluation. PS2 approval gate enforced. OCR safety gate enforced.

WORKFLOW     → NOT_IMPLEMENTED (Phase 4). Returns HUMAN_REVIEW_REQUIRED result.
STRUCTURED   → NOT_IMPLEMENTED (Phase 5). Returns HUMAN_REVIEW_REQUIRED result.

Unknown type → Treated as DESCRIPTIVE with a warning logged. This ensures any
               legacy record whose question_type column is NULL or empty still
               routes through the existing PS6 engine unchanged.

Per-question routing (Phase 3)
-------------------------------
EvaluatorRouter.route() now accepts a `criteria_question_map` parameter that
maps each criterion_id to its question_type. When provided, each criterion is
routed independently. This supports mixed-type assignments (e.g. Q1=DESCRIPTIVE,
Q2=MATHEMATICAL).

For backward compatibility, if `criteria_question_map` is not provided (or is
empty), the router falls back to the Phase 2 behaviour: all criteria use the
single `question_type` parameter.

Mixed-type assignment handling
-------------------------------
When an assignment has both DESCRIPTIVE and MATHEMATICAL criteria:
1. DESCRIPTIVE criteria are grouped and evaluated together by EvaluationEngine
   (preserving the multi-criterion context that PS6 relies on).
2. MATHEMATICAL criteria are evaluated individually by MathematicalEvaluator.
3. Results are merged back in the original criterion order.
4. ConfidenceEngine is called only on DESCRIPTIVE criteria to avoid score skew.

OCR safety
----------
For non-DESCRIPTIVE types, if ocr_confidence is below OCR_CONFIDENCE_THRESHOLD
the router returns OCR_REVIEW_REQUIRED instead of attempting evaluation.

For DESCRIPTIVE questions the OCR check is NOT applied here — the existing PS6
engine already handles low-confidence text via the confidence engine's review_required
flag, and we must not alter that behaviour.

PS2 gate
--------
The PS2 reliability gate inside EvaluationEngine is NOT bypassed for DESCRIPTIVE
questions. For MATHEMATICAL questions, the PS2 approval state is passed to
MathematicalEvaluator which enforces it independently.
"""

import time
from typing import Any, Dict, List, Optional

from app.core.logging_config import logger
from app.models.db_models import (
    QUESTION_TYPE_DESCRIPTIVE,
    QUESTION_TYPE_MATHEMATICAL,
    QUESTION_TYPE_WORKFLOW,
    QUESTION_TYPE_STRUCTURED,
    VALID_QUESTION_TYPES,
)
from app.services.evaluator_contracts import (
    OCR_CONFIDENCE_THRESHOLD,
    STATUS_NOT_IMPLEMENTED,
    STATUS_OCR_REVIEW_REQUIRED,
    CriterionResult,
    EvaluatorInput,
)


# ---------------------------------------------------------------------------
# Internal helpers (unchanged from Phase 2)
# ---------------------------------------------------------------------------

def _not_implemented_result(inp: EvaluatorInput) -> CriterionResult:
    return {
        "criterion_id": inp["criterion_id"],
        "description": inp["criterion_desc"],
        "criterion_name": inp["criterion_desc"],
        "max_marks": inp["max_marks"],
        "awarded_marks": 0.0,
        "semantic_score": 0.0,
        "entailment_score": 0.0,
        "contradiction_probability": 0.0,
        "lexical_score": 0.0,
        "status": STATUS_NOT_IMPLEMENTED,
        "evidence": None,
        "missing_concepts": inp["keywords"],
        "keyword_stuffing_detected": False,
        "feedback": (
            f"Automated evaluation for question type '{inp['question_type']}' is not yet "
            f"available. This criterion requires manual review by the instructor. "
            f"No marks have been awarded automatically."
        ),
        "evaluator_type": inp["question_type"],
        "evidence_strength": 0.0,
        "scoring_reason": f"Evaluator for type '{inp['question_type']}' is not implemented in this phase.",
        "improvement_suggestion": "Await instructor manual review.",
        "contradiction_detail": None,
        "supporting_evidence": None,
        "ocr_review_required": False,
    }


def _ocr_review_result(inp: EvaluatorInput) -> CriterionResult:
    conf = inp.get("ocr_confidence")
    return {
        "criterion_id": inp["criterion_id"],
        "description": inp["criterion_desc"],
        "criterion_name": inp["criterion_desc"],
        "max_marks": inp["max_marks"],
        "awarded_marks": 0.0,
        "semantic_score": 0.0,
        "entailment_score": 0.0,
        "contradiction_probability": 0.0,
        "lexical_score": 0.0,
        "status": STATUS_OCR_REVIEW_REQUIRED,
        "evidence": None,
        "missing_concepts": inp["keywords"],
        "keyword_stuffing_detected": False,
        "feedback": (
            f"OCR extraction confidence is low ({conf:.1f}% < {OCR_CONFIDENCE_THRESHOLD:.0f}% threshold). "
            f"The extracted text may contain errors that would produce incorrect marks for a "
            f"'{inp['question_type']}' question. Please review the extracted text and re-submit, "
            f"or ask the instructor to mark this criterion manually."
        ),
        "evaluator_type": inp["question_type"],
        "evidence_strength": 0.0,
        "scoring_reason": f"OCR confidence {conf:.1f}% is below the {OCR_CONFIDENCE_THRESHOLD:.0f}% threshold.",
        "improvement_suggestion": "Resubmit with a clearer scan or typed answer.",
        "contradiction_detail": None,
        "supporting_evidence": None,
        "ocr_review_required": True,
    }


def _build_not_implemented_eval_result(
    rubric_criteria: List[Dict[str, Any]],
    question_type: str,
    ocr_confidence: Optional[float],
    start_time: float,
) -> Dict[str, Any]:
    criteria_results: List[CriterionResult] = []
    max_score = 0.0

    for crit in rubric_criteria:
        crit_max = float(crit.get("max_marks", 1.0))
        max_score += crit_max

        inp: EvaluatorInput = {
            "student_text": "",
            "criterion_id": str(crit.get("id", "")),
            "criterion_desc": str(crit.get("description", "")),
            "max_marks": crit_max,
            "keywords": crit.get("keywords", []),
            "question_type": question_type,
            "reference_answer": None,
            "question_text": None,
            "ocr_confidence": ocr_confidence,
        }

        low_ocr = ocr_confidence is not None and ocr_confidence < OCR_CONFIDENCE_THRESHOLD
        criteria_results.append(_ocr_review_result(inp) if low_ocr else _not_implemented_result(inp))

    processing_time = round(time.time() - start_time, 4)

    if ocr_confidence is not None and ocr_confidence < OCR_CONFIDENCE_THRESHOLD:
        summary = (
            f"OCR_REVIEW_REQUIRED: Extraction confidence ({ocr_confidence:.1f}%) is below "
            f"the {OCR_CONFIDENCE_THRESHOLD:.0f}% threshold. All criteria require manual review."
        )
    else:
        summary = (
            f"NOT_IMPLEMENTED: Automated evaluation for question type '{question_type}' "
            f"is not yet available. All criteria require manual instructor review. "
            f"No marks have been awarded automatically."
        )

    return {
        "total_score": 0.0,
        "max_score": round(max_score, 2),
        "percentage": 0.0,
        "processing_time": processing_time,
        "sentences": [],
        "criteria": list(criteria_results),
        "diagnostic_summary": summary,
        "reliability": {
            "score": 1.0,
            "status": "NOT_APPLICABLE",
            "issues": [
                f"PS2 reliability gate is not applied for question type '{question_type}'."
            ],
        },
        "confidence": {
            "confidence_score": 0.0,
            "confidence_level": "LOW",
            "review_required": True,
            "reasons": [summary],
        },
    }


# ---------------------------------------------------------------------------
# Public router
# ---------------------------------------------------------------------------

class EvaluatorRouter:
    """
    Routes an evaluation request to the correct evaluator based on question_type.

    Phase 3 adds:
    - Per-question routing via `criteria_question_map`
    - MATHEMATICAL → MathematicalEvaluator (active)
    - Mixed-type assignment support

    The returned dict is identical in shape to EvaluationEngine.evaluate_submission()
    so all downstream DB persistence, schema serialisation, and report generation
    continue to work without modification.
    """

    def route(
        self,
        question_type: Optional[str],
        student_text: str,
        rubric_criteria: List[Dict[str, Any]],
        question: Optional[str] = None,
        reference_answer: Optional[str] = None,
        duplicate_score: float = 0.0,
        duplicate_type: str = "ORIGINAL",
        reference_approved: bool = False,
        ocr_confidence: Optional[float] = None,
        # Phase 3: per-criterion question type map.
        # Keys are criterion_id strings; values are question_type strings.
        # When provided, each criterion is routed independently.
        criteria_question_map: Optional[Dict[str, str]] = None,
        # Phase 3: per-question reference answers and approval states.
        # Keys are question_type strings (or criterion_id for per-criterion).
        question_reference_answers: Optional[Dict[str, str]] = None,
        question_approval_states: Optional[Dict[str, bool]] = None,
    ) -> Dict[str, Any]:
        """
        Route the evaluation to the correct engine(s).

        Returns a dict with the same shape as EvaluationEngine.evaluate_submission().
        """
        start_time = time.time()

        # Normalise: NULL / empty / unknown → DESCRIPTIVE with a warning.
        resolved_type = (question_type or QUESTION_TYPE_DESCRIPTIVE).strip().upper()
        if resolved_type not in VALID_QUESTION_TYPES:
            logger.warning(
                "EvaluatorRouter: unknown question_type '%s' — falling back to DESCRIPTIVE.",
                question_type,
            )
            resolved_type = QUESTION_TYPE_DESCRIPTIVE

        # ------------------------------------------------------------------
        # If no per-criterion map is provided, use the single question_type
        # for all criteria (Phase 2 backward-compatible behaviour).
        # ------------------------------------------------------------------
        if not criteria_question_map:
            return self._route_uniform(
                resolved_type=resolved_type,
                student_text=student_text,
                rubric_criteria=rubric_criteria,
                question=question,
                reference_answer=reference_answer,
                duplicate_score=duplicate_score,
                duplicate_type=duplicate_type,
                reference_approved=reference_approved,
                ocr_confidence=ocr_confidence,
                start_time=start_time,
            )

        # ------------------------------------------------------------------
        # Per-criterion routing: split criteria by their question type,
        # evaluate each group, then merge results in original order.
        # ------------------------------------------------------------------
        return self._route_per_criterion(
            criteria_question_map=criteria_question_map,
            student_text=student_text,
            rubric_criteria=rubric_criteria,
            question=question,
            reference_answer=reference_answer,
            duplicate_score=duplicate_score,
            duplicate_type=duplicate_type,
            reference_approved=reference_approved,
            ocr_confidence=ocr_confidence,
            question_reference_answers=question_reference_answers or {},
            question_approval_states=question_approval_states or {},
            start_time=start_time,
        )

    # ------------------------------------------------------------------
    # Uniform routing (all criteria share one question_type)
    # ------------------------------------------------------------------

    def _route_uniform(
        self,
        resolved_type: str,
        student_text: str,
        rubric_criteria: List[Dict[str, Any]],
        question: Optional[str],
        reference_answer: Optional[str],
        duplicate_score: float,
        duplicate_type: str,
        reference_approved: bool,
        ocr_confidence: Optional[float],
        start_time: float,
    ) -> Dict[str, Any]:

        # DESCRIPTIVE → existing PS6 engine, called exactly as before.
        if resolved_type == QUESTION_TYPE_DESCRIPTIVE:
            from app.services.evaluation_engine import EvaluationEngine as _EvaluationEngine
            engine = _EvaluationEngine()
            result = engine.evaluate_submission(
                student_text=student_text,
                rubric_criteria=rubric_criteria,
                question=question,
                reference_answer=reference_answer,
                duplicate_score=duplicate_score,
                duplicate_type=duplicate_type,
                reference_approved=reference_approved,
            )
            for c in result.get("criteria", []):
                c["evaluator_type"] = QUESTION_TYPE_DESCRIPTIVE
            return result

        # MATHEMATICAL → MathematicalEvaluator (Phase 3, active).
        if resolved_type == QUESTION_TYPE_MATHEMATICAL:
            return self._run_mathematical(
                student_text=student_text,
                rubric_criteria=rubric_criteria,
                question=question,
                reference_answer=reference_answer,
                reference_approved=reference_approved,
                ocr_confidence=ocr_confidence,
            )

        # WORKFLOW / STRUCTURED → NOT_IMPLEMENTED.
        logger.info(
            "EvaluatorRouter: question_type='%s' — returning NOT_IMPLEMENTED result.",
            resolved_type,
        )
        return _build_not_implemented_eval_result(
            rubric_criteria=rubric_criteria,
            question_type=resolved_type,
            ocr_confidence=ocr_confidence,
            start_time=start_time,
        )

    # ------------------------------------------------------------------
    # Per-criterion routing (mixed-type assignments)
    # ------------------------------------------------------------------

    def _route_per_criterion(
        self,
        criteria_question_map: Dict[str, str],
        student_text: str,
        rubric_criteria: List[Dict[str, Any]],
        question: Optional[str],
        reference_answer: Optional[str],
        duplicate_score: float,
        duplicate_type: str,
        reference_approved: bool,
        ocr_confidence: Optional[float],
        question_reference_answers: Dict[str, str],
        question_approval_states: Dict[str, bool],
        start_time: float,
    ) -> Dict[str, Any]:
        """
        Route each criterion to its own evaluator based on criteria_question_map.
        Merge results and compute aggregate scores.
        """
        # Separate criteria by type
        descriptive_criteria = []
        mathematical_criteria = []
        other_criteria: Dict[str, List[Dict[str, Any]]] = {}

        for crit in rubric_criteria:
            crit_id = str(crit.get("id", ""))
            qtype = criteria_question_map.get(crit_id, QUESTION_TYPE_DESCRIPTIVE)
            qtype = (qtype or QUESTION_TYPE_DESCRIPTIVE).strip().upper()
            if qtype not in VALID_QUESTION_TYPES:
                qtype = QUESTION_TYPE_DESCRIPTIVE

            if qtype == QUESTION_TYPE_DESCRIPTIVE:
                descriptive_criteria.append(crit)
            elif qtype == QUESTION_TYPE_MATHEMATICAL:
                mathematical_criteria.append(crit)
            else:
                other_criteria.setdefault(qtype, []).append(crit)

        # Evaluate each group
        all_criterion_results: Dict[str, Dict[str, Any]] = {}

        # --- DESCRIPTIVE group ---
        if descriptive_criteria:
            from app.services.evaluation_engine import EvaluationEngine as _EvaluationEngine
            engine = _EvaluationEngine()
            desc_result = engine.evaluate_submission(
                student_text=student_text,
                rubric_criteria=descriptive_criteria,
                question=question,
                reference_answer=reference_answer,
                duplicate_score=duplicate_score,
                duplicate_type=duplicate_type,
                reference_approved=reference_approved,
            )
            for c in desc_result.get("criteria", []):
                c["evaluator_type"] = QUESTION_TYPE_DESCRIPTIVE
                all_criterion_results[c["criterion_id"]] = c
            desc_reliability = desc_result.get("reliability", {})
            desc_confidence_criteria = desc_result.get("criteria", [])
        else:
            desc_reliability = {"score": 1.0, "status": "RELIABLE", "issues": []}
            desc_confidence_criteria = []

        # --- MATHEMATICAL group ---
        if mathematical_criteria:
            # Determine reference answer and approval state for mathematical criteria
            # Use the first mathematical criterion's question_id to look up the answer
            math_ref = question_reference_answers.get(
                QUESTION_TYPE_MATHEMATICAL, reference_answer
            )
            math_approved = question_approval_states.get(
                QUESTION_TYPE_MATHEMATICAL, reference_approved
            )
            math_result = self._run_mathematical(
                student_text=student_text,
                rubric_criteria=mathematical_criteria,
                question=question,
                reference_answer=math_ref,
                reference_approved=math_approved,
                ocr_confidence=ocr_confidence,
            )
            for c in math_result.get("criteria", []):
                all_criterion_results[c["criterion_id"]] = c

        # --- NOT_IMPLEMENTED groups ---
        for qtype, crits in other_criteria.items():
            ni_result = _build_not_implemented_eval_result(
                rubric_criteria=crits,
                question_type=qtype,
                ocr_confidence=ocr_confidence,
                start_time=start_time,
            )
            for c in ni_result.get("criteria", []):
                all_criterion_results[c["criterion_id"]] = c

        # Reconstruct criteria in original order
        merged_criteria = []
        total_score = 0.0
        max_score = 0.0
        for crit in rubric_criteria:
            crit_id = str(crit.get("id", ""))
            c_result = all_criterion_results.get(crit_id)
            if c_result:
                merged_criteria.append(c_result)
                total_score += float(c_result.get("awarded_marks", 0.0))
                max_score += float(c_result.get("max_marks", crit.get("max_marks", 1.0)))
            else:
                # Fallback: should not happen
                max_score += float(crit.get("max_marks", 1.0))

        total_score = round(min(max_score, max(0.0, total_score)), 2)
        percentage = round((total_score / max_score * 100.0), 2) if max_score > 0 else 0.0
        processing_time = round(time.time() - start_time, 4)

        # Confidence: computed only from DESCRIPTIVE criteria to avoid skew
        from app.services.confidence_engine import ConfidenceEngine
        if desc_confidence_criteria:
            conf_info = ConfidenceEngine().compute(
                evaluated_criteria=desc_confidence_criteria,
                reliability_score=desc_reliability.get("score", 1.0),
                duplicate_score=duplicate_score,
                duplicate_type=duplicate_type,
            )
        else:
            # All criteria are non-DESCRIPTIVE; use a simple confidence signal
            auto_eval = sum(
                1 for c in merged_criteria
                if c.get("status") not in (
                    STATUS_NOT_IMPLEMENTED, STATUS_OCR_REVIEW_REQUIRED
                )
            )
            n = len(merged_criteria)
            frac = auto_eval / n if n > 0 else 0.0
            conf_info = {
                "confidence_score": round(frac * 0.85, 4),
                "confidence_level": "HIGH" if frac >= 0.8 else ("MEDIUM" if frac >= 0.5 else "LOW"),
                "review_required": frac < 0.8,
                "reasons": [f"Mixed-type assignment: {auto_eval}/{n} criteria auto-evaluated."],
            }

        n_types = (
            (1 if descriptive_criteria else 0)
            + (1 if mathematical_criteria else 0)
            + len(other_criteria)
        )
        summary = (
            f"Mixed-type evaluation complete ({n_types} evaluator type(s)). "
            f"Score: {total_score}/{max_score} ({percentage}%)."
        )

        return {
            "total_score": total_score,
            "max_score": round(max_score, 2),
            "percentage": percentage,
            "processing_time": processing_time,
            "sentences": [],
            "criteria": merged_criteria,
            "diagnostic_summary": summary,
            "reliability": desc_reliability,
            "confidence": conf_info,
        }

    # ------------------------------------------------------------------
    # Mathematical evaluator dispatch
    # ------------------------------------------------------------------

    def _run_mathematical(
        self,
        student_text: str,
        rubric_criteria: List[Dict[str, Any]],
        question: Optional[str],
        reference_answer: Optional[str],
        reference_approved: bool,
        ocr_confidence: Optional[float],
    ) -> Dict[str, Any]:
        """
        Dispatch to MathematicalEvaluator. Handles ImportError gracefully.
        """
        try:
            from app.services.mathematical_evaluator import MathematicalEvaluator
            evaluator = MathematicalEvaluator()
            result = evaluator.evaluate(
                student_text=student_text,
                rubric_criteria=rubric_criteria,
                reference_answer=reference_answer,
                question_text=question,
                reference_approved=reference_approved,
                ocr_confidence=ocr_confidence,
            )
            return result
        except ImportError as exc:
            logger.error("MathematicalEvaluator import failed: %s", exc)
            return _build_not_implemented_eval_result(
                rubric_criteria=rubric_criteria,
                question_type=QUESTION_TYPE_MATHEMATICAL,
                ocr_confidence=ocr_confidence,
                start_time=time.time(),
            )
