import re
import secrets
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    COOKIE_NAME,
    COOKIE_SECURE,
    CSRF_COOKIE_NAME,
    create_access_token,
    create_activation_token,
    get_current_user,
    hash_password,
    mark_activation_token_used,
    require_roles,
    verify_activation_token,
    verify_password,
)
from app.database.database import get_db
from app.models.db_models import User

router = APIRouter(prefix="/auth", tags=["Auth"])


class LoginRequest(BaseModel):
    email: str = Field(..., description="Institutional Email Address")
    password: str = Field(..., min_length=1, description="Account Password")


class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=1, description="Full Name")
    email: str = Field(..., description="Institutional Email Address")
    password: str = Field(..., min_length=6, description="Account Password (min 6 chars)")
    department: Optional[str] = "CSBS"
    batch: Optional[str] = None
    organization_name: Optional[str] = None


class IssueActivationRequest(BaseModel):
    email: str = Field(..., description="Existing Account Email")


class SetupPasswordRequest(BaseModel):
    email: str = Field(..., description="Existing Account Email")
    activation_token: str = Field(..., min_length=1, description="Admin-issued activation token")
    password: str = Field(..., min_length=6, description="New Password (min 6 chars)")


class AdminCreateUserRequest(BaseModel):
    name: str = Field(..., min_length=1)
    email: str = Field(...)
    password: str = Field(..., min_length=6)
    role: str = Field("STAFF", description="STAFF | INSTRUCTOR | STUDENT | ORG_ADMIN")


class UserAuthResponse(BaseModel):
    id: str
    name: str
    email: str
    role: str
    organization_id: str
    organization_name: str
    organization_code: str
    department: Optional[str] = None
    batch: Optional[str] = None


def _build_org_metadata(email: str, role: str) -> dict:
    clean = email.strip().lower()
    domain = clean.split("@")[1] if "@" in clean else "sece.ac.in"
    org_code = domain.split(".")[0].upper()
    org_name = "Sri Eshwar College of Engineering" if org_code == "SECE" else f"{org_code} Institution"
    local = clean.split("@")[0] if "@" in clean else clean
    dept = None if role in ("ORG_ADMIN", "PLATFORM_ADMIN") else "General"
    batch = None
    if role == "STUDENT":
        m = re.search(r"\.s(\d{4})([a-z]+)", local)
        if m:
            batch = m.group(1)
            dept = m.group(2).upper()
        else:
            batch = "2024"
    return {
        "organization_id": f"org_{org_code.lower()}",
        "organization_name": org_name,
        "organization_code": org_code,
        "department": dept,
        "batch": batch,
    }


def _to_auth_response(user: User) -> UserAuthResponse:
    meta = _build_org_metadata(user.email, user.role)
    return UserAuthResponse(
        id=user.id,
        name=user.name,
        email=user.email,
        role=user.role,
        organization_id=meta["organization_id"],
        organization_name=meta["organization_name"],
        organization_code=meta["organization_code"],
        department=meta["department"],
        batch=meta["batch"],
    )


def _set_auth_cookies(response: Response, token: str) -> None:
    max_age = ACCESS_TOKEN_EXPIRE_MINUTES * 60
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=COOKIE_SECURE,
        max_age=max_age,
    )
    csrf_token = secrets.token_urlsafe(32)
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        samesite="lax",
        secure=COOKIE_SECURE,
        max_age=max_age,
    )


@router.post("/login", response_model=UserAuthResponse)
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)):
    clean_email = payload.email.strip().lower()
    if not clean_email or "@" not in clean_email:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Please enter a valid email address.")

    user = db.query(User).filter(User.email == clean_email).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    if not user.hashed_password:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account activation required. Please contact an administrator for an activation token.",
        )

    if not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    token = create_access_token(user_id=user.id, email=user.email, role=user.role)
    _set_auth_cookies(response, token)
    return _to_auth_response(user)


@router.post("/admin/issue-activation")
def issue_activation_token(
    payload: IssueActivationRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("PLATFORM_ADMIN", "ORG_ADMIN")),
):
    clean_email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == clean_email).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found.")
    if user.hashed_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Account already has a password configured.",
        )
    activation_token = create_activation_token(user_id=user.id, email=user.email)
    return {"email": user.email, "activation_token": activation_token}


@router.post("/setup-password", response_model=UserAuthResponse)
def setup_password(payload: SetupPasswordRequest, response: Response, db: Session = Depends(get_db)):
    clean_email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == clean_email).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found.")
    if user.hashed_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password is already set for this account.",
        )

    jti = verify_activation_token(payload.activation_token, expected_user_id=user.id)
    user.hashed_password = hash_password(payload.password)
    db.commit()
    db.refresh(user)
    mark_activation_token_used(jti)

    token = create_access_token(user_id=user.id, email=user.email, role=user.role)
    _set_auth_cookies(response, token)
    return _to_auth_response(user)


@router.get("/bootstrap-status")
def bootstrap_status(db: Session = Depends(get_db)):
    existing_admin = (
        db.query(User)
        .filter(User.role.in_(["PLATFORM_ADMIN", "ORG_ADMIN"]))
        .first()
    )
    return {"admin_exists": existing_admin is not None}


@router.post("/bootstrap-admin", response_model=UserAuthResponse, status_code=status.HTTP_201_CREATED)
def bootstrap_admin_web(payload: RegisterRequest, response: Response, db: Session = Depends(get_db)):
    existing_admin = (
        db.query(User)
        .filter(User.role.in_(["PLATFORM_ADMIN", "ORG_ADMIN"]))
        .first()
    )
    if existing_admin is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="An administrator already exists. Please sign in or ask an admin to create your account.",
        )

    clean_email = payload.email.strip().lower()
    if not clean_email or "@" not in clean_email:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Please enter a valid email address.")
    if db.query(User).filter(User.email == clean_email).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")

    admin = User(
        name=payload.name.strip(),
        email=clean_email,
        role="PLATFORM_ADMIN",
        hashed_password=hash_password(payload.password),
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)

    token = create_access_token(user_id=admin.id, email=admin.email, role=admin.role)
    _set_auth_cookies(response, token)
    return _to_auth_response(admin)


@router.post("/register", response_model=UserAuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, response: Response, db: Session = Depends(get_db)):
    clean_email = payload.email.strip().lower()
    if not clean_email or "@" not in clean_email:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Please enter a valid email address.")

    existing = db.query(User).filter(User.email == clean_email).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")

    enforce_student_capacity(db, clean_email)

    # Public registration only creates STUDENT accounts
    user = User(
        name=payload.name.strip(),
        email=clean_email,
        role="STUDENT",
        hashed_password=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user_id=user.id, email=user.email, role=user.role)
    _set_auth_cookies(response, token)
    return _to_auth_response(user)


@router.post("/admin/create-user", response_model=UserAuthResponse, status_code=status.HTTP_201_CREATED)
def admin_create_user(
    payload: AdminCreateUserRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PLATFORM_ADMIN", "ORG_ADMIN")),
):
    allowed_roles = {"STAFF", "INSTRUCTOR", "STUDENT", "ORG_ADMIN"} if current_user.role == "PLATFORM_ADMIN" else {"STAFF", "INSTRUCTOR", "STUDENT"}
    if payload.role not in allowed_roles:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid role specified.")

    clean_email = payload.email.strip().lower()
    if current_user.role == "ORG_ADMIN":
        my_org = _build_org_metadata(current_user.email, current_user.role)["organization_id"]
        target_org = _build_org_metadata(clean_email, payload.role)["organization_id"]
        if target_org != my_org:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Organization Admins can only create users within their own institution domain.",
            )
    if db.query(User).filter(User.email == clean_email).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")

    if payload.role == "STUDENT":
        enforce_student_capacity(db, clean_email)

    user = User(
        name=payload.name.strip(),
        email=clean_email,
        role=payload.role,
        hashed_password=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return _to_auth_response(user)


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(key=COOKIE_NAME)
    response.delete_cookie(key=CSRF_COOKIE_NAME)
    return {"status": "ok", "message": "Logged out successfully."}


@router.get("/me", response_model=UserAuthResponse)
def get_me(current_user: User = Depends(get_current_user)):
    return _to_auth_response(current_user)


@router.get("/users")
def list_users(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("PLATFORM_ADMIN", "ORG_ADMIN")),
):
    users = db.query(User).all()
    if current_user.role == "ORG_ADMIN":
        my_org = _build_org_metadata(current_user.email, current_user.role)["organization_id"]
        users = [
            u for u in users
            if _build_org_metadata(u.email, u.role)["organization_id"] == my_org
        ]
    return [
        {
            "id": u.id,
            "name": u.name,
            "email": u.email,
            "role": u.role,
            "created_at": u.created_at,
        }
        for u in users
    ]


@router.get("/org-settings")
def get_org_settings(
    current_user: User = Depends(require_roles("PLATFORM_ADMIN", "ORG_ADMIN", "STAFF", "INSTRUCTOR")),
):
    from app.core.config import settings as cfg
    org_id = _build_org_metadata(current_user.email, current_user.role)["organization_id"]
    domain = current_user.email.split("@")[1] if "@" in current_user.email else "sece.ac.in"
    defaults = {
        "org_domain": domain,
        "student_pattern": rf"^[a-z]+(\.s\d{{4}})?([a-z]+)@{domain.replace('.', r'\.')}$",
        "faculty_pattern": rf"^[a-z]+(\.[a-z]+)?@{domain.replace('.', r'\.')}$",
        "departments": [
            "Computer Science & Business Systems (CSBS)",
            "Artificial Intelligence & Data Science (AIDS)",
            "Computer Science & Engineering (CSE)",
            "Electronics & Communication Engineering (ECE)",
        ],
        "batches": ["2024", "2023", "2022", "2021"],
        "contradiction_zero_marks": True,
        "similarity_threshold": 0.45,
        "selected_nli_model": "nli-deberta-v3-small",
    }
    if cfg.DB_TYPE.lower() == "mongodb":
        from app.database.mongo_db import get_mongo_db
        doc = get_mongo_db()["org_settings"].find_one({"_id": org_id}) or get_mongo_db()["org_settings"].find_one({"_id": "default"})
        if doc:
            doc.pop("_id", None)
            defaults.update(doc)
    return defaults


@router.put("/org-settings")
def save_org_settings(
    payload: dict,
    current_user: User = Depends(require_roles("PLATFORM_ADMIN", "ORG_ADMIN")),
):
    from app.core.config import settings as cfg
    org_id = _build_org_metadata(current_user.email, current_user.role)["organization_id"]
    allowed_keys = {
        "org_domain",
        "student_pattern",
        "faculty_pattern",
        "departments",
        "batches",
        "contradiction_zero_marks",
        "similarity_threshold",
        "selected_nli_model",
    }
    clean_data = {k: v for k, v in payload.items() if k in allowed_keys}
    if cfg.DB_TYPE.lower() == "mongodb":
        from app.database.mongo_db import get_mongo_db
        get_mongo_db()["org_settings"].update_one(
            {"_id": org_id},
            {"$set": clean_data},
            upsert=True,
        )
    return {"status": "saved", "settings": clean_data}


EDUCATIONAL_PLANS = [
    {
        "id": "starter",
        "name": "Starter Plan",
        "max_students": 100,
        "badge": "Up to 100 Students",
        "features": ["descriptive_eval", "leaderboard", "basic_reports"],
        "feature_labels": ["Descriptive Evaluation", "Student Leaderboard", "Basic Reports"],
    },
    {
        "id": "growth",
        "name": "Growth Plan",
        "max_students": 500,
        "badge": "Up to 500 Students",
        "features": ["descriptive_eval", "leaderboard", "basic_reports", "math_eval", "ocr_pdf"],
        "feature_labels": ["Descriptive + Math Evaluator", "OCR & PDF Ingestion", "Leaderboard & Reports"],
    },
    {
        "id": "pro",
        "name": "Institution Pro",
        "max_students": 2000,
        "badge": "Up to 2,000 Students",
        "features": [
            "descriptive_eval", "leaderboard", "basic_reports",
            "math_eval", "ocr_pdf", "rag_ps2", "learning_gaps", "multimodal_av",
        ],
        "feature_labels": ["RAG Reference & PS2 Verification", "Learning Gap Analytics", "Audio & Video Grading"],
    },
    {
        "id": "enterprise",
        "name": "Enterprise",
        "max_students": None,
        "badge": "Unlimited Students",
        "features": [
            "descriptive_eval", "leaderboard", "basic_reports",
            "math_eval", "ocr_pdf", "rag_ps2", "learning_gaps", "multimodal_av",
            "custom_guardrails", "multi_college",
        ],
        "feature_labels": ["All AI & Multi-Modal Features", "Custom AI Guardrails", "Unlimited Students"],
    },
]
_IN_MEMORY_ORG_PLANS: dict[str, str] = {}


def _get_org_plan_map() -> dict[str, str]:
    from app.core.config import settings as cfg
    if cfg.DB_TYPE.lower() == "mongodb":
        from app.database.mongo_db import get_mongo_db
        docs = get_mongo_db()["org_plans"].find({})
        return {d["_id"]: d.get("plan_id", "starter") for d in docs}
    return dict(_IN_MEMORY_ORG_PLANS)


@router.get("/org-plans")
def get_org_plans(
    _: User = Depends(require_roles("PLATFORM_ADMIN")),
):
    return {
        "plans": EDUCATIONAL_PLANS,
        "assignments": _get_org_plan_map(),
    }


@router.put("/org-plans/{org_id}")
def set_org_plan(
    org_id: str,
    payload: dict,
    _: User = Depends(require_roles("PLATFORM_ADMIN")),
):
    plan_id = str(payload.get("plan_id", "")).strip().lower()
    valid_ids = {p["id"] for p in EDUCATIONAL_PLANS}
    if plan_id not in valid_ids:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid plan_id.")

    from app.core.config import settings as cfg
    if cfg.DB_TYPE.lower() == "mongodb":
        from app.database.mongo_db import get_mongo_db
        get_mongo_db()["org_plans"].update_one(
            {"_id": org_id},
            {"$set": {"plan_id": plan_id}},
            upsert=True,
        )
    else:
        _IN_MEMORY_ORG_PLANS[org_id] = plan_id

    return {"org_id": org_id, "plan_id": plan_id}


@router.get("/my-plan")
def get_my_plan(current_user: User = Depends(get_current_user)):
    meta = _build_org_metadata(current_user.email, current_user.role)
    org_id = meta["organization_id"]
    plan_id = _get_org_plan_map().get(org_id, "pro")
    plan = next((p for p in EDUCATIONAL_PLANS if p["id"] == plan_id), EDUCATIONAL_PLANS[2])
    return {"organization_id": org_id, "plan": plan}


def get_org_user_ids(db: Session, user: User) -> set[str]:
    my_org = _build_org_metadata(user.email, user.role)["organization_id"]
    return {
        u.id for u in db.query(User).all()
        if _build_org_metadata(u.email, u.role)["organization_id"] == my_org
    }


def get_plan_for_user(user: User) -> dict:
    meta = _build_org_metadata(user.email, user.role)
    org_id = meta["organization_id"]
    plan_id = _get_org_plan_map().get(org_id, "pro")
    return next((p for p in EDUCATIONAL_PLANS if p["id"] == plan_id), EDUCATIONAL_PLANS[2])


def require_plan_feature(user: User, feature_key: str) -> None:
    if user.role == "PLATFORM_ADMIN":
        return
    plan = get_plan_for_user(user)
    if feature_key not in plan.get("features", []):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"This feature is not included in your organization's {plan['name']}. Please upgrade your Educational Plan.",
        )


def enforce_student_capacity(db: Session, email: str) -> None:
    meta = _build_org_metadata(email, "STUDENT")
    org_id = meta["organization_id"]
    plan_id = _get_org_plan_map().get(org_id, "pro")
    plan = next((p for p in EDUCATIONAL_PLANS if p["id"] == plan_id), EDUCATIONAL_PLANS[2])
    limit = plan.get("max_students")
    if limit is None:
        return
    students = db.query(User).filter(User.role == "STUDENT").all()
    org_student_count = sum(
        1 for s in students if _build_org_metadata(s.email, "STUDENT")["organization_id"] == org_id
    )
    if org_student_count >= limit:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Student capacity limit ({limit}) reached for {plan['name']}. Please upgrade the organization plan.",
        )


@router.post("/org-onboard", status_code=status.HTTP_201_CREATED)
def onboard_organization(
    payload: dict,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("PLATFORM_ADMIN")),
):
    """Onboard a new college/organization with an Educational Plan and initial College Admin."""
    org_name = str(payload.get("organization_name", "")).strip()
    admin_name = str(payload.get("admin_name", "")).strip() or f"{org_name} Admin"
    admin_email = str(payload.get("admin_email", "")).strip().lower()
    password = str(payload.get("password", ""))
    plan_id = str(payload.get("plan_id", "starter")).strip().lower()

    if not admin_email or "@" not in admin_email:
        raise HTTPException(status_code=400, detail="Valid college admin email is required.")
    if len(password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters.")
    if plan_id not in {p["id"] for p in EDUCATIONAL_PLANS}:
        raise HTTPException(status_code=400, detail="Invalid plan_id.")
    if db.query(User).filter(User.email == admin_email).first():
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    meta = _build_org_metadata(admin_email, "ORG_ADMIN")
    org_id = meta["organization_id"]

    from app.core.config import settings as cfg
    if cfg.DB_TYPE.lower() == "mongodb":
        from app.database.mongo_db import get_mongo_db
        get_mongo_db()["org_plans"].update_one(
            {"_id": org_id},
            {"$set": {"plan_id": plan_id, "organization_name": org_name or meta["organization_name"]}},
            upsert=True,
        )
    else:
        _IN_MEMORY_ORG_PLANS[org_id] = plan_id

    admin_user = User(
        name=admin_name,
        email=admin_email,
        role="ORG_ADMIN",
        hashed_password=hash_password(password),
    )
    db.add(admin_user)
    db.commit()
    db.refresh(admin_user)

    return {
        "organization_id": org_id,
        "organization_name": org_name or meta["organization_name"],
        "plan_id": plan_id,
        "admin": _to_auth_response(admin_user),
    }
