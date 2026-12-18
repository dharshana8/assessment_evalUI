from fastapi.testclient import TestClient
from app.main import app
from app.core.model_manager import model_manager
from app.services.scoring_engine import ScoringEngine
from tests.auth_test_helpers import get_auth_headers

client = TestClient(app, base_url="http://testserver/api/v1/")


def test_small_partial_mark():
    for maximum in (0.25, 0.5, 1):
        result = ScoringEngine.evaluate_criterion(0.42, 0.26, 0, 0.2, maximum)
        assert 0 < result["awarded_marks"] < maximum


def test_grading_permissions_dashboard_and_report():
    model_manager.initialize_models()
    staff = get_auth_headers("STAFF", "release@sece.ac.in")
    other = get_auth_headers("STAFF", "otherstaff@sece.ac.in")
    student = get_auth_headers("STUDENT")
    answer = "TCP uses a three-way handshake."
    assignment = client.post("assignments", headers=staff, json={
        "title": "Networking", "subject": "Networks", "question": "How does TCP connect?",
        "reference_answer": answer, "total_marks": 2,
        "rubric_criteria": [{"description": answer, "max_marks": 2, "keywords": ["TCP"]}]
    })
    assert assignment.status_code == 200, assignment.text
    submission = client.post("submissions/text", headers=student, json={
        "assignment_id": assignment.json()["id"], "content": answer, "student_id": "spoof"
    }).json()
    assert submission["student_id"] != "spoof"
    payload = {"submission_id": submission["id"]}
    assert client.post("evaluations", headers=other, json=payload).status_code == 403
    result = client.post("evaluations", headers=student, json=payload)
    assert result.status_code == 200, result.text
    data = result.json()
    url = "evaluations/" + data["evaluation_id"]
    override = url + "/override?criterion_evaluation_id=" + data["criteria"][0]["id"]
    change = {"new_score": 1, "reason": "Review of evidence"}
    assert client.post(override, headers=other, json=change).status_code == 403
    assert client.post(override, headers=staff, json=dict(change, new_score=3)).status_code == 422
    assert client.post(override, headers=staff, json=change).json()["final_score"] == 1
    assert client.post("evaluations", headers=student, json=payload).json()["final_score"] == 1
    assert client.get(url + "/report", headers=student).content.startswith(b"%PDF")
    summary = client.get("faculty/dashboard-summary", headers=staff).json()
    assert summary["completed_evaluations"] == summary["total_submissions"] == 1
    assert client.get("faculty/dashboard-summary", headers=other).json()["total_submissions"] == 0


def test_upload_size_limit_and_identity(monkeypatch):
    import fitz
    from app.core.config import settings
    staff = get_auth_headers("STAFF", "media@sece.ac.in")
    student = get_auth_headers("STUDENT", "reader@sece.ac.in")
    assignment = client.post("assignments", headers=staff, json={
        "title": "Oceans", "subject": "Geography", "question": "Which ocean is largest?",
        "total_marks": 1, "rubric_criteria": [{"description": "Pacific Ocean", "max_marks": 1}]
    }).json()
    with fitz.open() as doc:
        doc.new_page().insert_text((72, 72), "The Pacific Ocean is the largest ocean.")
        pdf = doc.tobytes()
    def upload():
        return client.post("submissions/pdf", headers=student,
                           data={"assignment_id": assignment["id"], "student_id": "spoof"},
                           files={"file": ("response.pdf", pdf, "application/pdf")})
    result = upload()
    assert result.status_code == 200
    assert result.json()["student_id"] == client.get("auth/me", headers=student).json()["id"]
    monkeypatch.setattr(settings, "MAX_UPLOAD_SIZE_MB", 0)
    assert upload().status_code == 413
