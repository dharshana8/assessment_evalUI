import sys
sys.path.insert(0, '.')
from app.services.mathematical_evaluator import MathematicalEvaluator

ev = MathematicalEvaluator()

print("=== Official test 5: TestCorrectFinalAnswerMissingWorking ===")
rubric = [
    {"id": "c1", "description": "Show working: v = u + at", "max_marks": 2.0, "keywords": ["u", "a", "t"]},
    {"id": "c2", "description": "Final answer: v = 30", "max_marks": 2.0, "keywords": []},
]
r = ev.evaluate(
    student_text="v = 30",
    rubric_criteria=rubric,
    reference_answer="30",
    question_text="Find velocity",
    reference_approved=True,
    ocr_confidence=None,
)
c1 = next(c for c in r["criteria"] if c["criterion_id"] == "c1")
c2 = next(c for c in r["criteria"] if c["criterion_id"] == "c2")
print(f"  c1 (working) awarded={c1['awarded_marks']}/2.0  final_match={c1['final_answer_match']}")
print(f"  c2 (final)   awarded={c2['awarded_marks']}/2.0  final_match={c2['final_answer_match']}")
print(f"  total={r['total_score']}/{r['max_score']}")
print(f"  PASS c2==2.0: {c2['awarded_marks'] == 2.0}")
print(f"  PASS c1<2.0:  {c1['awarded_marks'] < 2.0}")

print()
print("=== Official test 3: TestCorrectStepsIncorrectFinal ===")
rubric2 = [
    {"id": "c1", "description": "Substitute values: F = m * a", "max_marks": 2.0, "keywords": ["F", "m", "a"]},
    {"id": "c2", "description": "Final answer: F = 20 N", "max_marks": 2.0, "keywords": []},
]
r2 = ev.evaluate(
    student_text="F = m * a\nF = 2 * a\nF = 99 N",
    rubric_criteria=rubric2,
    reference_answer="F = 20",
    question_text="Calculate force",
    reference_approved=True,
    ocr_confidence=None,
)
sc = next(c for c in r2["criteria"] if c["criterion_id"] == "c1")
fc = next(c for c in r2["criteria"] if c["criterion_id"] == "c2")
print(f"  c1 (step)  awarded={sc['awarded_marks']}/2.0")
print(f"  c2 (final) awarded={fc['awarded_marks']}/2.0")
print(f"  total={r2['total_score']}/{r2['max_score']}")
print(f"  PASS step>0:    {sc['awarded_marks'] > 0}")
print(f"  PASS final==0:  {fc['awarded_marks'] == 0.0}")
print(f"  PASS total<max: {r2['total_score'] < r2['max_score']}")

# Also verify: 'Final answer: F = 20 N' has a digit, so reference_answer IS used for it
# 'Show working: v = u + at' has no digit, so reference_answer is NOT used for it
print()
print("=== allow_ref_answer logic check ===")
import re
descs = [
    "Show working: v = u + at",          # no digit -> False
    "Final answer: F = 20 N",            # has digit -> True
    "Final answer: v = 30",              # has digit -> True
    "Correct calculation: F = 12",       # has digit -> True
    "Substitute values: F = m * a",      # no digit -> False
    "Final answer is 5",                 # has digit -> True
    "Correct formula: F = m * a",        # no digit -> False
    "Final answer: x = 5",              # has digit -> True
]
for d in descs:
    has_num = bool(re.search(r"\b\d", d))
    print(f"  {has_num!s:5}  '{d}'")
