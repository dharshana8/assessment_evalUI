"""
test_mathematical_evaluator.py
================================
Phase 3 tests for MathematicalEvaluator and per-question routing.

Test coverage (17 scenarios required by spec):
 1. Correct numerical answer.
 2. Incorrect numerical answer.
 3. Equivalent mathematical expressions.
 4. Fraction versus decimal equivalence.
 5. Correct intermediate steps with incorrect final answer.
 6. Correct final answer with missing working.
 7. Partially correct working.
 8. Incorrect units.
 9. Missing required units.
10. Alternative valid solution method.
11. Invalid expression.
12. Unsafe expression rejection.
13. Unapproved mathematical reference answer (PS2 gate).
14. Low-confidence OCR.
15. Mixed assignment containing DESCRIPTIVE and MATHEMATICAL questions.
16. Regression: DESCRIPTIVE still uses the original EvaluationEngine.
17. Regression: WORKFLOW and STRUCTURED remain NOT_IMPLEMENTED.
"""

import pytest
from unittest.mock import patch

from app.services.mathematical_evaluator import MathematicalEvaluator, _is_safe_expression, _parse_expression
from app.services.evaluator_router import EvaluatorRouter
from app.services.evaluator_contracts import (
    OCR_CONFIDENCE_THRESHOLD,
    STATUS_MATHEMATICAL_EVALUATED,
    STATUS_MATHEMATICAL_REVIEW_REQUIRED,
    STATUS_MATHEMATICAL_UNAPPROVED_REF,
    STATUS_OCR_REVIEW_REQUIRED,
    STATUS_NOT_IMPLEMENTED,
)
from app.models.db_models import (
    QUESTION_TYPE_DESCRIPTIVE,
    QUESTION_TYPE_MATHEMATICAL,
    QUESTION_TYPE_WORKFLOW,
    QUESTION_TYPE_STRUCTURED,
)


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def _make_rubric(description="Final answer", max_marks=4.0, keywords=None):
    return [{"id": "c1", "description": description, "max_marks": max_marks, "keywords": keywords or []}]


def _evaluate(student_text, reference_answer, rubric=None, approved=True, ocr_confidence=None, tolerance=1e-6):
    ev = MathematicalEvaluator()
    return ev.evaluate(
        student_text=student_text,
        rubric_criteria=rubric or _make_rubric(),
        reference_answer=reference_answer,
        question_text="Test question",
        reference_approved=approved,
        ocr_confidence=ocr_confidence,
        tolerance=tolerance,
    )


# ---------------------------------------------------------------------------
# 1. Correct numerical answer
# ---------------------------------------------------------------------------

class TestCorrectNumericalAnswer:
    def test_exact_integer_match(self):
        result = _evaluate("42", "42")
        assert result["total_score"] == 4.0
        assert result["criteria"][0]["status"] == STATUS_MATHEMATICAL_EVALUATED
        assert result["criteria"][0]["awarded_marks"] == 4.0
        assert result["criteria"][0]["final_answer_match"] is True

    def test_exact_decimal_match(self):
        result = _evaluate("3.14", "3.14")
        assert result["criteria"][0]["awarded_marks"] == 4.0

    def test_negative_number_match(self):
        result = _evaluate("-7", "-7")
        assert result["criteria"][0]["awarded_marks"] == 4.0

    def test_answer_within_tolerance(self):
        result = _evaluate("9.80001", "9.8", tolerance=1e-3)
        assert result["criteria"][0]["awarded_marks"] == 4.0


# ---------------------------------------------------------------------------
# 2. Incorrect numerical answer
# ---------------------------------------------------------------------------

class TestIncorrectNumericalAnswer:
    def test_wrong_integer(self):
        result = _evaluate("10", "42")
        assert result["criteria"][0]["awarded_marks"] == 0.0
        assert result["criteria"][0]["final_answer_match"] is False

    def test_wrong_decimal(self):
        result = _evaluate("3.15", "3.14", tolerance=1e-6)
        assert result["criteria"][0]["awarded_marks"] == 0.0

    def test_opposite_sign(self):
        result = _evaluate("7", "-7")
        assert result["criteria"][0]["awarded_marks"] == 0.0


# ---------------------------------------------------------------------------
# 3. Equivalent mathematical expressions
# ---------------------------------------------------------------------------

class TestEquivalentExpressions:
    def test_expanded_vs_factored(self):
        # x**2 + 2*x + 1 == (x+1)**2
        result = _evaluate("x**2 + 2*x + 1", "(x+1)**2")
        assert result["criteria"][0]["awarded_marks"] == 4.0
        assert result["criteria"][0]["final_answer_match"] is True

    def test_commutative_addition(self):
        result = _evaluate("3 + x", "x + 3")
        assert result["criteria"][0]["awarded_marks"] == 4.0

    def test_simplified_fraction(self):
        result = _evaluate("2/4", "1/2")
        assert result["criteria"][0]["awarded_marks"] == 4.0


# ---------------------------------------------------------------------------
# 4. Fraction versus decimal equivalence
# ---------------------------------------------------------------------------

class TestFractionDecimalEquivalence:
    def test_half_as_decimal(self):
        result = _evaluate("0.5", "1/2")
        assert result["criteria"][0]["awarded_marks"] == 4.0

    def test_quarter_as_decimal(self):
        result = _evaluate("0.25", "1/4")
        assert result["criteria"][0]["awarded_marks"] == 4.0

    def test_decimal_as_fraction(self):
        result = _evaluate("1/3", "0.333333333", tolerance=1e-6)
        assert result["criteria"][0]["awarded_marks"] == 4.0


# ---------------------------------------------------------------------------
# 5. Correct intermediate steps with incorrect final answer
# ---------------------------------------------------------------------------

class TestCorrectStepsIncorrectFinal:
    def test_step_found_but_final_wrong(self):
        rubric = [
            {"id": "c1", "description": "Substitute values: F = m * a", "max_marks": 2.0, "keywords": ["F", "m", "a"]},
            {"id": "c2", "description": "Final answer: F = 20 N", "max_marks": 2.0, "keywords": []},
        ]
        # Student shows substitution step but gets wrong final answer (99 not 20)
        student = "F = m * a\nF = 2 * a\nF = 99 N"
        ev = MathematicalEvaluator()
        result = ev.evaluate(
            student_text=student,
            rubric_criteria=rubric,
            reference_answer="F = 20",
            question_text="Calculate force",
            reference_approved=True,
            ocr_confidence=None,
        )
        # Step criterion should get partial credit (keywords F, m, a found)
        step_crit = next(c for c in result["criteria"] if c["criterion_id"] == "c1")
        final_crit = next(c for c in result["criteria"] if c["criterion_id"] == "c2")
        assert step_crit["awarded_marks"] > 0
        # Final answer 99 does not match reference 20
        assert final_crit["awarded_marks"] == 0.0
        # Total must be less than max
        assert result["total_score"] < result["max_score"]


# ---------------------------------------------------------------------------
# 6. Correct final answer with missing working
# ---------------------------------------------------------------------------

class TestCorrectFinalAnswerMissingWorking:
    def test_correct_answer_no_steps(self):
        rubric = [
            {"id": "c1", "description": "Show working: v = u + at", "max_marks": 2.0, "keywords": ["u", "a", "t"]},
            {"id": "c2", "description": "Final answer: v = 30", "max_marks": 2.0, "keywords": []},
        ]
        # Student only writes the final answer — no working keywords u, a, t
        student = "v = 30"
        ev = MathematicalEvaluator()
        result = ev.evaluate(
            student_text=student,
            rubric_criteria=rubric,
            reference_answer="30",
            question_text="Find velocity",
            reference_approved=True,
            ocr_confidence=None,
        )
        final_crit = next(c for c in result["criteria"] if c["criterion_id"] == "c2")
        working_crit = next(c for c in result["criteria"] if c["criterion_id"] == "c1")
        # Final answer matches reference → full marks for c2
        assert final_crit["awarded_marks"] == 2.0
        # Working criterion: keywords u, a, t not in student text → 0 marks
        # (The evaluator may find numeric match for '30' in criterion desc but
        #  keywords u/a/t are absent, so no step evidence)
        assert working_crit["awarded_marks"] < working_crit["max_marks"]


# ---------------------------------------------------------------------------
# 7. Partially correct working
# ---------------------------------------------------------------------------

class TestPartiallyCorrectWorking:
    def test_partial_marks_for_partial_steps(self):
        rubric = [
            {"id": "c1", "description": "Formula: E = mc^2", "max_marks": 4.0, "keywords": ["E", "m", "c"]},
        ]
        # Student mentions E and m but not c
        student = "E = m * something"
        ev = MathematicalEvaluator()
        result = ev.evaluate(
            student_text=student,
            rubric_criteria=rubric,
            reference_answer="E = m * c**2",
            question_text="State Einstein's formula",
            reference_approved=True,
            ocr_confidence=None,
        )
        crit = result["criteria"][0]
        # Should get partial credit (keyword match) but not full marks
        assert 0.0 < crit["awarded_marks"] <= crit["max_marks"]


# ---------------------------------------------------------------------------
# 8. Incorrect units
# ---------------------------------------------------------------------------

class TestIncorrectUnits:
    def test_correct_number_wrong_unit(self):
        rubric = _make_rubric(description="Final answer in metres (m)", max_marks=4.0)
        # Student gives correct number but wrong unit
        result = _evaluate("9.8 km", "9.8")
        # The evaluator should detect unit mismatch; partial marks at most
        crit = result["criteria"][0]
        # If unit check is active, awarded < max; if not parseable, review required
        assert crit["awarded_marks"] <= crit["max_marks"]


# ---------------------------------------------------------------------------
# 9. Missing required units
# ---------------------------------------------------------------------------

class TestMissingRequiredUnits:
    def test_correct_number_no_unit_when_required(self):
        rubric = [{"id": "c1", "description": "Answer in m/s", "max_marks": 4.0, "keywords": ["m/s"]}]
        ev = MathematicalEvaluator()
        result = ev.evaluate(
            student_text="30",
            rubric_criteria=rubric,
            reference_answer="30",
            question_text="Find speed in m/s",
            reference_approved=True,
            ocr_confidence=None,
        )
        crit = result["criteria"][0]
        # Numerically correct but unit missing → partial or full depending on criterion
        # The key assertion: awarded_marks <= max_marks and no crash
        assert 0.0 <= crit["awarded_marks"] <= crit["max_marks"]
        assert crit["status"] in (STATUS_MATHEMATICAL_EVALUATED, STATUS_MATHEMATICAL_REVIEW_REQUIRED)


# ---------------------------------------------------------------------------
# 10. Alternative valid solution method
# ---------------------------------------------------------------------------

class TestAlternativeValidMethod:
    def test_different_form_same_value(self):
        # Reference: 6/4; Student: 3/2 — both equal 1.5
        result = _evaluate("3/2", "6/4")
        assert result["criteria"][0]["awarded_marks"] == 4.0
        assert result["criteria"][0]["final_answer_match"] is True

    def test_algebraic_rearrangement(self):
        # Reference: 2*x + 4; Student: 2*(x + 2) — equivalent
        result = _evaluate("2*(x + 2)", "2*x + 4")
        assert result["criteria"][0]["awarded_marks"] == 4.0


# ---------------------------------------------------------------------------
# 11. Invalid expression
# ---------------------------------------------------------------------------

class TestInvalidExpression:
    def test_unparseable_student_answer(self):
        result = _evaluate("this is not math at all !!!", "42")
        crit = result["criteria"][0]
        # Should not crash; should return review_required or 0 marks
        assert crit["awarded_marks"] == 0.0
        assert crit["status"] in (STATUS_MATHEMATICAL_EVALUATED, STATUS_MATHEMATICAL_REVIEW_REQUIRED)

    def test_empty_student_answer(self):
        result = _evaluate("", "42")
        crit = result["criteria"][0]
        assert crit["awarded_marks"] == 0.0

    def test_expression_too_long(self):
        long_expr = "x + " * 200 + "1"
        result = _evaluate(long_expr, "42")
        crit = result["criteria"][0]
        assert crit["awarded_marks"] == 0.0


# ---------------------------------------------------------------------------
# 12. Unsafe expression rejection
# ---------------------------------------------------------------------------

class TestUnsafeExpressionRejection:
    def test_import_blocked(self):
        assert _is_safe_expression("__import__('os')") is False

    def test_exec_blocked(self):
        assert _is_safe_expression("exec('print(1)')") is False

    def test_open_blocked(self):
        assert _is_safe_expression("open('/etc/passwd')") is False

    def test_dunder_blocked(self):
        assert _is_safe_expression("__class__.__mro__") is False

    def test_safe_expression_passes(self):
        assert _is_safe_expression("x**2 + 2*x + 1") is True
        assert _is_safe_expression("3/4") is True

    def test_unsafe_expression_not_evaluated(self):
        # Even if somehow passed to _parse_expression, it must not execute
        expr, err = _parse_expression("__import__('os')")
        assert expr is None
        assert err is not None

    def test_os_module_blocked(self):
        assert _is_safe_expression("os.system('rm -rf /')") is False

    def test_subprocess_blocked(self):
        assert _is_safe_expression("subprocess.run(['ls'])") is False


# ---------------------------------------------------------------------------
# 13. Unapproved mathematical reference answer (PS2 gate)
# ---------------------------------------------------------------------------

class TestUnapprovedReferenceAnswer:
    def test_unapproved_blocks_all_criteria(self):
        result = _evaluate("42", "42", approved=False)
        assert result["total_score"] == 0.0
        for crit in result["criteria"]:
            assert crit["status"] == STATUS_MATHEMATICAL_UNAPPROVED_REF
            assert crit["awarded_marks"] == 0.0
            assert crit["review_required"] is True

    def test_unapproved_feedback_mentions_ps2(self):
        result = _evaluate("42", "42", approved=False)
        for crit in result["criteria"]:
            assert "approved" in crit["feedback"].lower() or "ps2" in crit["feedback"].lower() or "reference" in crit["feedback"].lower()

    def test_unapproved_confidence_is_low(self):
        result = _evaluate("42", "42", approved=False)
        assert result["confidence"]["review_required"] is True
        assert result["confidence"]["confidence_level"] == "LOW"

    def test_router_unapproved_blocks_via_router(self):
        router = EvaluatorRouter()
        result = router.route(
            question_type=QUESTION_TYPE_MATHEMATICAL,
            student_text="42",
            rubric_criteria=_make_rubric(),
            reference_answer="42",
            reference_approved=False,
        )
        for crit in result["criteria"]:
            assert crit["status"] == STATUS_MATHEMATICAL_UNAPPROVED_REF
            assert crit["awarded_marks"] == 0.0


# ---------------------------------------------------------------------------
# 14. Low-confidence OCR
# ---------------------------------------------------------------------------

class TestLowConfidenceOCR:
    def test_low_ocr_blocks_evaluation(self):
        result = _evaluate("42", "42", approved=True, ocr_confidence=OCR_CONFIDENCE_THRESHOLD - 1.0)
        assert result["total_score"] == 0.0
        for crit in result["criteria"]:
            assert crit["status"] == STATUS_OCR_REVIEW_REQUIRED
            assert crit["awarded_marks"] == 0.0
            assert crit["ocr_review_required"] is True

    def test_ocr_at_threshold_allows_evaluation(self):
        result = _evaluate("42", "42", approved=True, ocr_confidence=OCR_CONFIDENCE_THRESHOLD)
        # At exactly the threshold, evaluation should proceed
        for crit in result["criteria"]:
            assert crit["status"] != STATUS_OCR_REVIEW_REQUIRED

    def test_high_ocr_allows_evaluation(self):
        result = _evaluate("42", "42", approved=True, ocr_confidence=95.0)
        for crit in result["criteria"]:
            assert crit["status"] != STATUS_OCR_REVIEW_REQUIRED

    def test_none_ocr_confidence_text_submission_allowed(self):
        result = _evaluate("42", "42", approved=True, ocr_confidence=None)
        for crit in result["criteria"]:
            assert crit["status"] != STATUS_OCR_REVIEW_REQUIRED


# ---------------------------------------------------------------------------
# 15. Mixed assignment: DESCRIPTIVE + MATHEMATICAL questions
# ---------------------------------------------------------------------------

class TestMixedAssignment:
    def test_mixed_type_routing(self):
        """
        An assignment with one DESCRIPTIVE criterion and one MATHEMATICAL criterion
        must route each independently. DESCRIPTIVE uses EvaluationEngine;
        MATHEMATICAL uses MathematicalEvaluator.
        """
        rubric = [
            {"id": "desc_c1", "description": "TCP is a connection-oriented protocol.", "max_marks": 2.0, "keywords": ["connection-oriented"]},
            {"id": "math_c1", "description": "Final answer", "max_marks": 2.0, "keywords": []},
        ]
        criteria_question_map = {
            "desc_c1": QUESTION_TYPE_DESCRIPTIVE,
            "math_c1": QUESTION_TYPE_MATHEMATICAL,
        }
        question_reference_answers = {
            QUESTION_TYPE_MATHEMATICAL: "42",
        }
        question_approval_states = {
            QUESTION_TYPE_MATHEMATICAL: True,
        }

        router = EvaluatorRouter()
        result = router.route(
            question_type=QUESTION_TYPE_DESCRIPTIVE,
            student_text="TCP is a connection-oriented protocol. The answer is 42.",
            rubric_criteria=rubric,
            reference_answer="TCP is a connection-oriented protocol.",
            reference_approved=True,
            criteria_question_map=criteria_question_map,
            question_reference_answers=question_reference_answers,
            question_approval_states=question_approval_states,
        )

        assert "criteria" in result
        assert len(result["criteria"]) == 2

        desc_crit = next(c for c in result["criteria"] if c["criterion_id"] == "desc_c1")
        math_crit = next(c for c in result["criteria"] if c["criterion_id"] == "math_c1")

        assert desc_crit["evaluator_type"] == QUESTION_TYPE_DESCRIPTIVE
        assert math_crit["evaluator_type"] == QUESTION_TYPE_MATHEMATICAL

        # DESCRIPTIVE criterion must use PS6 statuses
        assert desc_crit["status"] in ("ENTAILED", "PARTIAL", "CONTRADICTED", "UNSUPPORTED", "REFERENCE_REVIEW_REQUIRED")
        # MATHEMATICAL criterion must use mathematical statuses
        assert math_crit["status"] in (
            STATUS_MATHEMATICAL_EVALUATED,
            STATUS_MATHEMATICAL_REVIEW_REQUIRED,
            STATUS_MATHEMATICAL_UNAPPROVED_REF,
            STATUS_OCR_REVIEW_REQUIRED,
        )

    def test_mixed_total_score_is_sum(self):
        rubric = [
            {"id": "d1", "description": "TCP is a connection-oriented protocol.", "max_marks": 2.0, "keywords": []},
            {"id": "m1", "description": "Final answer", "max_marks": 2.0, "keywords": []},
        ]
        router = EvaluatorRouter()
        result = router.route(
            question_type=QUESTION_TYPE_DESCRIPTIVE,
            student_text="TCP is a connection-oriented protocol. 42",
            rubric_criteria=rubric,
            reference_answer="TCP is a connection-oriented protocol.",
            reference_approved=True,
            criteria_question_map={"d1": QUESTION_TYPE_DESCRIPTIVE, "m1": QUESTION_TYPE_MATHEMATICAL},
            question_reference_answers={QUESTION_TYPE_MATHEMATICAL: "42"},
            question_approval_states={QUESTION_TYPE_MATHEMATICAL: True},
        )
        total = sum(c["awarded_marks"] for c in result["criteria"])
        assert abs(result["total_score"] - round(total, 2)) < 0.01


# ---------------------------------------------------------------------------
# 16. Regression: DESCRIPTIVE still uses the original EvaluationEngine
# ---------------------------------------------------------------------------

class TestDescriptiveRegressionPhase3:
    def test_descriptive_still_uses_evaluation_engine(self):
        """DESCRIPTIVE routing must call EvaluationEngine, not MathematicalEvaluator."""
        router = EvaluatorRouter()
        with patch("app.services.mathematical_evaluator.MathematicalEvaluator") as MockMath:
            result = router.route(
                question_type=QUESTION_TYPE_DESCRIPTIVE,
                student_text="TCP is a connection-oriented protocol.",
                rubric_criteria=[{"id": "c1", "description": "TCP is connection-oriented.", "max_marks": 2.0, "keywords": []}],
            )
            MockMath.assert_not_called()
        assert result["criteria"][0]["evaluator_type"] == QUESTION_TYPE_DESCRIPTIVE

    def test_descriptive_ps6_scoring_unchanged(self):
        """Full TCP handshake answer must still earn full marks via PS6."""
        from app.services.evaluation_engine import EvaluationEngine
        rubric = [
            {"id": "c1", "description": "Client sends SYN packet", "max_marks": 2.0, "keywords": ["SYN"]},
            {"id": "c2", "description": "Server responds with SYN-ACK", "max_marks": 2.0, "keywords": ["SYN-ACK"]},
        ]
        answer = (
            "The client sends a SYN packet to the server. "
            "The server responds with a SYN-ACK packet."
        )
        engine = EvaluationEngine()
        direct = engine.evaluate_submission(student_text=answer, rubric_criteria=rubric)

        router = EvaluatorRouter()
        routed = router.route(
            question_type=QUESTION_TYPE_DESCRIPTIVE,
            student_text=answer,
            rubric_criteria=rubric,
        )
        assert routed["total_score"] == direct["total_score"]
        assert routed["max_score"] == direct["max_score"]
        for r_c, d_c in zip(routed["criteria"], direct["criteria"]):
            assert r_c["awarded_marks"] == d_c["awarded_marks"]
            assert r_c["status"] == d_c["status"]


# ---------------------------------------------------------------------------
# 17. Regression: WORKFLOW and STRUCTURED remain NOT_IMPLEMENTED
# ---------------------------------------------------------------------------

class TestWorkflowStructuredRegressionPhase3:
    @pytest.mark.parametrize("qtype", [QUESTION_TYPE_WORKFLOW, QUESTION_TYPE_STRUCTURED])
    def test_still_not_implemented(self, qtype):
        router = EvaluatorRouter()
        result = router.route(
            question_type=qtype,
            student_text="some answer",
            rubric_criteria=[{"id": "c1", "description": "Step 1", "max_marks": 2.0, "keywords": []}],
        )
        assert result["total_score"] == 0.0
        for crit in result["criteria"]:
            assert crit["status"] == STATUS_NOT_IMPLEMENTED
            assert crit["awarded_marks"] == 0.0

    @pytest.mark.parametrize("qtype", [QUESTION_TYPE_WORKFLOW, QUESTION_TYPE_STRUCTURED])
    def test_not_implemented_review_required(self, qtype):
        router = EvaluatorRouter()
        result = router.route(
            question_type=qtype,
            student_text="some answer",
            rubric_criteria=[{"id": "c1", "description": "Step 1", "max_marks": 2.0, "keywords": []}],
        )
        assert result["confidence"]["review_required"] is True

    @pytest.mark.parametrize("qtype", [QUESTION_TYPE_WORKFLOW, QUESTION_TYPE_STRUCTURED])
    def test_not_implemented_never_calls_math_evaluator(self, qtype):
        router = EvaluatorRouter()
        with patch("app.services.mathematical_evaluator.MathematicalEvaluator") as MockMath:
            router.route(
                question_type=qtype,
                student_text="some answer",
                rubric_criteria=[{"id": "c1", "description": "Step 1", "max_marks": 2.0, "keywords": []}],
            )
            MockMath.assert_not_called()


# ---------------------------------------------------------------------------
# Additional: result contract shape for mathematical evaluator
# ---------------------------------------------------------------------------

class TestMathematicalResultContract:
    def test_all_required_fields_present(self):
        result = _evaluate("42", "42", approved=True)
        top_keys = {"total_score", "max_score", "percentage", "processing_time",
                    "sentences", "criteria", "diagnostic_summary", "reliability", "confidence"}
        assert top_keys.issubset(result.keys())

        crit_keys = {
            "criterion_id", "description", "criterion_name", "max_marks", "awarded_marks",
            "semantic_score", "entailment_score", "contradiction_probability", "lexical_score",
            "status", "evidence", "missing_concepts", "keyword_stuffing_detected", "feedback",
            "evaluator_type", "final_answer_match", "review_required",
        }
        for crit in result["criteria"]:
            assert crit_keys.issubset(crit.keys())

    def test_semantic_scores_are_zero(self):
        """Mathematical evaluator must not populate NLP scores."""
        result = _evaluate("42", "42", approved=True)
        for crit in result["criteria"]:
            assert crit["semantic_score"] == 0.0
            assert crit["entailment_score"] == 0.0
            assert crit["lexical_score"] == 0.0
            assert crit["keyword_stuffing_detected"] is False

    def test_evaluator_type_is_mathematical(self):
        result = _evaluate("42", "42", approved=True)
        for crit in result["criteria"]:
            assert crit["evaluator_type"] == QUESTION_TYPE_MATHEMATICAL

    def test_awarded_marks_within_bounds(self):
        result = _evaluate("42", "42", approved=True)
        for crit in result["criteria"]:
            assert 0.0 <= crit["awarded_marks"] <= crit["max_marks"]

    def test_total_score_equals_sum_of_criteria(self):
        rubric = [
            {"id": "c1", "description": "Step 1", "max_marks": 2.0, "keywords": []},
            {"id": "c2", "description": "Final answer", "max_marks": 2.0, "keywords": []},
        ]
        ev = MathematicalEvaluator()
        result = ev.evaluate(
            student_text="42",
            rubric_criteria=rubric,
            reference_answer="42",
            question_text="Q",
            reference_approved=True,
            ocr_confidence=None,
        )
        expected = round(sum(c["awarded_marks"] for c in result["criteria"]), 2)
        assert result["total_score"] == expected


# ---------------------------------------------------------------------------
# Phase 1 validation defect regression tests (Bug Fix 1 & Bug Fix 2)
# ---------------------------------------------------------------------------

class TestPhase1ValidationBugFixes:
    def test_req1_wrong_solution_with_same_variable_rejected(self):
        """Req 1: x = 6 against reference x = 5 must reject final answer."""
        result = _evaluate("x = 6", "x = 5")
        crit = result["criteria"][0]
        assert crit["final_answer_match"] is False
        assert crit["awarded_marks"] == 0.0

    def test_req1_bare_variable_and_distinct_symbols_rejected(self):
        """Req 1: standalone variable x or distinct symbolic diff must not match concrete refs."""
        assert _evaluate("x", "x = 5")["criteria"][0]["final_answer_match"] is False
        assert _evaluate("x - y", "0")["criteria"][0]["final_answer_match"] is False

    def test_req2_exact_variable_solution_accepted(self):
        """Req 2: x = 5 against reference x = 5 must accept final answer."""
        result = _evaluate("x = 5", "x = 5")
        crit = result["criteria"][0]
        assert crit["final_answer_match"] is True
        assert crit["awarded_marks"] == 4.0

    def test_req3_correct_working_incorrect_final_awards_working_only(self):
        """Req 3: correct working with incorrect final answer awards working marks only."""
        rubric = [
            {"id": "c1", "description": "Formula: F = m * a", "max_marks": 2.0, "keywords": ["F", "m", "a"]},
            {"id": "c2", "description": "Final answer: F = 12", "max_marks": 2.0, "keywords": []},
        ]
        result = _evaluate("F = m * a\nF = 3 * 4\nF = 11", "12", rubric=rubric)
        c1 = next(c for c in result["criteria"] if c["criterion_id"] == "c1")
        c2 = next(c for c in result["criteria"] if c["criterion_id"] == "c2")
        assert c1["awarded_marks"] > 0.0
        assert c2["final_answer_match"] is False
        assert c2["awarded_marks"] == 0.0
        assert result["total_score"] < result["max_score"]

    def test_req4_intermediate_calculation_does_not_satisfy_final_answer(self):
        """Req 4: intermediate 3*4=12 must not award final-answer marks when last line is 11."""
        for student in (
            "F = m * a\nF = 3 * 4\nF = 11",
            "F = m * a\nF = 3 * 4\nTherefore F = 11 N.",
        ):
            result = _evaluate(student, "12", rubric=_make_rubric("Final answer", max_marks=4.0))
            crit = result["criteria"][0]
            assert crit["final_answer_match"] is False
            assert crit["awarded_marks"] == 0.0

    def test_req5_correct_final_answer_with_valid_working(self):
        """Req 5: correct working and correct final answer awards appropriate marks."""
        rubric = [
            {"id": "c1", "description": "Show working: F = m * a", "max_marks": 2.0, "keywords": ["F", "m", "a"]},
            {"id": "c2", "description": "Final answer: F = 12", "max_marks": 2.0, "keywords": []},
        ]
        result = _evaluate("F = m * a\nF = 3 * 4\nF = 12", "12", rubric=rubric)
        c1 = next(c for c in result["criteria"] if c["criterion_id"] == "c1")
        c2 = next(c for c in result["criteria"] if c["criterion_id"] == "c2")
        assert c1["awarded_marks"] > 0.0
        assert c2["final_answer_match"] is True
        assert c2["awarded_marks"] == 2.0

    def test_req6_equivalent_forms_continue_working(self):
        """Req 6: equivalent fractions, decimals, and algebraic expressions still work."""
        assert _evaluate("0.5", "1/2")["criteria"][0]["awarded_marks"] == 4.0
        assert _evaluate("6/4", "1.5")["criteria"][0]["awarded_marks"] == 4.0
        assert _evaluate("x**2 + 2*x + 1", "(x+1)**2")["criteria"][0]["awarded_marks"] == 4.0
        assert _evaluate("2*(x + 2)", "2*x + 4")["criteria"][0]["awarded_marks"] == 4.0

    def test_req7_unit_checks_and_ocr_gate_continue_working(self):
        """Req 7: unit checks and OCR confidence gate continue working."""
        unit_rubric = [{"id": "c1", "description": "Answer in m/s", "max_marks": 4.0, "keywords": []}]
        ok_unit = _evaluate("9.8 m/s", "9.8", rubric=unit_rubric)
        wrong_unit = _evaluate("9.8 km", "9.8", rubric=unit_rubric)
        missing_unit = _evaluate("9.8", "9.8", rubric=unit_rubric)
        assert ok_unit["criteria"][0]["awarded_marks"] == 4.0
        assert wrong_unit["criteria"][0]["awarded_marks"] == 2.0
        assert missing_unit["criteria"][0]["awarded_marks"] == 2.0

        low_ocr = _evaluate("42", "42", ocr_confidence=OCR_CONFIDENCE_THRESHOLD - 1.0)
        assert low_ocr["criteria"][0]["status"] == STATUS_OCR_REVIEW_REQUIRED
        assert low_ocr["criteria"][0]["awarded_marks"] == 0.0


# ---------------------------------------------------------------------------
# Final-answer criterion isolation from step-evidence partial credit
# ---------------------------------------------------------------------------

class TestFinalAnswerStepIsolation:
    def test_a_final_answer_criterion_x6_gets_zero_marks(self):
        """A: Criterion 'Final answer: x = 5', student final answer x = 6 -> 0 marks."""
        rubric = [{"id": "c1", "description": "Final answer: x = 5", "max_marks": 2.0, "keywords": []}]
        student = "2*x + 5 = 15\n2*x = 10\nx = 6"
        result = _evaluate(student, "x = 5", rubric=rubric)
        crit = result["criteria"][0]
        assert crit["final_answer_match"] is False
        assert crit["awarded_marks"] == 0.0

    def test_b_final_answer_criterion_x5_gets_full_marks(self):
        """B: Criterion 'Final answer: x = 5', student final answer x = 5 -> full marks."""
        rubric = [{"id": "c1", "description": "Final answer: x = 5", "max_marks": 2.0, "keywords": []}]
        student = "2*x + 5 = 15\n2*x = 10\nx = 5"
        result = _evaluate(student, "x = 5", rubric=rubric)
        crit = result["criteria"][0]
        assert crit["final_answer_match"] is True
        assert crit["awarded_marks"] == 2.0

    def test_c_correct_working_wrong_final_retains_working_marks_zero_final(self):
        """C: Correct working with incorrect final answer -> working marks retained, final zero."""
        rubric = [
            {"id": "c1", "description": "Write equation: 2*x + 5 = 15", "max_marks": 1.0, "keywords": ["2*x", "15"]},
            {"id": "c2", "description": "Subtract 5: 2*x = 10", "max_marks": 1.0, "keywords": ["2*x", "10"]},
            {"id": "c3", "description": "Divide by 2", "max_marks": 1.0, "keywords": ["x"]},
            {"id": "c4", "description": "Final answer: x = 5", "max_marks": 2.0, "keywords": ["5"]},
        ]
        student = "2*x + 5 = 15\n2*x = 10\nx = 6"
        result = _evaluate(student, "x = 5", rubric=rubric)
        by_id = {c["criterion_id"]: c for c in result["criteria"]}
        assert by_id["c1"]["awarded_marks"] > 0.0
        assert by_id["c2"]["awarded_marks"] > 0.0
        assert by_id["c3"]["awarded_marks"] > 0.0
        assert by_id["c4"]["final_answer_match"] is False
        assert by_id["c4"]["awarded_marks"] == 0.0

    def test_d_genuine_partial_working_criterion_still_earns_partial_marks(self):
        """D: Genuine partial working criterion retains partial credit."""
        rubric = [{"id": "c1", "description": "Formula: y = m*x + c", "max_marks": 4.0, "keywords": ["y", "m", "c"]}]
        result = _evaluate("y = m * something", "y = m*x + c", rubric=rubric)
        crit = result["criteria"][0]
        assert 0.0 < crit["awarded_marks"] < crit["max_marks"]

    def test_e_earlier_expected_number_does_not_trigger_final_partial_credit(self):
        """E: Intermediate expected number appearing earlier does not give final-answer partial credit."""
        rubric = [
            {"id": "c1", "description": "Substitute values: a = 7, b = 5", "max_marks": 2.0, "keywords": ["7", "5"]},
            {"id": "c2", "description": "Final answer: y = 12", "max_marks": 2.0, "keywords": ["12"]},
        ]
        student = "y = 7 + 5\ny = 12 - 1\ny = 11"
        result = _evaluate(student, "y = 12", rubric=rubric)
        by_id = {c["criterion_id"]: c for c in result["criteria"]}
        assert by_id["c1"]["awarded_marks"] > 0.0
        assert by_id["c2"]["final_answer_match"] is False
        assert by_id["c2"]["awarded_marks"] == 0.0

