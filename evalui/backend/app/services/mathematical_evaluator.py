"""
mathematical_evaluator.py
=========================
Phase 3: Safe symbolic and numerical evaluation of mathematical answers.

Design principles
-----------------
1. Never uses Python eval() or exec(). All parsing goes through SymPy's
   sympify() with a restricted local namespace.
2. Never fabricates marks. Marks are awarded only when the faculty rubric
   criterion explicitly supports them.
3. Never applies descriptive NLI or semantic similarity to mathematical
   expressions.
4. PS2 approval gate: if the AssessmentQuestion.review_status is not
   "APPROVED", scoring is blocked and MATHEMATICAL_UNAPPROVED_REF is returned.
5. OCR safety: if ocr_confidence < OCR_CONFIDENCE_THRESHOLD, scoring is
   suspended and OCR_REVIEW_REQUIRED is returned.
6. Returns a result dict whose shape is a strict superset of the PS6
   CriterionResult contract so existing DB persistence, schemas, and
   report_service.py continue to work without modification.

Supported mathematical forms
-----------------------------
- Integers, decimals, fractions (1/2, 3/4)
- Negative numbers
- Basic algebraic expressions (x + 1, 2*x**2 - 3)
- Equivalent forms: 0.5 == 1/2, x**2 == x*x
- Units: checked when the criterion description or keywords mention a unit
- Step-by-step working: each rubric criterion is treated as one step;
  the student answer is searched for evidence of that step

Limitations (documented, not hidden)
--------------------------------------
- Trigonometric / calculus expressions are parsed but not deeply simplified
- Handwritten OCR ambiguities (e.g. 'x' vs multiplication sign) may cause
  parse failures → MATHEMATICAL_REVIEW_REQUIRED
- Matrix / vector notation is not supported in Phase 3
- Implicit multiplication (2x) is not supported; student must write 2*x
"""

import re
from typing import Any, Dict, List, Optional, Tuple

from app.core.logging_config import logger
from app.services.evaluator_contracts import (
    OCR_CONFIDENCE_THRESHOLD,
    STATUS_MATHEMATICAL_EVALUATED,
    STATUS_MATHEMATICAL_REVIEW_REQUIRED,
    STATUS_MATHEMATICAL_UNAPPROVED_REF,
    STATUS_OCR_REVIEW_REQUIRED,
)

# ---------------------------------------------------------------------------
# SymPy import — lazy so the module can be imported even if sympy is not yet
# installed (the router will catch the ImportError and return NOT_IMPLEMENTED).
# ---------------------------------------------------------------------------
try:
    import sympy
    from sympy import (
        sympify,
        simplify,
        Rational,
        Symbol,
        N as sympy_N,
        SympifyError,
    )
    from sympy.parsing.sympy_parser import (
        parse_expr,
        standard_transformations,
        implicit_multiplication_application,
    )
    _SYMPY_AVAILABLE = True
except ImportError:  # pragma: no cover
    _SYMPY_AVAILABLE = False

# Numerical tolerance for floating-point comparisons (configurable per criterion).
DEFAULT_TOLERANCE = 1e-6

# Maximum length of a student expression string we will attempt to parse.
# Prevents DoS via extremely long inputs.
MAX_EXPR_LENGTH = 500

# Common unit strings recognised in criterion descriptions / keywords.
# Extend this list as needed; matching is case-insensitive.
_KNOWN_UNITS = [
    "m", "km", "cm", "mm", "kg", "g", "mg", "s", "ms", "min", "h",
    "n", "j", "kj", "mj", "w", "kw", "mw", "pa", "kpa", "mpa",
    "a", "ma", "v", "mv", "kv", "ohm", "f", "uf", "nf",
    "mol", "l", "ml", "k", "c", "f",  # temperature
    "m/s", "km/h", "m/s^2", "m/s²",
    "rad", "deg", "°",
]

# Regex that matches a number followed by an optional unit.
_ANSWER_WITH_UNIT_RE = re.compile(
    r"([-+]?\s*\d+(?:[.,]\d+)?(?:\s*/\s*\d+)?)"  # number or fraction
    r"\s*"
    r"([a-zA-Z°/^²³µ]+(?:\s*/\s*[a-zA-Z²³]+)?)?",  # optional unit
    re.IGNORECASE,
)

# Unsafe SymPy names that must never appear in student input.
_BLOCKED_NAMES = {
    "__import__", "open", "exec", "eval", "compile", "globals", "locals",
    "getattr", "setattr", "delattr", "hasattr", "vars", "dir",
    "os", "sys", "subprocess", "socket", "importlib",
}


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _is_safe_expression(expr_str: str) -> bool:
    """Return False if the expression string contains any blocked identifier."""
    lower = expr_str.lower()
    for name in _BLOCKED_NAMES:
        if name in lower:
            return False
    # Reject anything that looks like a Python dunder
    if re.search(r"__\w+__", expr_str):
        return False
    return True


def _parse_expression(expr_str: str) -> Tuple[Optional[Any], Optional[str]]:
    """
    Safely parse a mathematical expression string using SymPy.

    Returns (sympy_expr, None) on success.
    Returns (None, error_message) on failure.

    Never calls eval() or exec().
    """
    if not _SYMPY_AVAILABLE:
        return None, "SymPy is not installed."

    if not expr_str or not expr_str.strip():
        return None, "Empty expression."

    cleaned = expr_str.strip()
    if len(cleaned) > MAX_EXPR_LENGTH:
        return None, f"Expression too long ({len(cleaned)} chars > {MAX_EXPR_LENGTH} limit)."

    if not _is_safe_expression(cleaned):
        return None, "Expression contains unsafe identifiers."

    # Replace common OCR artefacts before parsing
    cleaned = cleaned.replace("×", "*").replace("÷", "/").replace("^", "**")
    # Replace unicode superscripts
    cleaned = cleaned.replace("²", "**2").replace("³", "**3")
    # Normalise decimal comma to decimal point
    cleaned = re.sub(r"(\d),(\d)", r"\1.\2", cleaned)

    try:
        transformations = standard_transformations + (implicit_multiplication_application,)
        expr = parse_expr(cleaned, transformations=transformations, evaluate=True)
        return expr, None
    except (SympifyError, TypeError, ValueError, AttributeError, RecursionError) as exc:
        return None, f"Parse error: {exc}"
    except Exception as exc:  # pragma: no cover
        return None, f"Unexpected parse error: {exc}"


def _expressions_equivalent(
    student_expr: Any,
    reference_expr: Any,
    tolerance: float = DEFAULT_TOLERANCE,
) -> bool:
    """
    Return True if student_expr and reference_expr are mathematically equivalent.

    Strategy:
    1. Try symbolic simplification: simplify(student - reference) == 0.
    2. Fall back to numerical evaluation at a test point if symbolic fails.
    """
    if not _SYMPY_AVAILABLE:
        return False
    try:
        diff = simplify(student_expr - reference_expr)
        if diff == 0:
            return True
        # Numerical fallback: evaluate with distinct test values per free symbol
        free = diff.free_symbols
        if not free:
            val = float(sympy_N(diff))
            return abs(val) < tolerance
        # Assign distinct rational values per symbol so distinct variables cannot cancel
        test_point = {
            sym: sympy.Rational(123456789 + idx * 104729, 100000000)
            for idx, sym in enumerate(sorted(free, key=lambda s: s.name))
        }
        val = float(sympy_N(diff.subs(test_point)))
        return abs(val) < tolerance
    except Exception:
        return False


def _extract_unit(text: str) -> Optional[str]:
    """
    Extract the unit from a text string like '9.8 m/s²' → 'm/s²'.
    Returns None if no recognisable unit is found.
    """
    m = _ANSWER_WITH_UNIT_RE.search(text.strip())
    if m and m.group(2):
        unit = m.group(2).strip().lower()
        if unit in _KNOWN_UNITS or "/" in unit:
            return unit
    return None


def _criterion_requires_unit(criterion_desc: str, keywords: List[str]) -> Optional[str]:
    """
    Return the expected unit string if the criterion description or keywords
    mention a unit, otherwise return None.

    Looks for patterns like 'in metres', 'unit: kg', 'answer in m/s'.
    """
    combined = (criterion_desc + " " + " ".join(keywords)).lower()
    # Explicit unit keyword patterns
    unit_patterns = [
        r"in\s+([a-zA-Z°/^²³µ]+(?:\s*/\s*[a-zA-Z²³]+)?)",
        r"unit[s]?\s*[:\-=]\s*([a-zA-Z°/^²³µ]+(?:\s*/\s*[a-zA-Z²³]+)?)",
        r"answer\s+in\s+([a-zA-Z°/^²³µ]+(?:\s*/\s*[a-zA-Z²³]+)?)",
    ]
    for pat in unit_patterns:
        m = re.search(pat, combined)
        if m:
            unit = m.group(1).strip().lower()
            if unit in _KNOWN_UNITS or "/" in unit:
                return unit
    return None


_FINAL_ANSWER_CRITERION_RE = re.compile(
    r"\bfinal\s+(?:answer|result|value|solution|output)\b"
    r"|^\s*(?:correct|exact|numerical|stated)?\s*answer\b",
    re.IGNORECASE,
)


def _is_final_answer_criterion(criterion_desc: str) -> bool:
    """Return True when a rubric criterion explicitly evaluates the final answer."""
    return bool(_FINAL_ANSWER_CRITERION_RE.search(criterion_desc or ""))


def _find_step_evidence(
    student_text: str,
    criterion_desc: str,
    keywords: List[str],
) -> Tuple[bool, str]:
    """
    Search the student answer for evidence of a mathematical step described
    by criterion_desc and keywords.

    Returns (found: bool, evidence_text: str).

    Strategy:
    - Extract all numeric tokens from the criterion description.
    - Check if those numbers appear in the student answer.
    - Check if any keyword appears in the student answer (case-insensitive).
    - Try to parse any expression in the criterion description and check if
      an equivalent expression appears in the student answer.
    """
    student_lower = student_text.lower()
    crit_lower = criterion_desc.lower()

    # Keyword presence check
    for kw in keywords:
        if kw.lower() in student_lower:
            return True, f"Keyword '{kw}' found in student answer."

    # Numeric token check: numbers from the criterion should appear in the answer
    # as standalone numbers (e.g. '5' must not match inside '15').
    crit_numbers = re.findall(r"(?<!\d)\d+(?:\.\d+)?(?!\d)", crit_lower)
    if crit_numbers:
        student_numbers = set(re.findall(r"(?<!\d)\d+(?:\.\d+)?(?!\d)", student_text))
        found_nums = [n for n in crit_numbers if n in student_numbers]
        if len(found_nums) >= max(1, len(crit_numbers) // 2):
            return True, f"Numeric values {found_nums} found in student answer."

    # Expression equivalence check: try to parse the criterion description
    # as an expression and look for it in the student answer
    crit_expr, _ = _parse_expression(criterion_desc)
    if crit_expr is not None:
        # Extract candidate expressions from student text (split on =, newlines, etc.)
        candidates = re.split(r"[=\n;,]", student_text)
        for candidate in candidates:
            candidate = candidate.strip()
            if not candidate:
                continue
            s_expr, _ = _parse_expression(candidate)
            if s_expr is not None and _expressions_equivalent(s_expr, crit_expr):
                return True, f"Expression '{candidate}' matches criterion."

    return False, ""


# ---------------------------------------------------------------------------
# Public evaluator
# ---------------------------------------------------------------------------

class MathematicalEvaluator:
    """
    Evaluates a student's mathematical answer against faculty-defined rubric
    criteria using SymPy symbolic/numerical comparison.

    Called by EvaluatorRouter for MATHEMATICAL question types.
    Returns a list of CriterionResult-shaped dicts compatible with the
    existing PS6 contract.
    """

    def evaluate(
        self,
        student_text: str,
        rubric_criteria: List[Dict[str, Any]],
        reference_answer: Optional[str],
        question_text: Optional[str],
        reference_approved: bool,
        ocr_confidence: Optional[float],
        tolerance: float = DEFAULT_TOLERANCE,
    ) -> Dict[str, Any]:
        """
        Evaluate a mathematical submission.

        Parameters
        ----------
        student_text      : Full plain-text student answer (post-OCR).
        rubric_criteria   : List of criterion dicts from the assignment rubric.
        reference_answer  : Faculty-approved reference answer text.
        question_text     : The question prompt (used for context only).
        reference_approved: True if AssessmentQuestion.review_status == "APPROVED".
        ocr_confidence    : Float 0-100 or None for TEXT submissions.
        tolerance         : Numerical tolerance for floating-point comparisons.

        Returns
        -------
        Dict with the same top-level shape as EvaluationEngine.evaluate_submission().
        """
        import time
        start = time.time()

        max_score = sum(float(c.get("max_marks", 1.0)) for c in rubric_criteria)

        # --- PS2 gate: block if reference answer not approved ---
        if not reference_approved:
            return self._blocked_result(
                rubric_criteria=rubric_criteria,
                max_score=max_score,
                status=STATUS_MATHEMATICAL_UNAPPROVED_REF,
                reason="Mathematical reference answer has not been approved by faculty (PS2 gate). "
                       "No marks can be awarded until the reference answer is verified and approved.",
                start=start,
            )

        # --- OCR safety gate ---
        if ocr_confidence is not None and ocr_confidence < OCR_CONFIDENCE_THRESHOLD:
            return self._blocked_result(
                rubric_criteria=rubric_criteria,
                max_score=max_score,
                status=STATUS_OCR_REVIEW_REQUIRED,
                reason=(
                    f"OCR confidence ({ocr_confidence:.1f}%) is below the "
                    f"{OCR_CONFIDENCE_THRESHOLD:.0f}% threshold. Mathematical notation "
                    f"may have been misread. Please review the extracted text before scoring."
                ),
                start=start,
            )

        # --- SymPy availability gate ---
        if not _SYMPY_AVAILABLE:
            return self._blocked_result(
                rubric_criteria=rubric_criteria,
                max_score=max_score,
                status=STATUS_MATHEMATICAL_REVIEW_REQUIRED,
                reason="SymPy is not installed. Mathematical evaluation requires manual review.",
                start=start,
            )

        # --- Per-criterion evaluation ---
        criteria_results = []
        total_awarded = 0.0

        for crit in rubric_criteria:
            crit_result = self._evaluate_criterion(
                student_text=student_text,
                criterion=crit,
                reference_answer=reference_answer,
                tolerance=tolerance,
            )
            total_awarded += crit_result["awarded_marks"]
            criteria_results.append(crit_result)

        processing_time = round(time.time() - start, 4)
        total_awarded = round(min(max_score, max(0.0, total_awarded)), 2)
        percentage = round((total_awarded / max_score * 100.0), 2) if max_score > 0 else 0.0

        # Build diagnostic summary
        correct = sum(1 for c in criteria_results if c["status"] == STATUS_MATHEMATICAL_EVALUATED and c["awarded_marks"] >= c["max_marks"])
        partial = sum(1 for c in criteria_results if c["status"] == STATUS_MATHEMATICAL_EVALUATED and 0 < c["awarded_marks"] < c["max_marks"])
        review = sum(1 for c in criteria_results if c["status"] == STATUS_MATHEMATICAL_REVIEW_REQUIRED)
        summary = (
            f"Mathematical evaluation complete. "
            f"{correct}/{len(criteria_results)} criteria fully correct, "
            f"{partial} partially correct, "
            f"{review} requiring manual review. "
            f"Score: {total_awarded}/{max_score} ({percentage}%)."
        )

        # Confidence: based on fraction of criteria that could be auto-evaluated
        auto_evaluated = sum(1 for c in criteria_results if c["status"] == STATUS_MATHEMATICAL_EVALUATED)
        n = len(criteria_results)
        auto_fraction = auto_evaluated / n if n > 0 else 0.0
        if auto_fraction >= 0.8:
            conf_level, conf_score, review_req = "HIGH", 0.85, False
        elif auto_fraction >= 0.5:
            conf_level, conf_score, review_req = "MEDIUM", 0.60, False
        else:
            conf_level, conf_score, review_req = "LOW", 0.30, True

        if review > 0:
            review_req = True

        return {
            "total_score": total_awarded,
            "max_score": round(max_score, 2),
            "percentage": percentage,
            "processing_time": processing_time,
            "sentences": [],  # Mathematical answers don't use sentence segmentation
            "criteria": criteria_results,
            "diagnostic_summary": summary,
            "reliability": {
                "score": 1.0,
                "status": "RELIABLE",
                "issues": [],
            },
            "confidence": {
                "confidence_score": conf_score,
                "confidence_level": conf_level,
                "review_required": review_req,
                "reasons": [
                    f"Mathematical evaluator: {auto_evaluated}/{n} criteria auto-evaluated."
                ],
            },
        }

    def _evaluate_criterion(
        self,
        student_text: str,
        criterion: Dict[str, Any],
        reference_answer: Optional[str],
        tolerance: float,
    ) -> Dict[str, Any]:
        """
        Evaluate a single rubric criterion for a mathematical question.

        Tries in order:
        1. Final answer match (parse student answer and reference answer as expressions).
        2. Step evidence search (look for the criterion's expected step in the student text).
        3. Unit check (if the criterion requires a specific unit).

        Returns a CriterionResult-shaped dict.
        """
        crit_id = str(criterion.get("id", ""))
        crit_desc = str(criterion.get("description", ""))
        crit_max = float(criterion.get("max_marks", 1.0))
        keywords: List[str] = criterion.get("keywords", [])
        if isinstance(keywords, str):
            keywords = [k.strip() for k in keywords.split(",") if k.strip()]

        # Determine expected unit from criterion
        expected_unit = _criterion_requires_unit(crit_desc, keywords)

        # --- Attempt 1: Final answer comparison ---
        final_match, final_evidence, final_unit_ok, parse_error = self._check_final_answer(
            student_text=student_text,
            criterion_desc=crit_desc,
            reference_answer=reference_answer,
            expected_unit=expected_unit,
            tolerance=tolerance,
        )

        # --- Attempt 2: Step evidence search (working criteria only) ---
        # A final-answer criterion must not receive generic partial credit from
        # expected numbers or keywords appearing in earlier working lines when
        # the final answer itself did not match.
        is_final_criterion = _is_final_answer_criterion(crit_desc)
        if is_final_criterion:
            step_found, step_evidence = False, ""
        else:
            step_found, step_evidence = _find_step_evidence(student_text, crit_desc, keywords)

        # --- Scoring decision ---
        awarded = 0.0
        status = STATUS_MATHEMATICAL_REVIEW_REQUIRED
        feedback_parts = []
        review_reason = None

        if parse_error and not step_found:
            # Could not parse either the student answer or the reference answer
            status = STATUS_MATHEMATICAL_REVIEW_REQUIRED
            review_reason = parse_error
            feedback_parts.append(
                f"Could not automatically evaluate this criterion: {parse_error} "
                f"Manual review required."
            )
        elif final_match:
            # Full marks for correct final answer (subject to unit check)
            if expected_unit and not final_unit_ok:
                # Numerically correct but wrong/missing unit
                awarded = round(crit_max * 0.5, 2)  # half marks for missing unit
                status = STATUS_MATHEMATICAL_EVALUATED
                feedback_parts.append(
                    f"Correct numerical answer but incorrect or missing unit "
                    f"(expected '{expected_unit}'). Partial marks awarded."
                )
            else:
                awarded = crit_max
                status = STATUS_MATHEMATICAL_EVALUATED
                feedback_parts.append(
                    f"Correct answer. {final_evidence}"
                )
        elif step_found:
            # Partial credit for showing the correct step
            awarded = round(crit_max * 0.5, 2)
            status = STATUS_MATHEMATICAL_EVALUATED
            feedback_parts.append(
                f"Partial credit: correct working step identified. {step_evidence} "
                f"Final answer could not be verified automatically."
            )
        else:
            # No match found
            awarded = 0.0
            status = STATUS_MATHEMATICAL_EVALUATED
            feedback_parts.append(
                f"No matching answer or working step found for this criterion. "
                f"0/{crit_max} marks awarded."
            )

        feedback = " ".join(feedback_parts).strip()
        if not feedback:
            feedback = f"Mathematical criterion evaluated. {awarded}/{crit_max} marks awarded."

        return {
            # --- Core PS6-compatible fields ---
            "criterion_id": crit_id,
            "description": crit_desc,
            "criterion_name": crit_desc,
            "max_marks": crit_max,
            "awarded_marks": awarded,
            "semantic_score": 0.0,       # Not used for mathematical evaluation
            "entailment_score": 0.0,     # Not used for mathematical evaluation
            "contradiction_probability": 0.0,
            "lexical_score": 0.0,        # Not used for mathematical evaluation
            "status": status,
            "evidence": {
                "sentence_id": 0,
                "text": final_evidence or step_evidence or "",
                "similarity": 0.0,
                "entailment": 0.0,
                "contradiction": 0.0,
                "status": status.lower(),
            } if (final_evidence or step_evidence) else None,
            "missing_concepts": keywords if awarded < crit_max else [],
            "keyword_stuffing_detected": False,
            "feedback": feedback,
            # --- Extended Phase 3 fields ---
            "evaluator_type": "MATHEMATICAL",
            "evidence_strength": 1.0 if awarded >= crit_max else (0.5 if awarded > 0 else 0.0),
            "scoring_reason": (
                f"Mathematical evaluator: awarded {awarded}/{crit_max} marks."
                + (f" Review reason: {review_reason}" if review_reason else "")
            ),
            "improvement_suggestion": (
                "Check your final answer and ensure units are included."
                if awarded < crit_max else "Full marks awarded."
            ),
            "contradiction_detail": None,
            "supporting_evidence": final_evidence or step_evidence or None,
            "ocr_review_required": False,
            # --- Mathematical-specific fields (ignored by existing consumers) ---
            "final_answer_match": final_match,
            "unit_check_passed": final_unit_ok if expected_unit else None,
            "expected_unit": expected_unit,
            "review_required": status == STATUS_MATHEMATICAL_REVIEW_REQUIRED,
            "review_reason": review_reason,
        }

    def _check_final_answer(
        self,
        student_text: str,
        criterion_desc: str,
        reference_answer: Optional[str],
        expected_unit: Optional[str],
        tolerance: float,
    ) -> Tuple[bool, str, bool, Optional[str]]:
        """
        Try to find a final answer in the student text that matches the
        reference answer or the criterion description.

        Returns (match: bool, evidence: str, unit_ok: bool, error: str|None).

        Fix A – free-symbol filter
        --------------------------
        Reference expressions that consist solely of bare free symbols (e.g.
        Symbol('x') parsed from the left-hand side of "x = 5") are excluded
        from the reference set.  Such a bare symbol would match any student
        expression that also contains that symbol, making it impossible to
        distinguish "x = 5" from "x = 6".  Concrete numeric expressions and
        multi-term algebraic expressions (e.g. "x**2 + 2*x + 1") that happen
        to contain free symbols are kept – they can only match a student
        expression that is symbolically equivalent to the whole expression,
        not just one that shares the same variable name.

        Fix B – last-line priority for final-answer candidates
        -------------------------------------------------------
        For the purpose of final-answer matching, only the last non-empty line
        (or the last token on that line after the final '=') of the student
        text is treated as the final answer candidate.  If that line yields no
        parseable expression we fall back to scanning all split fragments, but
        this fallback is *not* used when a last-line expression was found and
        it simply didn't match – that counts as a non-match.  This prevents
        an intermediate working step such as "F = 3 * 4" (which evaluates to
        12) from being mistaken for the stated final answer when the student
        later writes "F = 11".

        Fix C – working-step criteria do not use the shared reference answer
        ---------------------------------------------------------------------
        The assignment-level reference_answer is shared across all criteria.
        A criterion whose description begins with a known working-step verb
        (Show, Write, State, Apply, Substitute, Derive, Prove, Explain,
        Describe, Define, Identify, List, Name) is treated as a step/process
        criterion rather than a final-answer criterion.  For such criteria the
        shared reference_answer is NOT added to the reference set, so the fact
        that the student's last line happens to equal the final answer does not
        award full marks on a working criterion.
        All other criteria (including "Answer in m/s", "Final answer: F = 20",
        "Correct calculation: F = 12") are allowed to use the reference answer
        for final-answer matching.
        """
        # ------------------------------------------------------------------ #
        # Build the reference expression list (Fix A applied here).           #
        # ------------------------------------------------------------------ #
        ref_exprs = []
        parse_errors = []

        # Helper: returns True when an expression is a bare standalone free
        # symbol – e.g. Symbol('x') – that should not be used as a reference.
        # Multi-term expressions that contain free symbols (x**2 + 1, x + y)
        # are NOT considered bare and are kept.
        def _is_bare_symbol(expr: Any) -> bool:
            try:
                from sympy import Atom
                # A bare symbol: exactly one free symbol AND the expression
                # itself equals that symbol (i.e. no operators, no constants).
                free = expr.free_symbols
                if not free:
                    return False
                if len(free) == 1:
                    sym = next(iter(free))
                    # If expr == sym the expression is nothing but that symbol.
                    return expr == sym
            except Exception:
                pass
            return False

        # Try criterion description as reference.
        # Track whether the criterion itself yields a concrete reference value;
        # this guards whether we are allowed to use the assignment-level
        # reference_answer below (Fix A + Fix C).
        crit_expr, err = _parse_expression(criterion_desc)
        crit_has_concrete_ref = False
        if crit_expr is not None:
            if not _is_bare_symbol(crit_expr):          # Fix A
                ref_exprs.append((crit_expr, criterion_desc))
                crit_has_concrete_ref = True
        elif err:
            parse_errors.append(f"criterion: {err}")

        # Try reference answer only when the criterion is a final-answer
        # criterion rather than a working-step criterion.
        #
        # Fix C: working-step criteria (whose descriptions begin with process
        # verbs such as "Show", "Write", "State", "Apply", "Substitute", etc.)
        # must not use the shared assignment-level reference_answer to satisfy
        # the final-answer path.  Such criteria should only be satisfied via
        # _find_step_evidence (keyword / numeric-token matching).
        # This prevents "reference_answer='30'" from awarding full marks to a
        # criterion like "Show working: v = u + at" just because the student
        # wrote "v = 30" on their last line.
        #
        # Criteria that are NOT working-step criteria are allowed to use the
        # reference_answer.  The test is based on the leading word(s) of the
        # criterion description; if none of the working-step verbs is detected
        # we default to allowing the reference answer (conservative – avoids
        # blocking legitimate final-answer criteria whose wording varies).
        _WORKING_STEP_VERBS = {
            "show", "write", "state", "apply", "use", "substitute",
            "derive", "prove", "explain", "describe", "define",
            "identify", "list", "name",
        }
        # Extract the first meaningful word from the criterion description,
        # lowercased, stripping any leading punctuation or noise.
        _first_word = criterion_desc.strip().split()[0].lower().rstrip(":.,") if criterion_desc.strip() else ""
        _is_working_step = _first_word in _WORKING_STEP_VERBS

        allow_ref_answer = crit_has_concrete_ref or not _is_working_step

        if reference_answer and allow_ref_answer:
            for line in re.split(r"[\n;]", reference_answer):
                line = line.strip()
                if not line:
                    continue
                # For equations like "x = 5" or "2*x = 10", only the RHS is the final value
                part = line.rsplit("=", 1)[1].strip() if "=" in line else line
                if not part:
                    continue
                r_expr, err = _parse_expression(part)
                if r_expr is not None:
                    if not _is_bare_symbol(r_expr):     # Fix A
                        ref_exprs.append((r_expr, part))
                elif err:
                    parse_errors.append(f"reference: {err}")

        if not ref_exprs:
            error_msg = "; ".join(parse_errors) if parse_errors else "No parseable reference expression."
            return False, "", False, error_msg

        # ------------------------------------------------------------------ #
        # Build the candidate list from the last non-empty line only (Fix B). #
        # ------------------------------------------------------------------ #
        # Intermediate working lines must never independently satisfy a
        # final-answer criterion, even if the last line contains text or
        # trailing punctuation.
        last_line = ""
        for line in reversed(student_text.splitlines()):
            if line.strip():
                last_line = line.strip()
                break

        candidates: List[str] = []
        if last_line:
            cleaned_last = last_line.rstrip(".,;:")
            # Right-hand side after the final '=' on the last line
            if "=" in cleaned_last:
                rhs = cleaned_last.rsplit("=", 1)[1].strip()
                if rhs:
                    candidates.append(rhs)
            # The full last line itself (and unpunctuated form)
            if cleaned_last:
                candidates.append(cleaned_last)
            if last_line not in candidates:
                candidates.append(last_line)
            # The last whitespace-delimited token (e.g. a bare number "5")
            last_token = cleaned_last.split()[-1] if cleaned_last.split() else ""
            if last_token and last_token not in candidates:
                candidates.append(last_token)

        # ------------------------------------------------------------------ #
        # Try each candidate against each reference expression.               #
        # ------------------------------------------------------------------ #
        _unit_value_re = re.compile(
            r"^([-+]?\s*\d+(?:[.,]\d+)?(?:\s*/\s*\d+)?)\s+"
            r"([a-zA-Z°/^²³µ]+(?:\s*/\s*[a-zA-Z²³]+)?)$",
            re.IGNORECASE,
        )

        for candidate in candidates:
            candidate = candidate.strip()
            if not candidate or len(candidate) > MAX_EXPR_LENGTH:
                continue

            # Collect parseable variants: the candidate as-is, plus numeric value
            # if the candidate is "<number> <known_unit>" (e.g. "9.8 m/s", "11 N").
            variants: List[str] = [candidate]
            m_unit = _unit_value_re.match(candidate)
            if m_unit:
                unit_part = m_unit.group(2).strip().lower()
                if unit_part in _KNOWN_UNITS or "/" in unit_part:
                    variants.append(m_unit.group(1).strip())

            for variant in variants:
                s_expr, _ = _parse_expression(variant)
                if s_expr is None or _is_bare_symbol(s_expr):
                    continue
                for ref_expr, ref_text in ref_exprs:
                    if _expressions_equivalent(s_expr, ref_expr, tolerance):
                        # Check unit against the original candidate (preserving unit info)
                        student_unit = _extract_unit(candidate)
                        unit_ok = True
                        if expected_unit:
                            unit_ok = (
                                student_unit is not None
                                and student_unit.lower() == expected_unit.lower()
                            )
                        evidence = f"Student expression '{candidate}' matches reference '{ref_text}'."
                        return True, evidence, unit_ok, None

        return False, "", False, None

    def _blocked_result(
        self,
        rubric_criteria: List[Dict[str, Any]],
        max_score: float,
        status: str,
        reason: str,
        start: float,
    ) -> Dict[str, Any]:
        """
        Build a full result dict where all criteria are blocked with the given
        status and reason. No marks are awarded.
        """
        import time
        criteria_results = []
        for crit in rubric_criteria:
            crit_id = str(crit.get("id", ""))
            crit_desc = str(crit.get("description", ""))
            crit_max = float(crit.get("max_marks", 1.0))
            keywords = crit.get("keywords", [])
            if isinstance(keywords, str):
                keywords = [k.strip() for k in keywords.split(",") if k.strip()]

            criteria_results.append({
                "criterion_id": crit_id,
                "description": crit_desc,
                "criterion_name": crit_desc,
                "max_marks": crit_max,
                "awarded_marks": 0.0,
                "semantic_score": 0.0,
                "entailment_score": 0.0,
                "contradiction_probability": 0.0,
                "lexical_score": 0.0,
                "status": status,
                "evidence": None,
                "missing_concepts": keywords,
                "keyword_stuffing_detected": False,
                "feedback": reason,
                "evaluator_type": "MATHEMATICAL",
                "evidence_strength": 0.0,
                "scoring_reason": reason,
                "improvement_suggestion": "Await faculty review.",
                "contradiction_detail": None,
                "supporting_evidence": None,
                "ocr_review_required": status == STATUS_OCR_REVIEW_REQUIRED,
                "final_answer_match": False,
                "unit_check_passed": None,
                "expected_unit": None,
                "review_required": True,
                "review_reason": reason,
            })

        processing_time = round(time.time() - start, 4)
        return {
            "total_score": 0.0,
            "max_score": round(max_score, 2),
            "percentage": 0.0,
            "processing_time": processing_time,
            "sentences": [],
            "criteria": criteria_results,
            "diagnostic_summary": f"{status}: {reason}",
            "reliability": {
                "score": 1.0,
                "status": "NOT_APPLICABLE",
                "issues": [reason],
            },
            "confidence": {
                "confidence_score": 0.0,
                "confidence_level": "LOW",
                "review_required": True,
                "reasons": [reason],
            },
        }
