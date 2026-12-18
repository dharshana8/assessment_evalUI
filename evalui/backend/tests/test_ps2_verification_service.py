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


def test_ps2_one_way_paraphrase_supported():
    svc = PS2VerificationService()
    pdf = "Normalization reduces duplicate data and prevents insertion, update and deletion anomalies."
    ref = "Normalization minimizes data redundancy and avoids modification anomalies."
    res = svc.verify(ref, pdf)
    assert res["claims"][0]["status"] == "supported"
    assert res["verdict"] == "trustworthy"


def test_ps2_one_way_different_sentence_structure_supported():
    svc = PS2VerificationService()
    pdf = "To achieve 3NF, a relation must be in 2NF and contain no transitive dependencies."
    ref = "A table without transitive dependencies that is already in 2NF satisfies 3NF."
    res = svc.verify(ref, pdf)
    assert res["claims"][0]["status"] == "supported"


def test_ps2_one_way_factually_reversed_contradicted():
    svc = PS2VerificationService()
    pdf = "DBMS reduces data redundancy."
    ref = "DBMS increases data redundancy."
    res = svc.verify(ref, pdf)
    assert res["claims"][0]["status"] == "contradicted"


def test_ps2_one_way_not_discussed_unsupported():
    svc = PS2VerificationService()
    pdf = "DBMS supports data sharing among authorized users."
    ref = "Quantum computers use qubits for parallel computation."
    res = svc.verify(ref, pdf)
    assert res["claims"][0]["status"] == "unsupported"
    assert res["claims"][0]["status"] != "contradicted"


def test_ps2_one_way_mixed_claims_independent():
    svc = PS2VerificationService()
    pdf = "DBMS reduces data redundancy. DBMS provides security through access control."
    ref = "DBMS reduces data redundancy. DBMS has no security features."
    res = svc.verify(ref, pdf)
    statuses = [c["status"] for c in res["claims"]]
    assert statuses[0] == "supported"
    assert statuses[1] == "contradicted"


def test_ps2_one_way_long_pdf_extra_topics_not_penalized():
    svc = PS2VerificationService()
    pdf = (
        "1NF requires atomic values. 2NF eliminates partial dependency. "
        "3NF eliminates transitive dependency. BCNF is a stronger form of 3NF. "
        "4NF addresses multi-valued dependencies. 5NF addresses join dependencies."
    )
    ref = "2NF eliminates partial dependency."
    res = svc.verify(ref, pdf)
    assert res["claims"][0]["status"] == "supported"
    assert res["factual_consistency"] == 100.0
    assert res["verdict"] == "trustworthy"
