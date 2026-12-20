"""
test_evaluator_router.py
========================
Phase 2 foundation tests for EvaluatorRouter.

Covers all 8 required test scenarios:
1. DESCRIPTIVE questions use the original PS6 EvaluationEngine.
2. DESCRIPTIVE results are identical to direct EvaluationEngine calls.
3. MATHEMATICAL questions do NOT enter descriptive scoring.
4. WORKFLOW questions do NOT enter descriptive scoring.
5. STRUCTURED questions do NOT enter descriptive scoring.
6. Unimplemented evaluators return human-review-required state.
7. Existing assessment records default to DESCRIPTIVE.
8. PS2 and PS6 regression: existing tests still pass (verified by import).

Additional tests:
- NULL / empty / unknown question_type falls back to DESCRIPTIVE.
- OCR confidence below threshold returns OCR_REVIEW_REQUIRED for non-DESCRIPTIVE.
- OCR confidence below threshold for DESCRIPTIVE is NOT intercepted by the router.
- evaluator_type field is present on every criterion result.
- NOT_IMPLEMENTED results never award marks.
- NOT_IMPLEMENTED results have review_required=True.
- DB model defaults: AssessmentQuestion.question_type defaults to DESCRIPTIVE.
- DB model defaults: CriterionEvaluation.evaluator_type defaults to DESCRIPTIVE.
- DB model defaults: Submission.ocr_confidence defaults to None.
"""

import pytest
from unittest.mock import MagicMock, patch

from app.services.evaluator_router import EvaluatorRouter
from app.services.evaluator_contracts import (
    STATUS_NOT_IMPLEMENTED,
    STATUS_OCR_REVIEW_REQUIRED,
    OCR_CONFIDENCE_THRESHOLD,
)
from app.models.db_models import (
    QUESTION_TYPE_DESCRIPTIVE,
    QUESTION_TYPE_MATHEMATICAL,
    QUESTION_TYPE_WORKFLOW,
    QUESTION_TYPE_STRUCTURED,
    VALID_QUESTION_TYPES,
    AssessmentQuestion,
    CriterionEvaluation,
    Submission,
)


# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

SIMPLE_RUBRIC = [
    {
        "id": "c1",
        "description": "TCP is a connection-oriented protocol.",
        "max_marks": 2.0,
        "keywords": ["connection-oriented", "protocol"],
    }
]

STUDENT_TEXT = "TCP is a connection-oriented protocol that establishes a connection before transmitting data."


# ---------------------------------------------------------------------------
# 1 & 2. DESCRIPTIVE routes to PS6 and produces identical results
# ---------------------------------------------------------------------------

class TestDescriptiveRouting:
    def test_descriptive_calls_evaluation_engine(self):
        """DESCRIPTIVE question_type must call EvaluationEngine.evaluate_submission()."""
        router = EvaluatorRouter()
        with patch("app.services.evaluation_engine.EvaluationEngine") as MockEngine:
            mock_instance = MagicMock()
            mock_instance.evaluate_submission.return_value = {
                "total_score": 2.0,
                "max_score": 2.0,
                "percentage": 100.0,
                "processing_time": 0.1,
                "sentences": [],
                "criteria": [
                    {
                        "criterion_id": "c1",
                        "description": "TCP is a connection-oriented protocol.",
                        "criterion_name": "TCP is a connection-oriented protocol.",
                        "max_marks": 2.0,
                        "awarded_marks": 2.0,
                        "semantic_score": 0.95,
                        "entailment_score": 0.90,
                        "contradiction_probability": 0.01,
                        "lexical_score": 1.0,
                        "status": "ENTAILED",
                        "evidence": None,
                        "missing_concepts": [],
                        "keyword_stuffing_detected": False,
                        "feedback": "Correct.",
                    }
                ],
                "diagnostic_summary": "Excellent.",
                "reliability": {"score": 1.0, "status": "RELIABLE", "issues": []},
                "confidence": {
                    "confidence_score": 0.95,
                    "confidence_level": "HIGH",
                    "review_required": False,
                    "reasons": [],
                },
            }
            MockEngine.return_value = mock_instance

            result = router.route(
                question_type=QUESTION_TYPE_DESCRIPTIVE,
                student_text=STUDENT_TEXT,
                rubric_criteria=SIMPLE_RUBRIC,
            )

        mock_instance.evaluate_submission.assert_called_once()
        assert result["total_score"] == 2.0

    def test_descriptive_result_identical_to_direct_engine_call(self):
        """
        DESCRIPTIVE routing must produce the same result as calling
        EvaluationEngine.evaluate_submission() directly.
        """
        from app.services.evaluation_engine import EvaluationEngine

        engine = EvaluationEngine()
        direct_result = engine.evaluate_submission(
            student_text=STUDENT_TEXT,
            rubric_criteria=SIMPLE_RUBRIC,
        )

        router = EvaluatorRouter()
        routed_result = router.route(
            question_type=QUESTION_TYPE_DESCRIPTIVE,
            student_text=STUDENT_TEXT,
            rubric_criteria=SIMPLE_RUBRIC,
        )

        # Core scoring values must be identical
        assert routed_result["total_score"] == direct_result["total_score"]
        assert routed_result["max_score"] == direct_result["max_score"]
        assert routed_result["percentage"] == direct_result["percentage"]
        assert len(routed_result["criteria"]) == len(direct_result["criteria"])

        for r_crit, d_crit in zip(routed_result["criteria"], direct_result["criteria"]):
            assert r_crit["awarded_marks"] == d_crit["awarded_marks"]
            assert r_crit["status"] == d_crit["status"]
            assert r_crit["semantic_score"] == d_crit["semantic_score"]
            assert r_crit["entailment_score"] == d_crit["entailment_score"]
            assert r_crit["contradiction_probability"] == d_crit["contradiction_probability"]
            assert r_crit["lexical_score"] == d_crit["lexical_score"]

    def test_descriptive_evaluator_type_tagged(self):
        """Every criterion in a DESCRIPTIVE result must have evaluator_type='DESCRIPTIVE'."""
        router = EvaluatorRouter()
        result = router.route(
            question_type=QUESTION_TYPE_DESCRIPTIVE,
            student_text=STUDENT_TEXT,
            rubric_criteria=SIMPLE_RUBRIC,
        )
        for crit in result["criteria"]:
            assert crit.get("evaluator_type") == QUESTION_TYPE_DESCRIPTIVE


# ---------------------------------------------------------------------------
# 3, 4, 5. Non-DESCRIPTIVE types must NOT enter descriptive scoring
# ---------------------------------------------------------------------------

class TestNonDescriptiveDoesNotUsePSEngine:
    @pytest.mark.parametrize("qtype", [
        QUESTION_TYPE_MATHEMATICAL,
        QUESTION_TYPE_WORKFLOW,
        QUESTION_TYPE_STRUCTURED,
    ])
    def test_non_descriptive_never_calls_evaluation_engine(self, qtype):
        """MATHEMATICAL / WORKFLOW / STRUCTURED must never call EvaluationEngine."""
        router = EvaluatorRouter()
        with patch("app.services.evaluation_engine.EvaluationEngine") as MockEngine:
            router.route(
                question_type=qtype,
                student_text=STUDENT_TEXT,
                rubric_criteria=SIMPLE_RUBRIC,
            )
            MockEngine.assert_not_called()

    @pytest.mark.parametrize("qtype", [
        QUESTION_TYPE_MATHEMATICAL,
        QUESTION_TYPE_WORKFLOW,
        QUESTION_TYPE_STRUCTURED,
    ])
    def test_non_descriptive_scores_are_zero(self, qtype):
        """Non-DESCRIPTIVE results must have total_score=0.0 (no fabricated marks)."""
        router = EvaluatorRouter()
        result = router.route(
            question_type=qtype,
            student_text=STUDENT_TEXT,
            rubric_criteria=SIMPLE_RUBRIC,
        )
        assert result["total_score"] == 0.0
        for crit in result["criteria"]:
            assert crit["awarded_marks"] == 0.0
            assert crit["semantic_score"] == 0.0
            assert crit["entailment_score"] == 0.0
            assert crit["lexical_score"] == 0.0
            assert crit["keyword_stuffing_detected"] is False


# ---------------------------------------------------------------------------
# 6. Unimplemented evaluators return human-review-required state
# ---------------------------------------------------------------------------

class TestNotImplementedState:
    @pytest.mark.parametrize("qtype", [
        QUESTION_TYPE_WORKFLOW,
        QUESTION_TYPE_STRUCTURED,
    ])
    def test_status_is_not_implemented(self, qtype):
        """WORKFLOW/STRUCTURED criteria must have status=NOT_IMPLEMENTED."""
        router = EvaluatorRouter()
        result = router.route(
            question_type=qtype,
            student_text=STUDENT_TEXT,
            rubric_criteria=SIMPLE_RUBRIC,
        )
        for crit in result["criteria"]:
            assert crit["status"] == STATUS_NOT_IMPLEMENTED

    def test_mathematical_unapproved_ref_blocks_scoring(self):
        """
        Phase 3: MATHEMATICAL with reference_approved=False must return
        MATHEMATICAL_UNAPPROVED_REF status and zero marks (PS2 gate).
        """
        from app.services.evaluator_contracts import STATUS_MATHEMATICAL_UNAPPROVED_REF
        router = EvaluatorRouter()
        result = router.route(
            question_type=QUESTION_TYPE_MATHEMATICAL,
            student_text=STUDENT_TEXT,
            rubric_criteria=SIMPLE_RUBRIC,
            reference_approved=False,
        )
        for crit in result["criteria"]:
            assert crit["status"] == STATUS_MATHEMATICAL_UNAPPROVED_REF
            assert crit["awarded_marks"] == 0.0

    @pytest.mark.parametrize("qtype", [
        QUESTION_TYPE_WORKFLOW,
        QUESTION_TYPE_STRUCTURED,
    ])
    def test_review_required_is_true(self, qtype):
        """confidence.review_required must be True for NOT_IMPLEMENTED results."""
        router = EvaluatorRouter()
        result = router.route(
            question_type=qtype,
            student_text=STUDENT_TEXT,
            rubric_criteria=SIMPLE_RUBRIC,
        )
        assert result["confidence"]["review_required"] is True
        assert result["confidence"]["confidence_level"] == "LOW"

    @pytest.mark.parametrize("qtype", [
        QUESTION_TYPE_WORKFLOW,
        QUESTION_TYPE_STRUCTURED,
    ])
    def test_feedback_is_non_empty(self, qtype):
        """Every criterion must have a non-empty feedback string."""
        router = EvaluatorRouter()
        result = router.route(
            question_type=qtype,
            student_text=STUDENT_TEXT,
            rubric_criteria=SIMPLE_RUBRIC,
        )
        for crit in result["criteria"]:
            assert isinstance(crit["feedback"], str)
            assert len(crit["feedback"]) > 0

    @pytest.mark.parametrize("qtype", [
        QUESTION_TYPE_WORKFLOW,
        QUESTION_TYPE_STRUCTURED,
    ])
    def test_evaluator_type_matches_question_type(self, qtype):
        """evaluator_type on each criterion must match the question_type."""
        router = EvaluatorRouter()
        result = router.route(
            question_type=qtype,
            student_text=STUDENT_TEXT,
            rubric_criteria=SIMPLE_RUBRIC,
        )
        for crit in result["criteria"]:
            assert crit["evaluator_type"] == qtype

    @pytest.mark.parametrize("qtype", [
        QUESTION_TYPE_WORKFLOW,
        QUESTION_TYPE_STRUCTURED,
    ])
    def test_result_shape_compatible_with_ps6_contract(self, qtype):
        """
        NOT_IMPLEMENTED result must contain all keys that evaluation_routes.py
        reads when persisting to CriterionEvaluation, so no KeyError occurs.
        """
        router = EvaluatorRouter()
        result = router.route(
            question_type=qtype,
            student_text=STUDENT_TEXT,
            rubric_criteria=SIMPLE_RUBRIC,
        )
        required_keys = {
            "total_score", "max_score", "percentage", "processing_time",
            "sentences", "criteria", "diagnostic_summary", "reliability", "confidence",
        }
        assert required_keys.issubset(result.keys())

        crit_required_keys = {
            "criterion_id", "awarded_marks", "semantic_score", "entailment_score",
            "contradiction_probability", "lexical_score", "status", "evidence",
            "keyword_stuffing_detected", "feedback", "evaluator_type",
        }
        for crit in result["criteria"]:
            assert crit_required_keys.issubset(crit.keys())

    def test_mathematical_result_shape_compatible_with_ps6_contract(self):
        """MATHEMATICAL result must contain all PS6-contract keys."""
        router = EvaluatorRouter()
        result = router.route(
            question_type=QUESTION_TYPE_MATHEMATICAL,
            student_text="x = 5",
            rubric_criteria=SIMPLE_RUBRIC,
            reference_answer="5",
            reference_approved=True,
        )
        required_keys = {
            "total_score", "max_score", "percentage", "processing_time",
            "sentences", "criteria", "diagnostic_summary", "reliability", "confidence",
        }
        assert required_keys.issubset(result.keys())
        crit_required_keys = {
            "criterion_id", "awarded_marks", "semantic_score", "entailment_score",
            "contradiction_probability", "lexical_score", "status", "evidence",
            "keyword_stuffing_detected", "feedback", "evaluator_type",
        }
        for crit in result["criteria"]:
            assert crit_required_keys.issubset(crit.keys())


# ---------------------------------------------------------------------------
# 7. Existing assessment records default to DESCRIPTIVE
# ---------------------------------------------------------------------------

class TestDefaultQuestionType:
    def test_assessment_question_model_default(self):
        """AssessmentQuestion.question_type column default must be DESCRIPTIVE."""
        aq = AssessmentQuestion(
            assignment_id="test-assignment",
            question_text="What is TCP?",
            reference_answer="TCP is connection-oriented.",
            max_marks=2.0,
        )
        # SQLAlchemy column default is applied at INSERT time; the Python-level
        # default is accessible via the column's default.arg.
        col_default = AssessmentQuestion.__table__.c.question_type.default.arg
        assert col_default == QUESTION_TYPE_DESCRIPTIVE

    def test_criterion_evaluation_model_default(self):
        """CriterionEvaluation.evaluator_type column default must be DESCRIPTIVE."""
        col_default = CriterionEvaluation.__table__.c.evaluator_type.default.arg
        assert col_default == QUESTION_TYPE_DESCRIPTIVE

    def test_submission_ocr_confidence_nullable(self):
        """Submission.ocr_confidence must be nullable (None for TEXT submissions)."""
        col = Submission.__table__.c.ocr_confidence
        assert col.nullable is True

    def test_null_question_type_falls_back_to_descriptive(self):
        """None question_type must route to DESCRIPTIVE (legacy record safety)."""
        router = EvaluatorRouter()
        with patch("app.services.evaluation_engine.EvaluationEngine") as MockEngine:
            mock_instance = MagicMock()
            mock_instance.evaluate_submission.return_value = {
                "total_score": 0.0, "max_score": 2.0, "percentage": 0.0,
                "processing_time": 0.01, "sentences": [],
                "criteria": [{"criterion_id": "c1", "description": "x",
                               "criterion_name": "x", "max_marks": 2.0,
                               "awarded_marks": 0.0, "semantic_score": 0.0,
                               "entailment_score": 0.0, "contradiction_probability": 0.0,
                               "lexical_score": 0.0, "status": "UNSUPPORTED",
                               "evidence": None, "missing_concepts": [],
                               "keyword_stuffing_detected": False, "feedback": "x"}],
                "diagnostic_summary": "x",
                "reliability": {"score": 1.0, "status": "RELIABLE", "issues": []},
                "confidence": {"confidence_score": 0.5, "confidence_level": "MEDIUM",
                               "review_required": False, "reasons": []},
            }
            MockEngine.return_value = mock_instance

            router.route(
                question_type=None,
                student_text=STUDENT_TEXT,
                rubric_criteria=SIMPLE_RUBRIC,
            )
            mock_instance.evaluate_submission.assert_called_once()

    def test_empty_string_question_type_falls_back_to_descriptive(self):
        """Empty string question_type must route to DESCRIPTIVE."""
        router = EvaluatorRouter()
        with patch("app.services.evaluation_engine.EvaluationEngine") as MockEngine:
            mock_instance = MagicMock()
            mock_instance.evaluate_submission.return_value = {
                "total_score": 0.0, "max_score": 2.0, "percentage": 0.0,
                "processing_time": 0.01, "sentences": [],
                "criteria": [], "diagnostic_summary": "x",
                "reliability": {"score": 1.0, "status": "RELIABLE", "issues": []},
                "confidence": {"confidence_score": 0.5, "confidence_level": "MEDIUM",
                               "review_required": False, "reasons": []},
            }
            MockEngine.return_value = mock_instance

            router.route(
                question_type="",
                student_text=STUDENT_TEXT,
                rubric_criteria=SIMPLE_RUBRIC,
            )
            mock_instance.evaluate_submission.assert_called_once()

    def test_unknown_question_type_falls_back_to_descriptive(self):
        """Unknown question_type string must route to DESCRIPTIVE with a warning."""
        router = EvaluatorRouter()
        with patch("app.services.evaluation_engine.EvaluationEngine") as MockEngine:
            mock_instance = MagicMock()
            mock_instance.evaluate_submission.return_value = {
                "total_score": 0.0, "max_score": 2.0, "percentage": 0.0,
                "processing_time": 0.01, "sentences": [],
                "criteria": [], "diagnostic_summary": "x",
                "reliability": {"score": 1.0, "status": "RELIABLE", "issues": []},
                "confidence": {"confidence_score": 0.5, "confidence_level": "MEDIUM",
                               "review_required": False, "reasons": []},
            }
            MockEngine.return_value = mock_instance

            router.route(
                question_type="ESSAY",  # not in VALID_QUESTION_TYPES
                student_text=STUDENT_TEXT,
                rubric_criteria=SIMPLE_RUBRIC,
            )
            mock_instance.evaluate_submission.assert_called_once()


# ---------------------------------------------------------------------------
# OCR confidence safety
# ---------------------------------------------------------------------------

class TestOCRConfidenceSafety:
    @pytest.mark.parametrize("qtype", [
        QUESTION_TYPE_WORKFLOW,
        QUESTION_TYPE_STRUCTURED,
    ])
    def test_low_ocr_confidence_returns_ocr_review_required(self, qtype):
        """
        WORKFLOW/STRUCTURED with ocr_confidence below threshold must return
        OCR_REVIEW_REQUIRED status, not NOT_IMPLEMENTED.
        """
        router = EvaluatorRouter()
        result = router.route(
            question_type=qtype,
            student_text="some text",
            rubric_criteria=SIMPLE_RUBRIC,
            ocr_confidence=OCR_CONFIDENCE_THRESHOLD - 1.0,
        )
        for crit in result["criteria"]:
            assert crit["status"] == STATUS_OCR_REVIEW_REQUIRED
            assert crit["awarded_marks"] == 0.0
            assert crit.get("ocr_review_required") is True

    def test_mathematical_low_ocr_confidence_returns_ocr_review_required(self):
        """
        Phase 3: MATHEMATICAL with low OCR confidence must return
        OCR_REVIEW_REQUIRED (mathematical evaluator enforces this gate).
        """
        router = EvaluatorRouter()
        result = router.route(
            question_type=QUESTION_TYPE_MATHEMATICAL,
            student_text="some text",
            rubric_criteria=SIMPLE_RUBRIC,
            reference_approved=True,
            ocr_confidence=OCR_CONFIDENCE_THRESHOLD - 1.0,
        )
        for crit in result["criteria"]:
            assert crit["status"] == STATUS_OCR_REVIEW_REQUIRED
            assert crit["awarded_marks"] == 0.0

    @pytest.mark.parametrize("qtype", [
        QUESTION_TYPE_WORKFLOW,
        QUESTION_TYPE_STRUCTURED,
    ])
    def test_high_ocr_confidence_returns_not_implemented(self, qtype):
        """
        WORKFLOW/STRUCTURED with ocr_confidence at or above threshold must
        return NOT_IMPLEMENTED (not OCR_REVIEW_REQUIRED).
        """
        router = EvaluatorRouter()
        result = router.route(
            question_type=qtype,
            student_text="some text",
            rubric_criteria=SIMPLE_RUBRIC,
            ocr_confidence=OCR_CONFIDENCE_THRESHOLD + 10.0,
        )
        for crit in result["criteria"]:
            assert crit["status"] == STATUS_NOT_IMPLEMENTED

    def test_low_ocr_confidence_descriptive_not_intercepted_by_router(self):
        """
        DESCRIPTIVE question with low OCR confidence must NOT be intercepted by
        the router. It must still call EvaluationEngine (PS6 handles it internally).
        """
        router = EvaluatorRouter()
        with patch("app.services.evaluation_engine.EvaluationEngine") as MockEngine:
            mock_instance = MagicMock()
            mock_instance.evaluate_submission.return_value = {
                "total_score": 0.0, "max_score": 2.0, "percentage": 0.0,
                "processing_time": 0.01, "sentences": [],
                "criteria": [], "diagnostic_summary": "x",
                "reliability": {"score": 1.0, "status": "RELIABLE", "issues": []},
                "confidence": {"confidence_score": 0.3, "confidence_level": "LOW",
                               "review_required": True, "reasons": []},
            }
            MockEngine.return_value = mock_instance

            router.route(
                question_type=QUESTION_TYPE_DESCRIPTIVE,
                student_text="blurry text",
                rubric_criteria=SIMPLE_RUBRIC,
                ocr_confidence=20.0,  # very low
            )
            # Router must still delegate to PS6 — not return OCR_REVIEW_REQUIRED
            mock_instance.evaluate_submission.assert_called_once()

    def test_none_ocr_confidence_workflow_returns_not_implemented(self):
        """
        WORKFLOW with ocr_confidence=None (TEXT submission) must return
        NOT_IMPLEMENTED, not OCR_REVIEW_REQUIRED.
        """
        router = EvaluatorRouter()
        result = router.route(
            question_type=QUESTION_TYPE_WORKFLOW,
            student_text="x = 42",
            rubric_criteria=SIMPLE_RUBRIC,
            ocr_confidence=None,
        )
        for crit in result["criteria"]:
            assert crit["status"] == STATUS_NOT_IMPLEMENTED

    def test_mathematical_none_ocr_confidence_approved_evaluates(self):
        """
        Phase 3: MATHEMATICAL with ocr_confidence=None and reference_approved=True
        must attempt evaluation (not return OCR_REVIEW_REQUIRED).
        """
        from app.services.evaluator_contracts import STATUS_MATHEMATICAL_EVALUATED
        router = EvaluatorRouter()
        result = router.route(
            question_type=QUESTION_TYPE_MATHEMATICAL,
            student_text="42",
            rubric_criteria=[{"id": "c1", "description": "Final answer", "max_marks": 2.0, "keywords": []}],
            reference_answer="42",
            reference_approved=True,
            ocr_confidence=None,
        )
        # Must not be OCR_REVIEW_REQUIRED; must be a mathematical status
        for crit in result["criteria"]:
            assert crit["status"] != STATUS_OCR_REVIEW_REQUIRED
            assert crit["status"] != STATUS_NOT_IMPLEMENTED


# ---------------------------------------------------------------------------
# 8. PS6 regression guard — existing scoring tests must still pass
# ---------------------------------------------------------------------------

class TestPS6RegressionGuard:
    """
    Verify that the existing PS6 scoring behaviour is completely unchanged
    when routing through EvaluatorRouter with DESCRIPTIVE question type.
    """

    def test_full_correct_answer_still_earns_full_marks(self):
        router = EvaluatorRouter()
        rubric = [
            {
                "id": "c1",
                "description": "TCP is a connection-oriented protocol.",
                "max_marks": 2.0,
                "keywords": ["connection-oriented", "protocol"],
            }
        ]
        answer = "TCP is a connection-oriented protocol that establishes a connection before transmitting data."
        result = router.route(
            question_type=QUESTION_TYPE_DESCRIPTIVE,
            student_text=answer,
            rubric_criteria=rubric,
        )
        assert result["total_score"] == 2.0
        assert result["criteria"][0]["status"] == "ENTAILED"

    def test_contradicted_answer_still_earns_zero(self):
        router = EvaluatorRouter()
        rubric = [
            {
                "id": "c1",
                "description": "TCP is a connection-oriented protocol.",
                "max_marks": 2.0,
                "keywords": ["connection-oriented"],
            }
        ]
        answer = "TCP is not a connection-oriented protocol and never establishes connections."
        result = router.route(
            question_type=QUESTION_TYPE_DESCRIPTIVE,
            student_text=answer,
            rubric_criteria=rubric,
        )
        assert result["total_score"] == 0.0
        assert result["criteria"][0]["status"] == "CONTRADICTED"

    def test_tcp_handshake_regression_full_credit(self):
        """
        The canonical TCP three-way handshake regression test must still pass
        when routed through EvaluatorRouter.
        """
        router = EvaluatorRouter()
        rubric = [
            {"id": "c1", "description": "Client sends SYN packet", "max_marks": 2.0, "keywords": ["client", "SYN", "packet"]},
            {"id": "c2", "description": "Server responds with SYN-ACK packet", "max_marks": 2.0, "keywords": ["server", "SYN-ACK"]},
            {"id": "c3", "description": "Client sends ACK packet", "max_marks": 2.0, "keywords": ["client", "ACK"]},
            {"id": "c4", "description": "Connection established and data transfer begins", "max_marks": 2.0, "keywords": ["connection", "established", "data"]},
        ]
        answer = (
            "The TCP three-way handshake is used to establish a reliable connection between a client and a server. "
            "First, the client sends a SYN packet to request a connection. "
            "The server responds with a SYN-ACK packet to acknowledge the request and synchronize its sequence number. "
            "Finally, the client sends an ACK packet to acknowledge the server. "
            "After these three steps, the TCP connection is established and data transmission can begin."
        )
        result = router.route(
            question_type=QUESTION_TYPE_DESCRIPTIVE,
            student_text=answer,
            rubric_criteria=rubric,
        )
        assert result["total_score"] == 8.0
        assert result["max_score"] == 8.0
        assert result["percentage"] == 100.0
        for crit in result["criteria"]:
            assert crit["status"] == "ENTAILED"
            assert crit["awarded_marks"] == crit["max_marks"]
            assert crit["keyword_stuffing_detected"] is False


# ---------------------------------------------------------------------------
# Valid question types constant
# ---------------------------------------------------------------------------

class TestValidQuestionTypes:
    def test_all_four_types_in_valid_set(self):
        assert QUESTION_TYPE_DESCRIPTIVE in VALID_QUESTION_TYPES
        assert QUESTION_TYPE_MATHEMATICAL in VALID_QUESTION_TYPES
        assert QUESTION_TYPE_WORKFLOW in VALID_QUESTION_TYPES
        assert QUESTION_TYPE_STRUCTURED in VALID_QUESTION_TYPES

    def test_valid_set_has_exactly_four_members(self):
        assert len(VALID_QUESTION_TYPES) == 4
