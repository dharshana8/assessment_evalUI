from datetime import timedelta
from fastapi.testclient import TestClient

from app.cli.bootstrap_admin import bootstrap_first_admin
from app.core.security import create_access_token, create_activation_token
from app.database.database import init_db
from app.main import app
from app.models.db_models import Assignment, Submission, User
from tests.auth_test_helpers import ensure_test_user as _ensure_user, get_test_db_session

init_db()
client = TestClient(app)


def test_register_student_and_duplicate_rejected():
    email = "student_reg_test@sece.ac.in"
    db = get_test_db_session()
    try:
        existing = db.query(User).filter(User.email == email).first()
        if existing:
            db.delete(existing)
            db.commit()
    finally:
        db.close()

    res = client.post(
        "/api/v1/auth/register",
        json={"name": "Test Student", "email": email, "password": "secret123"},
    )
    assert res.status_code == 201
    data = res.json()
    assert data["role"] == "STUDENT"
    assert "access_token" not in data
    assert "evalui_access_token" in res.cookies
    assert "evalui_csrf_token" in res.cookies

    dup = client.post(
        "/api/v1/auth/register",
        json={"name": "Test Student", "email": email, "password": "secret123"},
    )
    assert dup.status_code == 409


def test_login_session_restoration_csrf_and_logout():
    _ensure_user("login_ok@sece.ac.in", "Login User", "STUDENT", "pass1234")

    ok = client.post("/api/v1/auth/login", json={"email": "login_ok@sece.ac.in", "password": "pass1234"})
    assert ok.status_code == 200
    assert "access_token" not in ok.json()
    csrf_token = ok.cookies.get("evalui_csrf_token")
    assert csrf_token

    # Session restoration via HttpOnly cookie
    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == "login_ok@sece.ac.in"

    # CSRF rejection on cookie-authenticated POST without X-CSRF-Token
    csrf_fail = client.post("/api/v1/verify", json={"response_text": "Paris is in France."})
    assert csrf_fail.status_code == 403

    # CSRF acceptance with X-CSRF-Token
    csrf_ok = client.post(
        "/api/v1/verify",
        headers={"X-CSRF-Token": csrf_token},
        json={"response_text": "Paris is in France."},
    )
    assert csrf_ok.status_code == 200

    # Logout clears cookies
    logout_res = client.post("/api/v1/auth/logout")
    assert logout_res.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401

    # Invalid password & unregistered email
    assert client.post("/api/v1/auth/login", json={"email": "login_ok@sece.ac.in", "password": "wrong"}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": "nobody@sece.ac.in", "password": "pass1234"}).status_code == 401


def test_rbac_and_resource_ownership():
    student1 = _ensure_user("own_stu1@sece.ac.in", "Student 1", "STUDENT", "pass1234")
    student2 = _ensure_user("own_stu2@sece.ac.in", "Student 2", "STUDENT", "pass1234")
    faculty1 = _ensure_user("own_fac1@sece.ac.in", "Faculty 1", "STAFF", "pass1234")
    faculty2 = _ensure_user("own_fac2@sece.ac.in", "Faculty 2", "STAFF", "pass1234")
    admin = _ensure_user("own_admin@sece.ac.in", "Admin", "ORG_ADMIN", "pass1234")

    s1_h = {"Authorization": f"Bearer {create_access_token(student1.id, student1.email, student1.role)}"}
    s2_h = {"Authorization": f"Bearer {create_access_token(student2.id, student2.email, student2.role)}"}
    f1_h = {"Authorization": f"Bearer {create_access_token(faculty1.id, faculty1.email, faculty1.role)}"}
    f2_h = {"Authorization": f"Bearer {create_access_token(faculty2.id, faculty2.email, faculty2.role)}"}
    a_h = {"Authorization": f"Bearer {create_access_token(admin.id, admin.email, admin.role)}"}

    # Student cannot access admin or faculty endpoints
    assert client.get("/api/v1/auth/users", headers=s1_h).status_code == 403
    assert client.get("/api/v1/auth/users", headers=f1_h).status_code == 403
    assert client.get("/api/v1/auth/users", headers=a_h).status_code == 200

    # Faculty1 creates an assessment
    a_res = client.post(
        "/api/v1/assignments",
        headers=f1_h,
        json={
            "title": "Owned Assessment",
            "subject": "CS",
            "question": "Q?",
            "total_marks": 10,
            "rubric_criteria": [{"description": "Core concept", "max_marks": 10.0, "keywords": ["core"]}],
        },
    )
    assert a_res.status_code == 200
    assignment_id = a_res.json()["id"]

    # Faculty1 can access own assessment; Faculty2 cannot
    assert client.get(f"/api/v1/assignments/{assignment_id}", headers=f1_h).status_code == 200
    assert client.get(f"/api/v1/assignments/{assignment_id}", headers=f2_h).status_code == 403

    # Student1 submits; Student1 sees own submission, Student2 does not
    sub_res = client.post(
        "/api/v1/submissions/text",
        headers=s1_h,
        json={"assignment_id": assignment_id, "student_id": student1.id, "content": "My answer."},
    )
    assert sub_res.status_code == 200
    sub_id = sub_res.json()["id"]

    s1_subs = client.get("/api/v1/submissions", headers=s1_h).json()
    s2_subs = client.get("/api/v1/submissions", headers=s2_h).json()
    assert any(s["id"] == sub_id for s in s1_subs)
    assert not any(s["id"] == sub_id for s in s2_subs)


def test_expired_jwt_rejected():
    user = _ensure_user("exp_user@sece.ac.in", "Exp User", "STUDENT", "pass1234")
    expired = create_access_token(user.id, user.email, user.role, expires_delta=timedelta(seconds=-10))
    res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert res.status_code == 401


def test_activation_token_lifecycle():
    legacy = _ensure_user("legacy_act@sece.ac.in", "Legacy User", "STAFF", None)
    admin = _ensure_user("act_admin@sece.ac.in", "Admin", "ORG_ADMIN", "pass1234")
    a_h = {"Authorization": f"Bearer {create_access_token(admin.id, admin.email, admin.role)}"}

    # Login without password returns 403
    assert client.post("/api/v1/auth/login", json={"email": "legacy_act@sece.ac.in", "password": "any"}).status_code == 403

    # Invalid & expired activation tokens rejected
    assert client.post(
        "/api/v1/auth/setup-password",
        json={"email": "legacy_act@sece.ac.in", "activation_token": "bad.token", "password": "newpassword123"},
    ).status_code == 400

    expired_act = create_activation_token(legacy.id, legacy.email, expires_delta=timedelta(seconds=-10))
    assert client.post(
        "/api/v1/auth/setup-password",
        json={"email": "legacy_act@sece.ac.in", "activation_token": expired_act, "password": "newpassword123"},
    ).status_code == 400

    # Admin issues valid activation token
    issue_res = client.post(
        "/api/v1/auth/admin/issue-activation",
        headers=a_h,
        json={"email": "legacy_act@sece.ac.in"},
    )
    assert issue_res.status_code == 200
    act_token = issue_res.json()["activation_token"]

    # Valid activation succeeds
    setup_res = client.post(
        "/api/v1/auth/setup-password",
        json={"email": "legacy_act@sece.ac.in", "activation_token": act_token, "password": "newpassword123"},
    )
    assert setup_res.status_code == 200
    assert setup_res.json()["role"] == "STAFF"

    # Reused activation token rejected
    reuse_res = client.post(
        "/api/v1/auth/setup-password",
        json={"email": "legacy_act@sece.ac.in", "activation_token": act_token, "password": "otherpassword123"},
    )
    assert reuse_res.status_code == 400


def test_first_admin_bootstrap_does_not_overwrite():
    _ensure_user("existing_admin@sece.ac.in", "Existing Admin", "ORG_ADMIN", "pass1234")
    created = bootstrap_first_admin(email="new_admin@sece.ac.in", password="strongpassword123")
    assert created is False
