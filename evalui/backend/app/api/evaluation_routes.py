import json
from typing import List, Dict, Any, Optional
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.database.database import get_db
from app.models.db_models import AssessmentQuestion, Submission, Assignment, Evaluation, CriterionEvaluation, TeacherOverride, User
from app.schemas.evaluation import EvaluationResponse, SourceProvenance, OverrideCreate, CriterionEvaluationResponse, ReliabilitySchema, DuplicateSchema, ConfidenceSchema, InternalEvaluationResult, build_internal_evaluation_result
from app.core.model_manager import model_manager
from app.core.security import get_current_user, require_roles
from app.services.evaluator_router import EvaluatorRouter
from app.services.duplicate_engine import DuplicateEngine
from app.services.confidence_engine import ConfidenceEngine
from app.services.report_service import ReportService
from app.services.text_processor import TextProcessor
from app.services.feedback_engine import FeedbackEngine
from app.models.db_models import QUESTION_TYPE_DESCRIPTIVE

router = APIRouter(prefix="/evaluations", tags=["Evaluations"], dependencies=[Depends(get_current_user)])

class EvaluateRequest(BaseModel):
    submission_id: str = Field(..., description="ID of submission to evaluate")


class SelfCheckRequest(BaseModel):
    assignment_id: str
    content: str = Field(..., min_length=1)

@router.post("", response_model=EvaluationResponse)
@router.post("/evaluate", response_model=EvaluationResponse)
def trigger_evaluation(
    payload: EvaluateRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    if not model_manager.is_ready():
        raise HTTPException(
            status_code=503,
            detail="AI evaluation engine is still warming up. Please wait a moment."
        )

    submission = db.query(Submission).filter(Submission.id == payload.submission_id).first()
    if not submission:
        raise HTTPException(status_code=404, detail="Submission not found")

    assignment = db.query(Assignment).filter(Assignment.id == submission.assignment_id).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found")

    if current_user.role == "STUDENT" and submission.student_id != current_user.id:
        raise HTTPException(403, "Cannot evaluate another student's submission")
    if current_user.role in ("STAFF", "INSTRUCTOR") and assignment.created_by != current_user.id:
        raise HTTPException(403, "Assignment belongs to another instructor")

    # Clean existing evaluation if re-evaluating this exact submission
    existing_evals = db.query(Evaluation).filter(Evaluation.submission_id == submission.id).all()
    if existing_evals and (current_user.role == "STUDENT" or any(
        criterion.teacher_overrides for evaluation in existing_evals
        for criterion in evaluation.criterion_evaluations
    )):
        return get_evaluation(existing_evals[0].id, db, current_user)
    for old_e in existing_evals:
        db.delete(old_e)
    if existing_evals:
        db.flush()

    # Format criteria for evaluation engine.
    # Faculty workflow creates questions and criteria in the same order.
    # Keep private answer keys out of student-facing criterion descriptions.
    questions = (db.query(AssessmentQuestion)
                 .filter(AssessmentQuestion.assignment_id == assignment.id)
                 .order_by(AssessmentQuestion.created_at, AssessmentQuestion.id).all())
    if questions and any(q.review_status != "APPROVED" for q in questions):
        raise HTTPException(status_code=400, detail="Faculty reference answer is pending approval.")

    rubric_list = []
    for c in sorted(assignment.rubric_criteria, key=lambda x: x.order):
        try:
            kws = json.loads(c.keywords) if c.keywords else []
            if not isinstance(kws, list):
                kws = [str(kws)] if kws is not None else []
        except Exception:
            kws = [k.strip() for k in str(c.keywords).split(",") if k.strip()]

        rubric_list.append({
            "id": c.id,
            "description": c.description,
            "max_marks": c.max_marks,
            "keywords": kws
        })

    # Determine question_type for routing.
    # Phase 3: build a per-criterion question type map so mixed-type assignments
    # route each criterion to the correct evaluator independently.
    # Also build per-question reference answer and approval state maps.
    question_type = QUESTION_TYPE_DESCRIPTIVE  # fallback for legacy assignments
    criteria_question_map: dict = {}
    question_reference_answers: dict = {}
    question_approval_states: dict = {}

    if questions:
        # Build a map from question_id → AssessmentQuestion for fast lookup
        q_by_id = {q.id: q for q in questions}

        # Map each rubric criterion to its question's type
        for c in assignment.rubric_criteria:
            q_id = getattr(c, "question_id", None)
            if q_id and q_id in q_by_id:
                qt = getattr(q_by_id[q_id], "question_type", None) or QUESTION_TYPE_DESCRIPTIVE
            else:
                # Legacy criterion with no question_id: use first question's type
                qt = getattr(questions[0], "question_type", None) or QUESTION_TYPE_DESCRIPTIVE
            criteria_question_map[c.id] = qt

        # Build per-question reference answer and approval state maps
        for q in questions:
            qt = getattr(q, "question_type", QUESTION_TYPE_DESCRIPTIVE) or QUESTION_TYPE_DESCRIPTIVE
            question_reference_answers[qt] = q.reference_answer
            question_approval_states[qt] = (q.review_status == "APPROVED")

        # Single question_type for uniform routing (used when map is homogeneous)
        qt0 = getattr(questions[0], "question_type", None)
        if qt0:
            question_type = qt0

        # If all criteria map to the same type, clear the map to use uniform routing
        # (avoids unnecessary overhead for single-type assignments)
        unique_types = set(criteria_question_map.values())
        if len(unique_types) <= 1:
            criteria_question_map = {}

    # Duplicate detection: check against prior submissions for this assignment (excluding current)
    prior_submissions = db.query(Submission).filter(
        Submission.assignment_id == assignment.id,
        Submission.id != submission.id
    ).all()
    candidate_list = [{"id": s.id, "content": s.content} for s in prior_submissions]
    domain_keywords = [kw for c in rubric_list for kw in (c.get("keywords") or [])]
    dup_engine = DuplicateEngine()
    dup_result = dup_engine.check_duplicate(
        target_text=submission.content,
        candidate_submissions=candidate_list,
        domain_keywords=domain_keywords
    )

    # Route to the correct evaluator via EvaluatorRouter.
    # DESCRIPTIVE → EvaluationEngine.evaluate_submission() called unchanged.
    # MATHEMATICAL → MathematicalEvaluator (Phase 3, active).
    # All other types → NOT_IMPLEMENTED result.
    # Mixed-type assignments: each criterion routed independently.
    ev_router = EvaluatorRouter()
    eval_result = ev_router.route(
        question_type=question_type,
        student_text=submission.content,
        rubric_criteria=rubric_list,
        question=assignment.question,
        reference_answer=assignment.reference_answer,
        duplicate_score=dup_result["duplicate_score"],
        duplicate_type=dup_result["duplicate_type"],
        reference_approved=bool(questions),
        ocr_confidence=submission.ocr_confidence,
        criteria_question_map=criteria_question_map if criteria_question_map else None,
        question_reference_answers=question_reference_answers if question_reference_answers else None,
        question_approval_states=question_approval_states if question_approval_states else None,
    )

    rel_info = eval_result.get("reliability", {})
    rel_score = rel_info.get("score", 1.0)
    rel_status = rel_info.get("status", "RELIABLE")
    rel_issues = json.dumps(rel_info.get("issues", []))

    # Confidence: use the value from the router if already computed (mixed-type
    # assignments compute confidence only from DESCRIPTIVE criteria to avoid skew).
    # For uniform DESCRIPTIVE assignments, fall back to ConfidenceEngine.
    router_conf = eval_result.get("confidence")
    if router_conf and router_conf.get("confidence_level") not in (None, ""):
        conf_info = router_conf
    else:
        conf_info = ConfidenceEngine().compute(
            evaluated_criteria=eval_result.get("criteria", []),
            reliability_score=rel_score,
            duplicate_score=dup_result["duplicate_score"],
            duplicate_type=dup_result["duplicate_type"]
        )

    # Persist in DB
    db_eval = Evaluation(
        submission_id=submission.id,
        total_score=eval_result["total_score"],
        max_score=eval_result["max_score"],
        processing_time=eval_result["processing_time"],
        diagnostic_summary=eval_result["diagnostic_summary"],
        reliability_score=rel_score,
        reliability_status=rel_status,
        reliability_issues=rel_issues,
        duplicate_flag=dup_result["duplicate_flag"],
        duplicate_type=dup_result["duplicate_type"],
        duplicate_score=dup_result["duplicate_score"],
        matched_submission_id=dup_result["matched_submission_id"],
        confidence_score=conf_info.get("confidence_score", 1.0),
        confidence_level=conf_info.get("confidence_level", "HIGH"),
        review_required=conf_info.get("review_required", False),
        confidence_reasons=json.dumps(conf_info.get("reasons", []))
    )
    db.add(db_eval)
    db.flush()

    for c_res in eval_result["criteria"]:
        ev_obj = c_res.get("evidence")
        ev_sent_id = ev_obj["sentence_id"] if ev_obj else None
        ev_text = ev_obj["text"] if ev_obj else None

        db_c_eval = CriterionEvaluation(
            evaluation_id=db_eval.id,
            criterion_id=c_res["criterion_id"],
            awarded_marks=c_res["awarded_marks"],
            semantic_score=c_res["semantic_score"],
            entailment_score=c_res["entailment_score"],
            contradiction_probability=c_res["contradiction_probability"],
            lexical_score=c_res["lexical_score"],
            status=c_res["status"],
            evidence_sentence_id=ev_sent_id,
            evidence_text=ev_text,
            keyword_stuffing_detected=c_res["keyword_stuffing_detected"],
            feedback=c_res["feedback"],
            evaluator_type=c_res.get("evaluator_type", QUESTION_TYPE_DESCRIPTIVE),
        )
        db.add(db_c_eval)

    db.commit()
    db.refresh(db_eval)

    return get_evaluation(db_eval.id, db, current_user)

@router.get("/learning-gaps")
def get_learning_gaps(
    assignment_id: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("STAFF", "INSTRUCTOR", "ORG_ADMIN", "PLATFORM_ADMIN")),
):
    """Faculty-only aggregated learning gap analytics and misconception groups."""
    from app.services.learning_gap_service import LearningGapService
    allowed_creators = None
    if current_user.role != "PLATFORM_ADMIN":
        from app.api.auth_routes import get_org_user_ids
        allowed_creators = get_org_user_ids(db, current_user)
    return LearningGapService.compute_learning_gaps(
        db=db,
        assignment_id=assignment_id,
        allowed_creator_ids=allowed_creators,
    )


@router.post("/self-check")
def self_check_submission(
    payload: SelfCheckRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Formative 'Self-Check Before Submit' for students: checks which rubric concepts
    are covered, partial, missing, or contradicting without saving or leaking the answer key."""
    assignment = db.query(Assignment).filter(Assignment.id == payload.assignment_id).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found")
    if current_user.role == "STUDENT" and not assignment.is_published:
        raise HTTPException(status_code=404, detail="Assignment not found")

    if not model_manager.is_ready():
        model_manager.initialize_models()

    rubric_criteria = []
    for c in assignment.rubric_criteria:
        kw_list = []
        if c.keywords:
            try:
                kw_list = json.loads(c.keywords)
            except Exception:
                kw_list = [k.strip() for k in c.keywords.split(",") if k.strip()]
        rubric_criteria.append({
            "id": c.id,
            "description": c.description,
            "max_marks": c.max_marks,
            "keywords": kw_list,
            "question_id": getattr(c, "question_id", None),
        })

    if not rubric_criteria:
        return {"readiness_percentage": 100.0, "concepts": [], "summary": "No rubric criteria configured."}

    questions = (
        db.query(AssessmentQuestion)
        .filter(AssessmentQuestion.assignment_id == assignment.id)
        .all()
    )
    q_types = {q.id: getattr(q, "question_type", "DESCRIPTIVE") for q in questions}
    is_math = any(qt == "MATHEMATICAL" for qt in q_types.values())

    if is_math:
        from app.services.mathematical_evaluator import MathematicalEvaluator
        ev = MathematicalEvaluator()
        res = ev.evaluate(
            student_text=payload.content,
            rubric_criteria=rubric_criteria,
            reference_answer=assignment.reference_answer or "",
            question_text=assignment.question,
            reference_approved=True,
            ocr_confidence=None,
        )
    else:
        from app.services.evaluation_engine import EvaluationEngine
        engine = EvaluationEngine()
        res = engine.evaluate_submission(
            student_text=payload.content,
            rubric_criteria=rubric_criteria,
        )

    concepts = []
    covered_count = 0
    for idx, crit_res in enumerate(res.get("criteria", []), start=1):
        max_m = float(crit_res.get("max_marks") or 1.0)
        awarded = float(crit_res.get("awarded_marks") or 0.0)
        ratio = awarded / max_m if max_m > 0 else 0.0
        contra = float(crit_res.get("contradiction_probability") or 0.0)

        if contra >= 0.6:
            readiness = "CONTRADICTION_RISK"
            hint = "Your statement appears to contradict a core concept. Double-check your reasoning."
        elif ratio >= 0.75:
            readiness = "COVERED"
            covered_count += 1
            hint = "Concept well addressed."
        elif ratio >= 0.35:
            readiness = "PARTIAL"
            hint = "Partially covered—consider adding clearer explanation or supporting details."
        else:
            readiness = "MISSING"
            hint = "This rubric concept is not clearly addressed yet."

        concepts.append({
            "criterion_id": crit_res.get("criterion_id"),
            "concept": f"Key Concept #{idx}",
            "readiness": readiness,
            "confidence": round(ratio * 100, 1),
            "hint": hint,
        })

    readiness_pct = round((covered_count / len(concepts)) * 100, 1) if concepts else 0.0
    return {
        "assignment_id": assignment.id,
        "readiness_percentage": readiness_pct,
        "covered_count": covered_count,
        "total_concepts": len(concepts),
        "concepts": concepts,
        "summary": f"{covered_count} of {len(concepts)} rubric concepts clearly covered before submission.",
    }


@router.get("/misconception-heatmap/{assignment_id}")
def get_misconception_heatmap(
    assignment_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("STAFF", "INSTRUCTOR", "ORG_ADMIN", "PLATFORM_ADMIN")),
):
    """Cross-student concept mastery heatmap & top 3 misconception clusters for an assignment."""
    assignment = db.query(Assignment).filter(Assignment.id == assignment_id).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found")

    submissions = db.query(Submission).filter(Submission.assignment_id == assignment_id).all()
    if not submissions:
        return {"assignment_id": assignment_id, "total_students_evaluated": 0, "heatmap": [], "misconception_clusters": []}

    sub_map = {s.id: s for s in submissions}
    evals = (
        db.query(Evaluation)
        .filter(Evaluation.submission_id.in_(list(sub_map.keys())))
        .order_by(Evaluation.created_at.desc())
        .all()
    )

    latest_eval_by_student: Dict[str, Evaluation] = {}
    for ev in evals:
        sub = sub_map.get(ev.submission_id)
        if not sub:
            continue
        sid = sub.student_id or sub.id
        if sid not in latest_eval_by_student:
            latest_eval_by_student[sid] = ev

    latest_evals = list(latest_eval_by_student.values())
    if not latest_evals:
        return {"assignment_id": assignment_id, "total_students_evaluated": 0, "heatmap": [], "misconception_clusters": []}

    crit_stats: Dict[str, Dict[str, Any]] = {}
    for c in assignment.rubric_criteria:
        crit_stats[c.id] = {
            "criterion_id": c.id,
            "concept": c.description,
            "max_marks": c.max_marks,
            "evaluated_count": 0,
            "covered": 0,
            "partial": 0,
            "missing": 0,
            "contradiction": 0,
            "total_awarded": 0.0,
        }

    wrong_samples: List[Dict[str, Any]] = []
    for ev in latest_evals:
        sub = sub_map.get(ev.submission_id)
        for ce in ev.criterion_evaluations:
            st = crit_stats.get(ce.criterion_id)
            if not st:
                continue
            st["evaluated_count"] += 1
            st["total_awarded"] += float(ce.awarded_marks or 0.0)
            ratio = (ce.awarded_marks / st["max_marks"]) if st["max_marks"] > 0 else 0.0
            if (ce.contradiction_probability or 0.0) >= 0.6 or "CONTRADICT" in (ce.status or ""):
                st["contradiction"] += 1
                is_weak = True
            elif ratio >= 0.75:
                st["covered"] += 1
                is_weak = False
            elif ratio >= 0.35:
                st["partial"] += 1
                is_weak = True
            else:
                st["missing"] += 1
                is_weak = True

            if is_weak and sub and sub.content:
                snippet = (ce.evidence_text or sub.content).strip()[:220]
                wrong_samples.append({
                    "criterion_id": ce.criterion_id,
                    "concept": st["concept"],
                    "snippet": snippet,
                    "is_contradiction": (ce.contradiction_probability or 0.0) >= 0.6,
                })

    heatmap = []
    for st in crit_stats.values():
        n = st["evaluated_count"]
        avg_pct = round((st["total_awarded"] / (n * st["max_marks"])) * 100, 1) if n > 0 and st["max_marks"] > 0 else 0.0
        heatmap.append({
            "criterion_id": st["criterion_id"],
            "concept": st["concept"],
            "evaluated_count": n,
            "covered": st["covered"],
            "partial": st["partial"],
            "missing": st["missing"],
            "contradiction": st["contradiction"],
            "mastery_percentage": avg_pct,
        })

    # Cluster weak/wrong answers by criterion + semantic/token grouping (Top 3)
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for ws in wrong_samples:
        key = f"{ws['criterion_id']}::{'contradiction' if ws['is_contradiction'] else 'gap'}"
        grouped.setdefault(key, []).append(ws)

    total_students = len(latest_evals)
    clusters = []
    for key, items in sorted(grouped.items(), key=lambda kv: len(kv[1]), reverse=True)[:3]:
        sample = items[0]
        count = len(items)
        pct = round((count / total_students) * 100, 1) if total_students > 0 else 0.0
        issue_type = "Contradiction / Misconception" if sample["is_contradiction"] else "Missing or Incomplete Concept"
        remedial = (
            f"Review '{sample['concept']}': {pct}% of students showed a {issue_type.lower()}. "
            f"Clarify the core definition and provide a counter-example in class."
        )
        clusters.append({
            "concept": sample["concept"],
            "issue_type": issue_type,
            "affected_students": count,
            "affected_percentage": pct,
            "sample_response": sample["snippet"],
            "remedial_feedback": remedial,
        })

    return {
        "assignment_id": assignment_id,
        "total_students_evaluated": total_students,
        "heatmap": heatmap,
        "misconception_clusters": clusters,
    }


@router.get("/leaderboard")
def get_leaderboard(
    assignment_id: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Rank students based on their latest evaluated assignment marks."""
    sub_query = db.query(Submission)
    if assignment_id:
        sub_query = sub_query.filter(Submission.assignment_id == assignment_id)
    submissions = sub_query.all()
    if current_user.role != "PLATFORM_ADMIN":
        from app.api.auth_routes import get_org_user_ids
        org_uids = get_org_user_ids(db, current_user)
        submissions = [s for s in submissions if s.student_id in org_uids]
    if not submissions:
        return []

    sub_map = {s.id: s for s in submissions}
    sub_ids = list(sub_map.keys())
    evals = (
        db.query(Evaluation)
        .filter(Evaluation.submission_id.in_(sub_ids))
        .order_by(Evaluation.created_at.desc())
        .all()
    )

    # Keep latest evaluation per (student_id, assignment_id)
    latest_by_student_asm: Dict[tuple, Evaluation] = {}
    for ev in evals:
        sub = sub_map.get(ev.submission_id)
        if not sub or not sub.student_id:
            continue
        key = (sub.student_id, sub.assignment_id)
        if key not in latest_by_student_asm:
            latest_by_student_asm[key] = ev

    if not latest_by_student_asm:
        return []

    student_ids = list({k[0] for k in latest_by_student_asm.keys()})
    from sqlalchemy import or_
    users = db.query(User).filter(or_(User.id.in_(student_ids), User.email.in_(student_ids))).all()
    user_map = {}
    for u in users:
        user_map[u.id] = u
        user_map[u.email] = u

    # Aggregate marks per student
    agg: Dict[str, Dict[str, Any]] = {}
    for (student_id, _asm_id), ev in latest_by_student_asm.items():
        u = user_map.get(student_id)
        if not u:
            continue
        if student_id not in agg:
            agg[student_id] = {
                "student_id": student_id,
                "student_name": u.name,
                "student_email": u.email,
                "department": getattr(u, "department", None) or "General",
                "batch": getattr(u, "batch", None),
                "organization_code": getattr(u, "organization_code", None),
                "assignments_completed": 0,
                "total_awarded": 0.0,
                "total_max": 0.0,
            }
        agg[student_id]["assignments_completed"] += 1
        agg[student_id]["total_awarded"] += float(ev.total_score or 0.0)
        agg[student_id]["total_max"] += float(ev.max_score or 0.0)

    board = []
    for item in agg.values():
        tmax = item["total_max"]
        pct = round((item["total_awarded"] / tmax) * 100, 1) if tmax > 0 else 0.0
        item["total_awarded"] = round(item["total_awarded"], 2)
        item["total_max"] = round(tmax, 2)
        item["average_percentage"] = pct
        board.append(item)

    board.sort(key=lambda x: (x["average_percentage"], x["total_awarded"], x["assignments_completed"]), reverse=True)
    for idx, row in enumerate(board, start=1):
        row["rank"] = idx
    return board


@router.get("/{evaluation_id}", response_model=EvaluationResponse)
def get_evaluation(
    evaluation_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    db_eval = db.query(Evaluation).filter(Evaluation.id == evaluation_id).first()
    if not db_eval:
        raise HTTPException(status_code=404, detail="Evaluation not found")

    submission = db_eval.submission
    assignment = submission.assignment

    if current_user.role == "STUDENT" and submission.student_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to view this evaluation.")
    if current_user.role in ("STAFF", "INSTRUCTOR") and assignment.created_by != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to view this evaluation.")

    sentences = TextProcessor.segment_sentences(submission.content)

    criteria_responses = []
    ai_total_score = 0.0
    final_total_score = 0.0

    for c_eval in db_eval.criterion_evaluations:
        rubric_crit = c_eval.rubric_criterion
        try:
            all_kws = json.loads(rubric_crit.keywords) if rubric_crit.keywords else []
            if not isinstance(all_kws, list):
                all_kws = [str(all_kws)] if all_kws is not None else []
        except Exception:
            all_kws = [k.strip() for k in str(rubric_crit.keywords).split(",") if k.strip()]

        # Check for teacher overrides
        overrides = db.query(TeacherOverride).filter(
            TeacherOverride.criterion_evaluation_id == c_eval.id
        ).order_by(TeacherOverride.created_at.desc()).all()

        latest_override = overrides[0] if overrides else None
        override_val = latest_override.new_score if latest_override else None
        override_reason = latest_override.reason if latest_override else None

        fin_score = override_val if override_val is not None else c_eval.awarded_marks

        ai_total_score += c_eval.awarded_marks
        final_total_score += fin_score

        # Evidence obj
        if c_eval.evidence_sentence_id is not None:
            ev_dict = {
                "sentence_id": c_eval.evidence_sentence_id,
                "text": c_eval.evidence_text or "",
                "similarity": c_eval.semantic_score,
                "entailment": c_eval.entailment_score,
                "contradiction": c_eval.contradiction_probability,
                "status": c_eval.status.lower()
            }
        else:
            ev_dict = None

        fb_data = FeedbackEngine.generate_criterion_feedback_data(
            status=c_eval.status,
            criterion_desc=rubric_crit.description,
            missing_keywords=all_kws if c_eval.status != "ENTAILED" else [],
            keyword_stuffing=c_eval.keyword_stuffing_detected,
            evidence_text=c_eval.evidence_text or "",
            contradiction_prob=c_eval.contradiction_probability,
            awarded_marks=c_eval.awarded_marks,
            max_marks=rubric_crit.max_marks
        )

        ev_str = round(0.5 * c_eval.semantic_score + 0.5 * c_eval.entailment_score, 4)
        sc_reason = (
            f"Contradiction guardrail triggered. 0/{rubric_crit.max_marks} marks awarded." if c_eval.status == "CONTRADICTED"
            else f"Awarded {c_eval.awarded_marks}/{rubric_crit.max_marks} marks based on hybrid score."
        )

        criteria_responses.append(CriterionEvaluationResponse(
            id=c_eval.id,
            criterion_id=rubric_crit.id,
            description=rubric_crit.description,
            criterion_name=rubric_crit.description,
            max_marks=rubric_crit.max_marks,
            awarded_marks=c_eval.awarded_marks,
            semantic_score=c_eval.semantic_score,
            entailment_score=c_eval.entailment_score,
            contradiction_probability=c_eval.contradiction_probability,
            lexical_score=c_eval.lexical_score,
            evidence_strength=ev_str,
            status=c_eval.status,
            evidence=ev_dict,
            supporting_evidence=c_eval.evidence_text if c_eval.evidence_text else None,
            missing_concepts=all_kws if c_eval.status != "ENTAILED" else [],
            contradiction_detail=fb_data.get("contradiction"),
            improvement_suggestion=fb_data.get("improvement_suggestion"),
            scoring_reason=sc_reason,
            keyword_stuffing_detected=c_eval.keyword_stuffing_detected,
            feedback=c_eval.feedback or fb_data["feedback"],
            override_score=override_val,
            override_reason=override_reason,
            evaluator_type=getattr(c_eval, "evaluator_type", None),
        ))

    pct = round((final_total_score / db_eval.max_score * 100.0), 2) if db_eval.max_score > 0 else 0.0

    try:
        rel_issues_list = json.loads(db_eval.reliability_issues) if db_eval.reliability_issues else []
    except Exception:
        rel_issues_list = []

    rel_schema = ReliabilitySchema(
        score=db_eval.reliability_score if db_eval.reliability_score is not None else 1.0,
        status=db_eval.reliability_status or "RELIABLE",
        issues=rel_issues_list
    )

    dup_schema = DuplicateSchema(
        duplicate_flag=db_eval.duplicate_flag or False,
        duplicate_type=db_eval.duplicate_type or "ORIGINAL",
        duplicate_score=db_eval.duplicate_score or 0.0,
        matched_submission_id=db_eval.matched_submission_id
    )

    try:
        conf_reasons_list = json.loads(db_eval.confidence_reasons) if db_eval.confidence_reasons else []
    except Exception:
        conf_reasons_list = []

    conf_schema = ConfidenceSchema(
        confidence_score=db_eval.confidence_score if db_eval.confidence_score is not None else 1.0,
        confidence_level=db_eval.confidence_level or "HIGH",
        review_required=db_eval.review_required if db_eval.review_required is not None else False,
        reasons=conf_reasons_list
    )

    eval_data_for_internal = {
        "total_score": round(final_total_score, 2),
        "max_score": db_eval.max_score,
        "reliability": rel_schema.model_dump(),
        "confidence": conf_schema.model_dump(),
        "criteria": [c.model_dump() for c in criteria_responses]
    }
    internal_res = build_internal_evaluation_result(eval_data_for_internal, dup_schema.model_dump())

    source_provenance = []
    verified_questions = (db.query(AssessmentQuestion)
                          .filter(AssessmentQuestion.assignment_id == assignment.id)
                          .order_by(AssessmentQuestion.created_at, AssessmentQuestion.id).all())
    if current_user.role != "STUDENT":
        q_by_id = {q.id: q for q in verified_questions}
        for criterion in assignment.rubric_criteria:
            # Prefer question_id link; fall back to order-based index for legacy criteria
            q_id = getattr(criterion, "question_id", None)
            if q_id and q_id in q_by_id:
                question = q_by_id[q_id]
            elif criterion.order is not None and 0 <= criterion.order < len(verified_questions):
                question = verified_questions[criterion.order]
            else:
                question = None
            if question is None:
                continue
            report = json.loads(question.latest_verification_json) if question.latest_verification_json else {}
            citations = report.get("source_citations", [])
            source_provenance.append(SourceProvenance(
                criterion_id=criterion.id,
                verification_status=question.verification_status,
                source_documents=sorted({c["document_name"] for c in citations if c.get("document_name")}),
                cited_pages=sorted({f"{c['document_name']} p. {c['page_number']}" for c in citations if c.get("document_name") and c.get("page_number")}),
            ))

    return EvaluationResponse(
        evaluation_id=db_eval.id,
        submission_id=submission.id,
        assignment_id=assignment.id,
        assignment_title=assignment.title,
        question=assignment.question,
        student_id=submission.student_id or "STUDENT_001",
        student_answer=submission.content,
        total_score=round(ai_total_score, 2),
        final_score=round(final_total_score, 2),
        max_score=db_eval.max_score,
        percentage=pct,
        processing_time=db_eval.processing_time,
        sentences=sentences,
        criteria=criteria_responses,
        source_provenance=source_provenance,
        diagnostic_summary=db_eval.diagnostic_summary or "",
        reliability=rel_schema,
        duplicate=dup_schema,
        confidence=conf_schema,
        internal_result=internal_res,
        created_at=db_eval.created_at
    )

@router.post("/{evaluation_id}/override", response_model=EvaluationResponse)
def override_criterion_score(
    evaluation_id: str,
    criterion_evaluation_id: str,
    payload: OverrideCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("PLATFORM_ADMIN", "ORG_ADMIN", "STAFF", "INSTRUCTOR")),
):
    c_eval = db.query(CriterionEvaluation).filter(
        CriterionEvaluation.id == criterion_evaluation_id,
        CriterionEvaluation.evaluation_id == evaluation_id
    ).first()

    if not c_eval:
        raise HTTPException(status_code=404, detail="Criterion evaluation record not found")

    owner = c_eval.evaluation.submission.assignment.created_by
    if current_user.role in ("STAFF", "INSTRUCTOR") and owner != current_user.id:
        raise HTTPException(403, "Only the assigned instructor may change this score")
    if not 0 <= payload.new_score <= c_eval.rubric_criterion.max_marks:
        raise HTTPException(422, "Score outside criterion range")

    override = TeacherOverride(
        criterion_evaluation_id=c_eval.id,
        original_score=c_eval.awarded_marks,
        new_score=payload.new_score,
        reason=payload.reason,
        teacher_id=current_user.id
    )
    db.add(override)
    db.commit()

    return get_evaluation(evaluation_id, db, current_user)

@router.get("/{evaluation_id}/report")
def get_pdf_report(
    evaluation_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    eval_resp = get_evaluation(evaluation_id, db, current_user)
    eval_dict = eval_resp.model_dump()

    pdf_bytes = ReportService.generate_evaluation_pdf(eval_dict)

    filename = f"evalui_report_{evaluation_id[:8]}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

@router.get("", response_model=List[EvaluationResponse])
def list_evaluations(
    student_id: Optional[str] = None,
    assignment_id: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    sub_query = db.query(Submission)
    if current_user.role == "STUDENT":
        sub_query = sub_query.filter(Submission.student_id == current_user.id)
    elif current_user.role in ("STAFF", "INSTRUCTOR"):
        from sqlalchemy import or_
        owned_asm_ids = [
            a.id for a in db.query(Assignment).filter(
                or_(
                    Assignment.created_by == current_user.id,
                    Assignment.created_by == current_user.email,
                    Assignment.created_by.is_(None),
                )
            ).all()
        ]
        if not owned_asm_ids:
            return []
        sub_query = sub_query.filter(Submission.assignment_id.in_(owned_asm_ids))
    elif current_user.role == "ORG_ADMIN":
        from app.api.auth_routes import get_org_user_ids
        org_uids = get_org_user_ids(db, current_user)
        org_asm_ids = [
            a.id for a in db.query(Assignment).all() if a.created_by in org_uids
        ]
        if not org_asm_ids:
            return []
        sub_query = sub_query.filter(Submission.assignment_id.in_(org_asm_ids))

    if student_id and current_user.role != "STUDENT":
        sub_query = sub_query.filter(Submission.student_id == student_id)
    if assignment_id:
        sub_query = sub_query.filter(Submission.assignment_id == assignment_id)

    matching_sub_ids = [s.id for s in sub_query.all()]
    if not matching_sub_ids:
        return []
    evals = (
        db.query(Evaluation)
        .filter(Evaluation.submission_id.in_(matching_sub_ids))
        .order_by(Evaluation.created_at.desc())
        .all()
    )
    results = []
    for e in evals:
        try:
            results.append(get_evaluation(e.id, db, current_user))
        except Exception:
            pass
    return results
