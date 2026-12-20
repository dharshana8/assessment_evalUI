import json
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.core.security import get_current_user, require_roles
from app.database.database import get_db
from app.models.db_models import Assignment, RubricCriterion, User
from app.schemas.assignment import AssignmentCreate, AssignmentResponse

router = APIRouter(prefix="/assignments", tags=["Assignments"])

@router.post("", response_model=AssignmentResponse)
def create_assignment(
    payload: AssignmentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PLATFORM_ADMIN", "ORG_ADMIN", "STAFF", "INSTRUCTOR")),
):
    assignment = Assignment(
        title=payload.title,
        subject=payload.subject,
        question=payload.question,
        reference_answer=payload.reference_answer,
        total_marks=payload.total_marks,
        created_by=current_user.id,
    )
    db.add(assignment)
    db.flush()

    for idx, crit in enumerate(payload.rubric_criteria):
        keywords_str = json.dumps(crit.keywords) if crit.keywords else "[]"
        db_crit = RubricCriterion(
            assignment_id=assignment.id,
            description=crit.description,
            max_marks=crit.max_marks,
            keywords=keywords_str,
            order=idx
        )
        db.add(db_crit)

    db.commit()
    db.refresh(assignment)
    
    # Format response keywords
    for c in assignment.rubric_criteria:
        try:
            c.keywords = json.loads(c.keywords) if c.keywords else []
        except Exception:
            c.keywords = [k.strip() for k in str(c.keywords).split(",") if k.strip()]

    return assignment

@router.get("", response_model=List[AssignmentResponse])
def list_assignments(
    role: str = "STUDENT",
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(Assignment)
    if current_user.role in ("STAFF", "INSTRUCTOR"):
        query = query.filter(Assignment.created_by == current_user.id)
    elif current_user.role == "STUDENT":
        query = query.filter(Assignment.is_published == True)
    assignments = query.all()
    if current_user.role in ("ORG_ADMIN", "STUDENT"):
        from app.api.auth_routes import get_org_user_ids
        org_uids = get_org_user_ids(db, current_user)
        assignments = [a for a in assignments if a.created_by in org_uids]
    for a in assignments:
        for c in a.rubric_criteria:
            try:
                c.keywords = json.loads(c.keywords) if c.keywords else []
            except Exception:
                c.keywords = [k.strip() for k in str(c.keywords).split(",") if k.strip()]
        if current_user.role == "STUDENT" or role.upper() == "STUDENT":
            a.reference_answer = None
    return assignments

@router.get("/{assignment_id}", response_model=AssignmentResponse)
def get_assignment(
    assignment_id: str,
    role: str = "STUDENT",
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    assignment = db.query(Assignment).filter(Assignment.id == assignment_id).first()
    if not assignment or (current_user.role == "STUDENT" and not assignment.is_published):
        raise HTTPException(status_code=404, detail="Assignment not found")

    if current_user.role in ("STAFF", "INSTRUCTOR") and assignment.created_by != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to access this assessment.")

    for c in assignment.rubric_criteria:
        try:
            c.keywords = json.loads(c.keywords) if c.keywords else []
        except Exception:
            c.keywords = [k.strip() for k in str(c.keywords).split(",") if k.strip()]

    if current_user.role == "STUDENT" or role.upper() == "STUDENT":
        assignment.reference_answer = None

    return assignment
