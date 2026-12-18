from app.services.ps2_verification_service import PS2VerificationService


def test_ps2_fully_supported_response():
    svc = PS2VerificationService()
    source = "TCP is a connection-oriented protocol. The client sends a SYN packet to initiate a connection."
    resp = "TCP is a connection-oriented protocol. The client sends a SYN packet."
    res = svc.verify(resp, source_context=source)
    assert res["verdict"] == "trustworthy"
    assert res["factual_consistency"] == 100.0
    assert res["hallucination_probability"] == 0.0
    assert res["reliability_score"] == 100.0
    assert len(res["flagged_spans"]) == 0


def test_ps2_contradicted_claim():
    svc = PS2VerificationService()
    source = "TCP is a connection-oriented protocol."
    resp = "TCP is not a connection-oriented protocol."
    res = svc.verify(resp, source_context=source)
    assert res["verdict"] in ("fabricated", "misleading")
    assert res["hallucination_probability"] >= 50.0
    assert len(res["flagged_spans"]) >= 1
    assert res["claims"][0]["status"] == "contradicted"


def test_ps2_partially_supported_response():
    svc = PS2VerificationService()
    source = "TCP uses a three-way handshake with SYN, SYN-ACK, and ACK."
    resp = "TCP uses a three-way handshake. Quantum routers encrypt packets using entanglement."
    res = svc.verify(resp, source_context=source)
    assert res["verdict"] in ("partially_reliable", "misleading")
    assert 0.0 < res["reliability_score"] < 100.0


def test_ps2_unsupported_claim_not_labeled_fabricated():
    svc = PS2VerificationService()
    source = "Water boils at 100 degrees Celsius at sea level."
    resp = "Mount Everest is 8848 meters tall."
    res = svc.verify(resp, source_context=source)
    assert res["verdict"] != "fabricated"
    assert res["claims"][0]["status"] == "unsupported"


def test_ps2_no_source_context():
    svc = PS2VerificationService()
    resp = "Photosynthesis converts sunlight into chemical energy."
    res = svc.verify(resp, source_context=None)
    assert res["verdict"] == "unverifiable"
    assert res["factual_consistency"] is None
    assert any("not performed" in r.lower() for r in res["recommendations"])


def test_ps2_opinions_and_assumptions():
    svc = PS2VerificationService()
    source = "Python is an interpreted programming language."
    resp = "I think Python is arguably the best language for beginners."
    res = svc.verify(resp, source_context=source)
    assert res["claims"][0]["claim_type"] == "opinion_or_assumption"
    assert res["hallucination_probability"] == 0.0
    assert len(res["flagged_spans"]) == 0


def test_ps2_multiple_claims_mixed_verdicts():
    svc = PS2VerificationService()
    source = "HTTP runs over TCP. HTTPS encrypts traffic using TLS."
    resp = "HTTP runs over TCP. HTTPS never uses encryption. I believe TLS is easy to configure."
    res = svc.verify(resp, source_context=source)
    statuses = [c["status"] for c in res["claims"]]
    assert "supported" in statuses
    assert "contradicted" in statuses
    assert "unverifiable" in statuses


def test_ps2_empty_input():
    svc = PS2VerificationService()
    res = svc.verify("   ", source_context="Some source.")
    assert res["verdict"] == "unverifiable"
    assert res["claims"] == []
    assert res["reliability_score"] == 0.0
