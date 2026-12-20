import sys, re
sys.path.insert(0, '.')
from app.services.mathematical_evaluator import MathematicalEvaluator, _parse_expression

ev = MathematicalEvaluator()

# TC5 regression: "F = m*a / F=3*4 / F=12", ref=12, c1='Correct formula: F = m * a'
# c1 desc has no digit -> allow_ref_answer=False -> c1 can only use step evidence
# keywords F,m,a are present -> partial 0.5/1.0
# c2 'Correct substitution: F = 3 * 4' -> has digits 3,4 -> allow_ref_answer=True
# ref=12, last line '12' -> 12==12 -> full marks (unexpected: 3*4 step, not final)
# c3 'Correct calculation: F = 12' -> has digit 12 -> allow_ref_answer=True
# ref=12, last line '12' -> 12==12 -> full marks (correct: this IS the right criteria)
# c4 'Final answer is 12' -> has digit 12 -> allow_ref_answer=True -> full marks
rubric = [
    {"id":"c1","description":"Correct formula: F = m * a","max_marks":1.0,"keywords":["F","m","a"]},
    {"id":"c2","description":"Correct substitution: F = 3 * 4","max_marks":1.0,"keywords":["3","4"]},
    {"id":"c3","description":"Correct calculation: F = 12","max_marks":1.0,"keywords":["12"]},
    {"id":"c4","description":"Final answer is 12","max_marks":2.0,"keywords":["12"]},
]
r = ev.evaluate(
    student_text="F = m * a\nF = 3 * 4\nF = 12",
    rubric_criteria=rubric,
    reference_answer="12",
    question_text="Q", reference_approved=True, ocr_confidence=None,
)
print("TC5: correct working + correct final (expected total=5.0)")
for c in r["criteria"]:
    print(f"  [{c['criterion_id']}] {c['awarded_marks']}/{c['max_marks']}  match={c['final_answer_match']}  feedback={c['feedback'][:60]!r}")
print(f"  total={r['total_score']}/{r['max_score']}")
# Problem: c1 'F = m * a' has no digit, allow_ref=False, so it only gets 0.5 from keywords
# That means total = 0.5+1+1+2 = 4.5 not 5.0
# Fix: c1 has keywords ["F","m","a"] and all three are in student text
# _find_step_evidence returns partial (0.5) not full because step_found uses half-marks
# Previously: _check_final_answer would find "12" anywhere and award full marks on c1 too
# Post-fix: c1 is correctly partial (0.5) since it's a formula step, not a final-answer step
# The verify script assertion "total==max" is wrong for this rubric design.
# c1 is a working step; it SHOULD get partial marks (0.5) not full.

print()
# TC7a regression: "9.8 m/s", desc='Answer in m/s', ref='9.8'
# desc 'Answer in m/s' has NO digit -> allow_ref_answer=False
# So _check_final_answer uses only the criterion description as ref
# parse_expr('Answer in m/s') -> likely fails (mixed text/symbols)
# So ref_exprs is empty -> returns error -> 0 marks
# Fix needed: unit-answer criteria must still use reference_answer
# 'Answer in m/s' has no digit but the reference '9.8' IS the value.
# The heuristic 'has digit in desc' needs to also allow when keywords contain the unit.

desc = "Answer in m/s"
has_num = bool(re.search(r"\b\d", desc))
print(f"desc '{desc}' has_num={has_num}")
crit_expr, err = _parse_expression(desc)
print(f"  parse -> {crit_expr!r}  err={err!r}")
# No digit, no parseable expression -> allow_ref=False -> ref not used
# But the reference '9.8' IS the expected final answer. We need ref here.

# Root: the allow_ref_answer guard is too broad.
# The correct guard: only suppress reference_answer when criterion description
# CANNOT contain any numeric expected value AND parses entirely as free-symbol algebra.
# "Answer in m/s" has no numeric value -> we should still allow ref
# "Show working: v = u + at" has no numeric value -> we should NOT allow ref
# Difference: "Answer in m/s" is an answer-type criterion (keywords hint at units/value)
#             "Show working" is a process criterion
# Better heuristic: suppress reference_answer only when crit_desc explicitly
# contains a "process" verb (show, write, state, derive, prove, substitute, apply, use)
# AND has no digit. OR: only suppress when the description parses to a multi-symbol
# algebraic expression (has free symbols in parsed result).

crit_v = _parse_expression("Show working: v = u + at")
print()
print(f"parse 'Show working: v = u + at' -> {crit_v[0]!r}  free_symbols={crit_v[0].free_symbols if crit_v[0] else None}")
crit_a = _parse_expression("Answer in m/s")
print(f"parse 'Answer in m/s' -> {crit_a[0]!r}")

crit_f = _parse_expression("Correct formula: F = m * a")
print(f"parse 'Correct formula: F = m * a' -> {crit_f[0]!r}")
# "v = u + at" parses as v - u - a*t or similar, has free symbols
# "F = m * a" parses as F - m*a, has free symbols  
# "Answer in m/s" -> likely parse error or single-symbol

# Better rule: suppress reference_answer when:
# (a) crit_desc has no digit (already checked), AND
# (b) the parsed crit_expr has at least 2 distinct free symbols
#     (meaning it's a symbolic relation like v=u+at or F=m*a,
#      not a final-answer type like "Answer" or "Final answer")
if crit_v[0] is not None:
    print(f"  v=u+at free_symbols count: {len(crit_v[0].free_symbols)}")
if crit_f[0] is not None:
    print(f"  F=m*a  free_symbols count: {len(crit_f[0].free_symbols)}")
