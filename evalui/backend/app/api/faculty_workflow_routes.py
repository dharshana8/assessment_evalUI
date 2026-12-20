from app.models.db_models import Submission, Evaluation, CriterionEvaluation, TeacherOverride
import json
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import require_roles
from app.database.database import get_db
from app.models.db_models import (
    Submission, Evaluation,
    AssessmentQuestion,
    Assignment,
    ReferenceDocument,
    RubricCriterion,
    User,
    VerificationHistory,
    QUESTION_TYPE_DESCRIPTIVE,
    VALID_QUESTION_TYPES,
)
from app.services.ps2_verification_service import PS2VerificationService
from app.services.rag_service import RAGService

router = APIRouter(prefix="/faculty", tags=["Faculty Workflow"])
_rag_service = RAGService()
_ps2_service = PS2VerificationService()

FACULTY_ADMIN_ROLES = ("PLATFORM_ADMIN", "ORG_ADMIN", "STAFF", "INSTRUCTOR")


class RubricCriterionInput(BaseModel):
    description: str = Field(..., min_length=1)
    max_marks: float = Field(..., gt=0)
    keywords: List[str] = Field(default_factory=list)


class QuestionCreateInput(BaseModel):
    question_text: str = Field(..., min_length=1)
    reference_answer: str = Field(..., min_length=1)
    max_marks: float = Field(..., gt=0)
    topic: Optional[str] = None
    # question_type controls evaluator routing. Defaults to DESCRIPTIVE so all
    # existing assessments continue to use the PS6 engine unchanged.
    question_type: Optional[str] = Field(default=QUESTION_TYPE_DESCRIPTIVE)
    rubric_criteria: Optional[List[RubricCriterionInput]] = None


class FacultyAssessmentCreate(BaseModel):
    title: str = Field(..., min_length=1)
    subject: str = Field(..., min_length=1)
    instructions: Optional[str] = None
    questions: List[QuestionCreateInput] = Field(..., min_length=1)


class QuestionEditInput(BaseModel):
    reference_answer: str = Field(..., min_length=1)


class QuestionReviewInput(BaseModel):
    action: str = Field(..., description="APPROVE or REJECT")


def _check_assignment_owner(assignment: Assignment, current_user: User) -> None:
    if current_user.role in ("STAFF", "INSTRUCTOR") and assignment.created_by != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to access this assessment.")


@router.get("/dashboard-summary")
def get_dashboard_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*FACULTY_ADMIN_ROLES)),
):
    doc_q = db.query(ReferenceDocument)
    asm_q = db.query(Assignment)
    if current_user.role in ("STAFF", "INSTRUCTOR"):
        doc_q = doc_q.filter(ReferenceDocument.faculty_id == current_user.id)
        asm_q = asm_q.filter(Assignment.created_by == current_user.id)


    assessments = asm_q.all()
    asm_ids = [a.id for a in assessments]
    submissions_list = db.query(Submission).filter(Submission.assignment_id.in_(asm_ids)).all() if asm_ids else []
    sub_ids = [s.id for s in submissions_list]
    all_evals = (
        db.query(Evaluation)
        .filter(Evaluation.submission_id.in_(sub_ids))
        .order_by(Evaluation.created_at.desc(), Evaluation.id.desc())
        .all()
        if sub_ids else []
    )
    latest_by_sub = {}
    for ev in all_evals:
        if ev.submission_id not in latest_by_sub:
            latest_by_sub[ev.submission_id] = ev
    evaluations = list(latest_by_sub.values())
    history = db.query(VerificationHistory)
    if current_user.role in ("STAFF", "INSTRUCTOR"):
        history = history.filter(VerificationHistory.faculty_id == current_user.id)
    total = len(submissions_list)
    scores = [e.total_score / e.max_score * 100 for e in evaluations if e.max_score > 0]
    awaiting_verification = 0
    awaiting_approval = 0
    published = 0

    for a in assessments:
        if a.is_published:
            published += 1
        qs = db.query(AssessmentQuestion).filter(AssessmentQuestion.assignment_id == a.id).all()
        if any(q.verification_status in ("UNVERIFIED", "INVALIDATED", "INCONCLUSIVE") for q in qs):
            awaiting_verification += 1
        elif qs and any(q.review_status != "APPROVED" for q in qs):
            awaiting_approval += 1

    return {
        "total_submissions": total,
        "completed_evaluations": len(evaluations),
        "pending_evaluations": total - len(evaluations),
        "average_ai_percent": round(sum(scores) / len(scores), 1) if scores else None,
        "duplicate_flags": sum(bool(e.duplicate_flag) for e in evaluations),
        "verification_runs": history.count(),
        "total_reference_documents": doc_q.count(),
        "total_assessments": len(assessments),
        "awaiting_verification": awaiting_verification,
        "awaiting_approval": awaiting_approval,
        "published_assessments": published,
    }


@router.post("/assessments")
def create_faculty_assessment(
    payload: FacultyAssessmentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*FACULTY_ADMIN_ROLES)),
):
    total_marks = sum(q.max_marks for q in payload.questions)
    combined_question = "\n\n".join(f"Q{i+1}: {q.question_text}" for i, q in enumerate(payload.questions))
    combined_ref = "\n\n".join(q.reference_answer for q in payload.questions)

    assignment = Assignment(
        title=payload.title.strip(),
        subject=payload.subject.strip(),
        question=combined_question,
        reference_answer=combined_ref,
        total_marks=total_marks,
        created_by=current_user.id,
        is_published=False,
    )
    db.add(assignment)
    db.flush()

    created_questions = []
    for idx, q in enumerate(payload.questions):
        # Validate and normalise question_type; unknown values fall back to DESCRIPTIVE.
        raw_qt = (q.question_type or QUESTION_TYPE_DESCRIPTIVE).strip().upper()
        resolved_qt = raw_qt if raw_qt in VALID_QUESTION_TYPES else QUESTION_TYPE_DESCRIPTIVE

        aq = AssessmentQuestion(
            assignment_id=assignment.id,
            question_text=q.question_text.strip(),
            reference_answer=q.reference_answer.strip(),
            max_marks=q.max_marks,
            topic=q.topic.strip() if q.topic else None,
            question_type=resolved_qt,
            verification_status="UNVERIFIED",
            review_status="PENDING",
        )
        db.add(aq)
        db.flush()

        if q.rubric_criteria:
            for r_idx, r_item in enumerate(q.rubric_criteria):
                rc = RubricCriterion(
                    assignment_id=assignment.id,
                    question_id=aq.id,
                    description=r_item.description.strip(),
                    max_marks=r_item.max_marks,
                    keywords=json.dumps(r_item.keywords or []),
                    order=idx * 100 + r_idx,
                )
                db.add(rc)
        else:
            rc = RubricCriterion(
                assignment_id=assignment.id,
                question_id=aq.id,
                description=q.question_text.strip(),
                max_marks=q.max_marks,
                keywords=json.dumps([]),
                order=idx,
            )
            db.add(rc)
        created_questions.append(
            {
                "id": aq.id,
                "question_text": aq.question_text,
                "reference_answer": aq.reference_answer,
                "max_marks": aq.max_marks,
                "topic": aq.topic,
                "question_type": aq.question_type,
                "verification_status": aq.verification_status,
                "review_status": aq.review_status,
            }
        )

    db.commit()
    return {
        "id": assignment.id,
        "title": assignment.title,
        "subject": assignment.subject,
        "total_marks": assignment.total_marks,
        "is_published": assignment.is_published,
        "questions": created_questions,
    }


@router.get("/assessments")
def list_faculty_assessments(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*FACULTY_ADMIN_ROLES)),
):
    query = db.query(Assignment)
    if current_user.role in ("STAFF", "INSTRUCTOR"):
        query = query.filter(Assignment.created_by == current_user.id)
    assignments = query.order_by(Assignment.created_at.desc()).all()

    out = []
    for a in assignments:
        qs = db.query(AssessmentQuestion).filter(AssessmentQuestion.assignment_id == a.id).all()
        out.append(
            {
                "id": a.id,
                "title": a.title,
                "subject": a.subject,
                "total_marks": a.total_marks,
                "is_published": bool(a.is_published),
                "created_at": a.created_at,
                "questions": [
                    {
                        "id": q.id,
                        "question_text": q.question_text,
                        "reference_answer": q.reference_answer,
                        "max_marks": q.max_marks,
                        "topic": q.topic,
                        "question_type": getattr(q, "question_type", QUESTION_TYPE_DESCRIPTIVE),
                        "verification_status": q.verification_status,
                        "review_status": q.review_status,
                        "approved_by": q.approved_by,
                        "approved_at": q.approved_at,
                        "latest_verification": json.loads(q.latest_verification_json)
                        if q.latest_verification_json
                        else None,
                    }
                    for q in qs
                ],
            }
        )
    return out


@router.post("/questions/{question_id}/verify")
def verify_question_with_ps2(
    question_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*FACULTY_ADMIN_ROLES)),
):
    q = db.query(AssessmentQuestion).filter(AssessmentQuestion.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Question not found.")
    assignment = db.query(Assignment).filter(Assignment.id == q.assignment_id).first()
    _check_assignment_owner(assignment, current_user)

    from app.services.text_processor import TextProcessor

    claim_sents = [s["text"] for s in TextProcessor.segment_sentences(q.reference_answer)] or [q.reference_answer]
    seen_chunk_ids = set()
    chunks = []
    for c_sent in claim_sents:
        for ch in _rag_service.retrieve_relevant_chunks(
            db=db,
            faculty_id=current_user.id,
            query_text=c_sent,
            top_k=2,
            min_score=0.30,
        ):
            if ch["chunk_id"] not in seen_chunk_ids:
                seen_chunk_ids.add(ch["chunk_id"])
                chunks.append(ch)

    source_context = "\n".join(c["content"] for c in chunks) if chunks else None
    try:
        ps2_result = _ps2_service.verify(
            response_text=q.reference_answer,
            source_context=source_context,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    citations = [
        {
            "document_name": c["document_name"],
            "page_number": c["page_number"],
            "score": c["score"],
            "snippet": c["content"][:220],
            "matched_claim_ids": [
                item["claim_id"] for item in ps2_result["supporting_evidence"]
                if item["source_text"] in c["content"]
            ],
        }
        for c in chunks
    ]
    enriched_report = {
        **ps2_result,
        "source_citations": citations,
        "source_chunks_found": len(chunks),
    }

    q.verification_status = "VERIFIED" if source_context else "INCONCLUSIVE"
    q.latest_verification_json = json.dumps(enriched_report)

    hist = VerificationHistory(
        question_id=q.id,
        faculty_id=current_user.id,
        reference_answer_snapshot=q.reference_answer,
        reliability_score=ps2_result.get("reliability_score"),
        verdict=ps2_result.get("verdict"),
        report_json=json.dumps(enriched_report),
    )
    db.add(hist)
    db.commit()

    return {
        "question_id": q.id,
        "verification_status": q.verification_status,
        "review_status": q.review_status,
        "report": enriched_report,
    }


@router.put("/questions/{question_id}")
def edit_question_reference_answer(
    question_id: str,
    payload: QuestionEditInput,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*FACULTY_ADMIN_ROLES)),
):
    q = db.query(AssessmentQuestion).filter(AssessmentQuestion.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Question not found.")
    assignment = db.query(Assignment).filter(Assignment.id == q.assignment_id).first()
    _check_assignment_owner(assignment, current_user)

    q.reference_answer = payload.reference_answer.strip()
    q.verification_status = "INVALIDATED"
    q.review_status = "PENDING"
    q.approved_by = None
    q.approved_at = None
    q.latest_verification_json = None

    # Sync Assignment.reference_answer for PS6
    all_qs = db.query(AssessmentQuestion).filter(AssessmentQuestion.assignment_id == assignment.id).all()
    assignment.reference_answer = "\n\n".join(item.reference_answer for item in all_qs)
    assignment.is_published = False

    db.commit()
    return {
        "question_id": q.id,
        "reference_answer": q.reference_answer,
        "verification_status": q.verification_status,
        "review_status": q.review_status,
    }


@router.put("/assessments/{assignment_id}/rubric")
def update_assessment_rubric(
    assignment_id: str,
    criteria: List[RubricCriterionInput],
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*FACULTY_ADMIN_ROLES)),
):
    """Edit or split rubric criteria for an existing assessment without deleting submissions."""
    assignment = db.query(Assignment).filter(Assignment.id == assignment_id).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assessment not found")
    if not criteria:
        raise HTTPException(status_code=400, detail="At least one rubric criterion is required")

    total_crit_marks = round(sum(float(c.max_marks) for c in criteria), 4)
    if abs(total_crit_marks - float(assignment.max_marks)) > 0.01:
        raise HTTPException(
            status_code=400,
            detail=f"Criterion marks ({total_crit_marks}) must equal assessment max_marks ({assignment.max_marks})",
        )

    # Replace only RubricCriterion rows for this assignment; preserve Assignment, Questions, and Submissions
    db.query(RubricCriterion).filter(RubricCriterion.assignment_id == assignment.id).delete()
    created = []
    for idx, c in enumerate(criteria):
        rc = RubricCriterion(
            assignment_id=assignment.id,
            description=c.description,
            max_marks=float(c.max_marks),
            keywords=json.dumps([]),
            order=idx,
        )
        db.add(rc)
        created.append(rc)
    db.commit()
    return {
        "assignment_id": assignment.id,
        "rubric_criteria": [
            {"id": c.id, "description": c.description, "max_marks": c.max_marks, "order": c.order}
            for c in created
        ],
    }


@router.post("/questions/{question_id}/review")
def review_question(
    question_id: str,
    payload: QuestionReviewInput,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*FACULTY_ADMIN_ROLES)),
):
    q = db.query(AssessmentQuestion).filter(AssessmentQuestion.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Question not found.")
    assignment = db.query(Assignment).filter(Assignment.id == q.assignment_id).first()
    _check_assignment_owner(assignment, current_user)

    action = payload.action.strip().upper()
    if action not in ("APPROVE", "REJECT"):
        raise HTTPException(status_code=400, detail="action must be APPROVE or REJECT.")

    if action == "APPROVE":
        if q.verification_status != "VERIFIED":
            raise HTTPException(
                status_code=400,
                detail="Question must be verified with PS2 before it can be approved.",
            )
        q.review_status = "APPROVED"
        q.approved_by = current_user.id
        q.approved_at = datetime.utcnow()
    else:
        q.review_status = "REJECTED"
        q.approved_by = None
        q.approved_at = None

    db.commit()
    return {
        "question_id": q.id,
        "review_status": q.review_status,
        "approved_by": q.approved_by,
        "approved_at": q.approved_at,
    }


@router.post("/assessments/{assignment_id}/publish")
def publish_assessment(
    assignment_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*FACULTY_ADMIN_ROLES)),
):
    assignment = db.query(Assignment).filter(Assignment.id == assignment_id).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assessment not found.")
    _check_assignment_owner(assignment, current_user)

    if assignment.is_published:
        raise HTTPException(status_code=400, detail="Assessment is already published.")

    qs = db.query(AssessmentQuestion).filter(AssessmentQuestion.assignment_id == assignment.id).all()
    if not qs:
        raise HTTPException(status_code=400, detail="Assessment has no questions to publish.")

    unverified = [q.id for q in qs if q.verification_status != "VERIFIED"]
    if unverified:
        raise HTTPException(
            status_code=400,
            detail="All questions must have a current PS2 verification result before publishing.",
        )

    unapproved = [q.id for q in qs if q.review_status != "APPROVED"]
    if unapproved:
        raise HTTPException(
            status_code=400,
            detail="All questions must be verified and approved before publishing.",
        )

    assignment.is_published = True
    db.commit()
    return {"id": assignment.id, "is_published": True}


@router.delete("/assessments/{assignment_id}")
def delete_faculty_assessment(
    assignment_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*FACULTY_ADMIN_ROLES)),
):
    assignment = db.query(Assignment).filter(Assignment.id == assignment_id).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assessment not found.")
    _check_assignment_owner(assignment, current_user)

    q_ids = [q.id for q in db.query(AssessmentQuestion.id).filter(AssessmentQuestion.assignment_id == assignment_id).all()]
    sub_ids = [s.id for s in db.query(Submission.id).filter(Submission.assignment_id == assignment_id).all()]
    eval_ids = [e.id for e in db.query(Evaluation.id).filter(Evaluation.submission_id.in_(sub_ids)).all()] if sub_ids else []
    ce_ids = [c.id for c in db.query(CriterionEvaluation.id).filter(CriterionEvaluation.evaluation_id.in_(eval_ids)).all()] if eval_ids else []

    if q_ids:
        db.query(VerificationHistory).filter(VerificationHistory.question_id.in_(q_ids)).delete(synchronize_session=False)
        db.query(AssessmentQuestion).filter(AssessmentQuestion.id.in_(q_ids)).delete(synchronize_session=False)
    if ce_ids:
        db.query(TeacherOverride).filter(TeacherOverride.criterion_evaluation_id.in_(ce_ids)).delete(synchronize_session=False)
        db.query(CriterionEvaluation).filter(CriterionEvaluation.id.in_(ce_ids)).delete(synchronize_session=False)
    if eval_ids:
        db.query(Evaluation).filter(Evaluation.id.in_(eval_ids)).delete(synchronize_session=False)
    if sub_ids:
        db.query(Submission).filter(Submission.id.in_(sub_ids)).delete(synchronize_session=False)
    db.query(RubricCriterion).filter(RubricCriterion.assignment_id == assignment_id).delete(synchronize_session=False)
    db.query(Assignment).filter(Assignment.id == assignment_id).delete(synchronize_session=False)
    db.commit()
    return {"status": "ok", "deleted_id": assignment_id}


@router.get("/verification-history")
def get_verification_history(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*FACULTY_ADMIN_ROLES)),
):
    query = db.query(VerificationHistory)
    if current_user.role in ("STAFF", "INSTRUCTOR"):
        query = query.filter(VerificationHistory.faculty_id == current_user.id)
    records = query.order_by(VerificationHistory.created_at.desc()).limit(50).all()
    return [
        {
            "id": r.id,
            "question_id": r.question_id,
            "reference_answer_snapshot": r.reference_answer_snapshot,
            "reliability_score": r.reliability_score,
            "verdict": r.verdict,
            "report": json.loads(r.report_json),
            "created_at": r.created_at,
        }
        for r in records
    ]
