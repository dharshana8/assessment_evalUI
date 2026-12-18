from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.database.database import Base, get_db
from app.core.security import create_access_token
from app.models.db_models import (
    User,
    Assignment,
    AssessmentQuestion,
    RubricCriterion,
    Submission,
    Evaluation,
    CriterionEvaluation,
)
from app.services.learning_gap_service import LearningGapService


def _setup_test_db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    LearningGapService._cache.clear()
    return TestingSessionLocal


def test_learning_gap_analytics_end_to_end():
    TestingSessionLocal = _setup_test_db()
    db = TestingSessionLocal()

    faculty = User(id="fac-1", name="Dr. Faculty", email="fac@test.edu", role="INSTRUCTOR")
    s1 = User(id="stu-1", name="S1", email="s1@test.edu", role="STUDENT")
    s2 = User(id="stu-2", name="S2", email="s2@test.edu", role="STUDENT")
    s3 = User(id="stu-3", name="S3", email="s3@test.edu", role="STUDENT")
    db.add_all([faculty, s1, s2, s3])
    db.commit()

    client = TestClient(app)
    fac_headers = {"Authorization": f"Bearer {create_access_token(faculty.id, faculty.email, faculty.role)}"}
    stu_headers = {"Authorization": f"Bearer {create_access_token(s1.id, s1.email, s1.role)}"}

    # 8. Empty dataset
    r_empty = client.get("/api/v1/evaluations/learning-gaps", headers=fac_headers)
    assert r_empty.status_code == 200
    assert r_empty.json()["total_students_evaluated"] == 0

    # 9. Student access returns 403
    r_403 = client.get("/api/v1/evaluations/learning-gaps", headers=stu_headers)
    assert r_403.status_code == 403

    # Create published & approved assignment with 2 criteria
    asm = Assignment(
        id="asm-1",
        title="DBMS Normalization",
        subject="DBMS",
        question="Explain 2NF and 3NF",
        reference_answer="2NF removes partial dependency. 3NF removes transitive dependency.",
        total_marks=6.0,
        is_published=True,
        created_by=faculty.id,
    )
    q1 = AssessmentQuestion(
        id="q-1",
        assignment_id="asm-1",
        question_text="Explain 2NF and 3NF",
        reference_answer="2NF removes partial dependency. 3NF removes transitive dependency.",
        max_marks=6.0,
        topic="Normalization",
        verification_status="VERIFIED",
        review_status="APPROVED",
    )
    c1 = RubricCriterion(id="c-1", assignment_id="asm-1", description="Explanation of 2NF", max_marks=3.0, order=0)
    c2 = RubricCriterion(id="c-2", assignment_id="asm-1", description="Explanation of 3NF", max_marks=3.0, order=1)
    db.add_all([asm, q1, c1, c2])

    # S1: 2 submissions (multiple attempts) -> latest should count once
    from datetime import datetime, timedelta
    sub1_old = Submission(id="sub-1a", assignment_id="asm-1", student_id="stu-1", content="old", input_type="TEXT")
    ev1_old = Evaluation(id="ev-1a", submission_id="sub-1a", total_score=0.0, max_score=6.0, confidence_score=0.8, processing_time=0.1, created_at=datetime.utcnow() - timedelta(minutes=5))
    sub1_new = Submission(id="sub-1b", assignment_id="asm-1", student_id="stu-1", content="2NF removes transitive dependency", input_type="TEXT")
    ev1_new = Evaluation(id="ev-1b", submission_id="sub-1b", total_score=3.0, max_score=6.0, confidence_score=0.8, processing_time=0.1)
    ce1_c1 = CriterionEvaluation(
        id="ce-1", evaluation_id="ev-1b", criterion_id="c-1", awarded_marks=0.0,
        semantic_score=0.4, entailment_score=0.1, contradiction_probability=0.8, lexical_score=0.2,
        status="CONTRADICTED", evidence_text="2NF removes transitive dependency.", feedback="Confused 2NF with 3NF."
    )
    ce1_c2 = CriterionEvaluation(
        id="ce-2", evaluation_id="ev-1b", criterion_id="c-2", awarded_marks=3.0,
        semantic_score=0.9, entailment_score=0.9, contradiction_probability=0.0, lexical_score=0.9,
        status="ENTAILED", evidence_text="3NF removes transitive dependency.", feedback="Correct."
    )

    # S2: Same misconception on 2NF, missing 3NF
    sub2 = Submission(id="sub-2", assignment_id="asm-1", student_id="stu-2", content="2NF eliminates transitive dependency.", input_type="TEXT")
    ev2 = Evaluation(id="ev-2", submission_id="sub-2", total_score=0.0, max_score=6.0, confidence_score=0.8, processing_time=0.1)
    ce2_c1 = CriterionEvaluation(
        id="ce-3", evaluation_id="ev-2", criterion_id="c-1", awarded_marks=0.0,
        semantic_score=0.4, entailment_score=0.1, contradiction_probability=0.85, lexical_score=0.2,
        status="CONTRADICTED", evidence_text="2NF eliminates transitive dependency.", feedback="Confused 2NF with 3NF."
    )
    ce2_c2 = CriterionEvaluation(
        id="ce-4", evaluation_id="ev-2", criterion_id="c-2", awarded_marks=0.0,
        semantic_score=0.0, entailment_score=0.0, contradiction_probability=0.0, lexical_score=0.0,
        status="MISSING", evidence_text="", feedback="Missing."
    )

    # S3: Correct on both
    sub3 = Submission(id="sub-3", assignment_id="asm-1", student_id="stu-3", content="Both correct", input_type="TEXT")
    ev3 = Evaluation(id="ev-3", submission_id="sub-3", total_score=6.0, max_score=6.0, confidence_score=0.95, processing_time=0.1)
    ce3_c1 = CriterionEvaluation(
        id="ce-5", evaluation_id="ev-3", criterion_id="c-1", awarded_marks=3.0,
        semantic_score=0.9, entailment_score=0.9, contradiction_probability=0.0, lexical_score=0.9,
        status="ENTAILED", evidence_text="2NF removes partial dependency.", feedback="Correct."
    )
    ce3_c2 = CriterionEvaluation(
        id="ce-6", evaluation_id="ev-3", criterion_id="c-2", awarded_marks=3.0,
        semantic_score=0.9, entailment_score=0.9, contradiction_probability=0.0, lexical_score=0.9,
        status="ENTAILED", evidence_text="3NF removes transitive dependency.", feedback="Correct."
    )

    db.add_all([sub1_old, ev1_old, sub1_new, ev1_new, ce1_c1, ce1_c2, sub2, ev2, ce2_c1, ce2_c2, sub3, ev3, ce3_c1, ce3_c2])
    db.commit()

    # 10. Faculty retrieves aggregated analytics
    r_fac = client.get("/api/v1/evaluations/learning-gaps?assignment_id=asm-1", headers=fac_headers)
    assert r_fac.status_code == 200
    body = r_fac.json()
    assert body["total_students_evaluated"] == 3
    assert len(body["criterion_gaps"]) == 2
    # c-1: 2 of 3 students struggled (66.7%)
    c1_gap = next(g for g in body["criterion_gaps"] if g["criterion_id"] == "c-1")
    assert c1_gap["struggle_count"] == 2
    assert c1_gap["struggle_percentage"] == 66.7
    assert c1_gap["contradiction_count"] == 2
    assert len(body["misconception_groups"]) >= 1
    assert body["misconception_groups"][0]["student_count"] == 2

    db.close()
    app.dependency_overrides.clear()
