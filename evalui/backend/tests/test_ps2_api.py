from fastapi.testclient import TestClient
from app.main import app
from tests.auth_test_helpers import get_auth_headers

client = TestClient(app)


def test_ps2_reliability_health():
    res = client.get("/api/v1/reliability/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["service"] == "ps2_verification_service"
    assert data["available"] is True


def test_ps2_verify_unauthenticated_rejected():
    res = client.post("/api/v1/verify", json={"response_text": "Paris is the capital of France."})
    assert res.status_code == 401


def test_ps2_verify_valid_request():
    payload = {
        "response_text": "Paris is the capital of France.",
        "source_context": ["France's capital city is Paris."],
    }
    res = client.post("/api/v1/verify", headers=get_auth_headers("STUDENT"), json=payload)
    assert res.status_code == 200
    data = res.json()
    expected_keys = {
        "reliability_score",
        "hallucination_probability",
        "factual_consistency",
        "confidence_score",
        "verdict",
        "claims",
        "flagged_spans",
        "supporting_evidence",
        "recommendations",
    }
    assert expected_keys.issubset(data.keys())
    assert data["verdict"] == "trustworthy"
    assert data["reliability_score"] >= 80.0
    assert data["factual_consistency"] == 100.0


def test_ps2_verify_without_source_context():
    payload = {
        "response_text": "The Eiffel Tower is located in Paris.",
    }
    res = client.post("/api/v1/verify", headers=get_auth_headers("STUDENT"), json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["factual_consistency"] is None
    assert data["verdict"] == "unverifiable"
    assert any("source_context" in r for r in data["recommendations"])


def test_ps2_verify_empty_response_text():
    res = client.post("/api/v1/verify", headers=get_auth_headers("STUDENT"), json={"response_text": "   "})
    assert res.status_code == 400
    assert "empty" in res.json()["detail"].lower()


def test_ps2_verify_multiple_source_documents():
    payload = {
        "response_text": "Python was created by Guido van Rossum. FastAPI is a modern web framework for Python.",
        "source_context": [
            "Guido van Rossum created the Python programming language.",
            "FastAPI is a modern, fast web framework for building APIs with Python.",
        ],
    }
    res = client.post("/api/v1/verify", headers=get_auth_headers("STUDENT"), json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["verdict"] == "trustworthy"
    assert len(data["claims"]) == 2


def test_ps2_verify_invalid_request():
    res = client.post("/api/v1/verify", headers=get_auth_headers("STUDENT"), json={"source_context": ["Some text"]})
    assert res.status_code == 422


def test_existing_api_routes_still_work():
    root_res = client.get("/")
    assert root_res.status_code == 200
    assert "app" in root_res.json()

    health_res = client.get("/api/v1/health")
    assert health_res.status_code == 200
