import fitz
from fastapi.testclient import TestClient

from app.core.model_manager import model_manager
from app.database.database import init_db
from app.main import app
from tests.auth_test_helpers import get_auth_headers

init_db()
client = TestClient(app)


def _make_pdf_bytes(pages: list[str]) -> bytes:
    doc = fitz.open()
    for text in pages:
        page = doc.new_page()
        page.insert_text((72, 72), text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def test_scenario_1_2_3_4_5_end_to_end():
    if not model_manager.is_ready():
        model_manager.initialize_models()

    fac_a_h = get_auth_headers("STAFF", email="fac_a_p2@sece.ac.in")
    fac_b_h = get_auth_headers("STAFF", email="fac_b_p2@sece.ac.in")
    stu_h = get_auth_headers("STUDENT", email="stu_p2@sece.ac.in")

    # Scenario 1: Faculty A uploads DBMS textbook PDF
    pdf_bytes = _make_pdf_bytes([
        "Database Normalization: Third Normal Form (3NF) requires a relation to be in 2NF and have no transitive dependencies.",
        "In 3NF, every non-prime attribute must depend directly on the candidate key.",
    ])
    up_res = client.post(
        "/api/v1/references/upload",
        headers=fac_a_h,
        data={"subject": "DBMS"},
        files={"file": ("dbms_textbook.pdf", pdf_bytes, "application/pdf")},
    )
    assert up_res.status_code == 200
    doc_id = up_res.json()["id"]
    assert up_res.json()["page_count"] == 2

    # Scenario 4: Faculty B cannot see or delete Faculty A's reference PDF
    fac_b_docs = client.get("/api/v1/references", headers=fac_b_h).json()
    assert not any(d["id"] == doc_id for d in fac_b_docs)
    assert client.delete(f"/api/v1/references/{doc_id}", headers=fac_b_h).status_code == 403

    # Scenario 1 & 2: Faculty A creates draft assessment with 3NF question (initially incorrect answer)
    asm_res = client.post(
        "/api/v1/faculty/assessments",
        headers=fac_a_h,
        json={
            "title": "DBMS 3NF Assessment",
            "subject": "DBMS",
            "questions": [
                {
                    "question_text": "What is Third Normal Form (3NF)?",
                    "reference_answer": "Third Normal Form allows transitive dependencies between non-key attributes.",
                    "max_marks": 10,
                    "topic": "Normalization",
                }
            ],
        },
    )
    assert asm_res.status_code == 200
    asm_id = asm_res.json()["id"]
    q_id = asm_res.json()["questions"][0]["id"]
    assert asm_res.json()["is_published"] is False
    assert client.get(f"/api/v1/assignments/{asm_id}", headers=stu_h).status_code == 404
    assert client.post("/api/v1/submissions/text", headers=stu_h, json={"assignment_id": asm_id, "content": "draft"}).status_code == 404

    # Scenario 5: Student cannot see unpublished assessment or access faculty/reference APIs
    assert client.get("/api/v1/references", headers=stu_h).status_code == 403
    assert client.get("/api/v1/faculty/assessments", headers=stu_h).status_code == 403
    stu_asms = client.get("/api/v1/assignments", headers=stu_h).json()
    assert not any(a["id"] == asm_id for a in stu_asms)

    # Scenario 2: Verify incorrect answer -> Edit -> Verify Again -> Approve -> Publish
    v1 = client.post(f"/api/v1/faculty/questions/{q_id}/verify", headers=fac_a_h)
    assert v1.status_code == 200
    assert v1.json()["report"]["source_chunks_found"] >= 1
    assert any(c["document_name"] == "dbms_textbook.pdf" for c in v1.json()["report"]["source_citations"])

    edit_res = client.put(
        f"/api/v1/faculty/questions/{q_id}",
        headers=fac_a_h,
        json={"reference_answer": "Third Normal Form requires 2NF and eliminates transitive dependencies."},
    )
    assert edit_res.status_code == 200
    assert edit_res.json()["verification_status"] == "INVALIDATED"

    # Cannot approve invalidated question
    assert client.post(f"/api/v1/faculty/questions/{q_id}/review", headers=fac_a_h, json={"action": "APPROVE"}).status_code == 400

    v2 = client.post(f"/api/v1/faculty/questions/{q_id}/verify", headers=fac_a_h)
    assert v2.status_code == 200
    assert v2.json()["verification_status"] == "VERIFIED", v2.json()["report"]["verdict"]

    rev = client.post(f"/api/v1/faculty/questions/{q_id}/review", headers=fac_a_h, json={"action": "APPROVE"})
    assert rev.status_code == 200
    assert rev.json()["review_status"] == "APPROVED"

    pub = client.post(f"/api/v1/faculty/assessments/{asm_id}/publish", headers=fac_a_h)
    assert pub.status_code == 200
    assert pub.json()["is_published"] is True

    # Scenario 5: Student now sees published assessment and submits answer for PS6 evaluation
    stu_asms_after = client.get("/api/v1/assignments", headers=stu_h).json()
    assert any(a["id"] == asm_id for a in stu_asms_after)

    sub_res = client.post(
        "/api/v1/submissions/text",
        headers=stu_h,
        json={
            "assignment_id": asm_id,
            "content": "Third Normal Form requires 2NF and has no transitive dependencies.",
        },
    )
    assert sub_res.status_code == 200
    eval_res = client.post(
        "/api/v1/evaluations",
        headers=stu_h,
        json={"submission_id": sub_res.json()["id"]},
    )
    assert eval_res.status_code == 200
    assert eval_res.json()["total_score"] >= 0
    assert eval_res.json()["max_score"] > 0
    assert eval_res.json()["source_provenance"][0]["verification_status"] == "VERIFIED"
    assert "dbms_textbook.pdf" in eval_res.json()["source_provenance"][0]["source_documents"]


def test_scenario_3_no_relevant_source_inconclusive():
    fac_c_h = get_auth_headers("STAFF", email="fac_c_p2@sece.ac.in")
    asm_res = client.post(
        "/api/v1/faculty/assessments",
        headers=fac_c_h,
        json={
            "title": "No Source Assessment",
            "subject": "Physics",
            "questions": [
                {
                    "question_text": "What is quantum entanglement?",
                    "reference_answer": "Quantum entanglement links particles across space.",
                    "max_marks": 5,
                }
            ],
        },
    )
    q_id = asm_res.json()["questions"][0]["id"]
    v = client.post(f"/api/v1/faculty/questions/{q_id}/verify", headers=fac_c_h)
    assert v.status_code == 200
    assert v.json()["report"]["source_chunks_found"] == 0
    assert v.json()["report"]["verdict"] == "unverifiable"
    assert v.json()["verification_status"] == "INCONCLUSIVE"
    assert client.post(f"/api/v1/faculty/questions/{q_id}/review", headers=fac_c_h, json={"action": "APPROVE"}).status_code == 400
    assert v.json()["review_status"] == "PENDING"
