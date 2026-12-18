from app.services.evaluation_engine import EvaluationEngine


def test_ps6_atomic_rubric_six_cases():
    engine = EvaluationEngine()
    criteria = [
        {
            "id": "c1",
            "description": "Definition and purpose of normalization",
            "max_marks": 2.0,
            "keywords": ["normalization", "redundancy", "integrity", "anomalies"],
        },
        {
            "id": "c2",
            "description": "Explanation of 1NF",
            "max_marks": 2.0,
            "keywords": ["1NF", "atomic", "unique"],
        },
        {
            "id": "c3",
            "description": "Explanation of 2NF",
            "max_marks": 3.0,
            "keywords": ["2NF", "1NF", "partial dependency", "candidate key"],
        },
        {
            "id": "c4",
            "description": "Explanation of 3NF",
            "max_marks": 3.0,
            "keywords": ["3NF", "2NF", "transitive dependency"],
        },
    ]
    ref = (
        "Database normalization is the process of organizing data in a relational database to reduce data redundancy and improve data integrity. "
        "1NF requires that each column contains atomic values and each record is unique. "
        "2NF requires that the table is in 1NF and every non-key attribute depends on the whole candidate key, eliminating partial dependency. "
        "3NF requires that the table is in 2NF and non-key attributes have no transitive dependencies on candidate keys."
    )

    # A. Complete answer
    ans_a = (
        "Database normalization organizes relational data to reduce redundancy. It also improves data integrity and prevents anomalies. "
        "First Normal Form (1NF) requires atomic values in each column. Every row must be unique with no repeating groups. "
        "Second Normal Form (2NF) requires the table to be in 1NF. Every non-key attribute must be fully functionally dependent on the whole candidate key, removing partial dependency. "
        "Third Normal Form (3NF) requires the table to be in 2NF. Non-key attributes must not have transitive dependencies on candidate keys."
    )
    res_a = engine.evaluate_submission(
        student_text=ans_a,
        rubric_criteria=criteria,
        question="Explain database normalization and describe the differences between 1NF, 2NF and 3NF.",
        reference_answer=ref,
        reference_approved=True,
    )
    assert res_a["total_score"] >= 8.0
    assert len(res_a["criteria"]) == 4

    # B. Definition and 1NF only
    ans_b = "Database normalization organizes data to reduce redundancy and improve integrity. 1NF requires atomic values in each column and unique records."
    res_b = engine.evaluate_submission(
        student_text=ans_b,
        rubric_criteria=criteria,
        question="Explain database normalization and describe the differences between 1NF, 2NF and 3NF.",
        reference_answer=ref,
        reference_approved=True,
    )
    assert res_b["criteria"][0]["awarded_marks"] > 0
    assert res_b["criteria"][1]["awarded_marks"] > 0
    assert res_b["total_score"] < res_a["total_score"]

    # C. Confused 2NF and 3NF
    ans_c = "Normalization reduces redundancy. 1NF has atomic values. 2NF removes transitive dependency. 3NF removes partial dependency."
    res_c = engine.evaluate_submission(
        student_text=ans_c,
        rubric_criteria=criteria,
        question="Explain database normalization and describe the differences between 1NF, 2NF and 3NF.",
        reference_answer=ref,
        reference_approved=True,
    )
    assert res_c["total_score"] < res_a["total_score"]

    # D. 1NF, 2NF, 3NF without advantages
    ans_d = "1NF means atomic values and unique rows. 2NF means in 1NF with no partial dependency on the candidate key. 3NF means in 2NF with no transitive dependency."
    res_d = engine.evaluate_submission(
        student_text=ans_d,
        rubric_criteria=criteria,
        question="Explain database normalization and describe the differences between 1NF, 2NF and 3NF.",
        reference_answer=ref,
        reference_approved=True,
    )
    assert res_d["criteria"][1]["awarded_marks"] > 0
    assert res_d["criteria"][2]["awarded_marks"] > 0
    assert res_d["criteria"][3]["awarded_marks"] > 0

    # E. Unrelated OS answer
    ans_e = "An operating system manages CPU scheduling, virtual memory paging, and process synchronization using semaphores."
    res_e = engine.evaluate_submission(
        student_text=ans_e,
        rubric_criteria=criteria,
        question="Explain database normalization and describe the differences between 1NF, 2NF and 3NF.",
        reference_answer=ref,
        reference_approved=True,
    )
    assert res_e["total_score"] <= 2.0

    # F. Paraphrased correct answer
    ans_f = (
        "Structuring relational tables minimizes duplicate information and keeps data consistent. "
        "In the first normal form, every cell holds a single indivisible value and rows are distinct. "
        "In the second normal form, tables satisfy 1NF and all non-key fields rely on the entire primary key rather than just part of it. "
        "In the third normal form, tables satisfy 2NF and non-key fields do not depend indirectly on the key through another non-key field."
    )
    res_f = engine.evaluate_submission(
        student_text=ans_f,
        rubric_criteria=criteria,
        question="Explain database normalization and describe the differences between 1NF, 2NF and 3NF.",
        reference_answer=ref,
        reference_approved=True,
    )
    assert res_f["total_score"] >= 6.0
