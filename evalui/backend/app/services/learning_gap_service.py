from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
from sqlalchemy.orm import Session

from app.models.db_models import (
    Assignment,
    AssessmentQuestion,
    CriterionEvaluation,
    Evaluation,
    RubricCriterion,
    Submission,
)
from app.services.similarity_engine import SimilarityEngine


class LearningGapService:
    """Aggregates criterion-level learning gaps and semantic misconception groups for faculty."""

    SIMILARITY_THRESHOLD = 0.72
    MIN_GROUP_SIZE = 2
    _cache: Dict[Tuple[Optional[str], int, str], Dict[str, Any]] = {}
    _similarity_engine: Optional[SimilarityEngine] = None

    @classmethod
    def _get_similarity_engine(cls) -> SimilarityEngine:
        if cls._similarity_engine is None:
            cls._similarity_engine = SimilarityEngine()
        return cls._similarity_engine

    @staticmethod
    def classify_gap(ce: CriterionEvaluation, max_marks: float) -> Optional[str]:
        ratio = (float(ce.awarded_marks) / float(max_marks)) if max_marks > 0 else 0.0
        status = (ce.status or "").upper()
        if status == "ENTAILED" and ratio >= 0.6:
            return None
        if status == "CONTRADICTED" or float(ce.contradiction_probability or 0.0) >= 0.45:
            return "CONCEPTUAL_MISCONCEPTION"
        if status == "MISSING" and not (ce.evidence_text and ce.evidence_text.strip()):
            return "MISSING_ANSWER"
        if status == "ENTAILED" and ratio < 0.6:
            return "CORRECT_LOW_MARKS"
        if not (ce.evidence_text and ce.evidence_text.strip()) and float(ce.awarded_marks or 0.0) == 0.0:
            return "INSUFFICIENT_EVIDENCE"
        return "INCOMPLETE_ANSWER"

    @classmethod
    def compute_learning_gaps(
        cls,
        db: Session,
        assignment_id: Optional[str] = None,
        allowed_creator_ids: Optional[set] = None,
    ) -> Dict[str, Any]:
        # 1. Filter published & approved assignments
        asm_query = db.query(Assignment).filter(Assignment.is_published == True)
        if assignment_id:
            asm_query = asm_query.filter(Assignment.id == assignment_id)
        assignments = asm_query.all()
        if allowed_creator_ids is not None:
            assignments = [a for a in assignments if a.created_by in allowed_creator_ids]

        approved_assignments: Dict[str, Assignment] = {}
        assignment_topics: Dict[str, str] = {}
        for asm in assignments:
            qs = (
                db.query(AssessmentQuestion)
                .filter(AssessmentQuestion.assignment_id == asm.id)
                .all()
            )
            if qs and any(q.review_status != "APPROVED" for q in qs):
                continue
            approved_assignments[asm.id] = asm
            topics = [q.topic for q in qs if q.topic]
            assignment_topics[asm.id] = topics[0] if len(set(topics)) == 1 else (asm.subject or asm.title)

        if not approved_assignments:
            return cls._empty_response()

        asm_ids = list(approved_assignments.keys())
        submissions = (
            db.query(Submission).filter(Submission.assignment_id.in_(asm_ids)).all()
        )
        if not submissions:
            return cls._empty_response()

        sub_map = {s.id: s for s in submissions}
        evals = (
            db.query(Evaluation)
            .filter(Evaluation.submission_id.in_(list(sub_map.keys())))
            .order_by(Evaluation.created_at.desc())
            .all()
        )
        if not evals:
            return cls._empty_response()

        # Cache key based on assignment_id, eval count, and latest evaluation timestamp
        latest_ts = str(evals[0].created_at) if evals[0].created_at else ""
        cache_key = (assignment_id, len(evals), latest_ts)
        if cache_key in cls._cache:
            return cls._cache[cache_key]

        # Deduplicate multiple attempts: keep latest evaluation per (student_id, assignment_id)
        latest_by_student_asm: Dict[Tuple[str, str], Evaluation] = {}
        for ev in evals:
            sub = sub_map.get(ev.submission_id)
            if not sub or not sub.student_id:
                continue
            key = (sub.student_id, sub.assignment_id)
            if key not in latest_by_student_asm:
                latest_by_student_asm[key] = ev

        unique_students = {k[0] for k in latest_by_student_asm.keys()}
        total_students_evaluated = len(unique_students)
        if total_students_evaluated == 0:
            return cls._empty_response()

        eval_ids = [ev.id for ev in latest_by_student_asm.values()]
        eval_to_student = {
            ev.id: sub_map[ev.submission_id].student_id
            for ev in latest_by_student_asm.values()
        }
        eval_to_asm = {
            ev.id: sub_map[ev.submission_id].assignment_id
            for ev in latest_by_student_asm.values()
        }

        crit_rows = (
            db.query(RubricCriterion)
            .filter(RubricCriterion.assignment_id.in_(asm_ids))
            .all()
        )
        crit_map = {c.id: c for c in crit_rows}

        ce_rows = (
            db.query(CriterionEvaluation)
            .filter(CriterionEvaluation.evaluation_id.in_(eval_ids))
            .all()
        )

        # Aggregate per criterion using unique student sets
        crit_stats: Dict[str, Dict[str, Any]] = {}
        topic_stats: Dict[str, Dict[str, Any]] = defaultdict(
            lambda: {"awarded": 0.0, "max": 0.0, "struggling_students": set()}
        )
        misconception_candidates: List[Dict[str, Any]] = []

        for ce in ce_rows:
            rc = crit_map.get(ce.criterion_id)
            if not rc:
                continue
            student_id = eval_to_student.get(ce.evaluation_id)
            asm_id = eval_to_asm.get(ce.evaluation_id)
            if not student_id or not asm_id:
                continue

            topic = assignment_topics.get(asm_id, "General")
            if rc.id not in crit_stats:
                crit_stats[rc.id] = {
                    "criterion_id": rc.id,
                    "description": rc.description,
                    "max_marks": float(rc.max_marks),
                    "topic": topic,
                    "students_evaluated": set(),
                    "struggling_students": set(),
                    "contradiction_students": set(),
                    "gap_breakdown": defaultdict(int),
                    "total_awarded": 0.0,
                }

            st = crit_stats[rc.id]
            st["students_evaluated"].add(student_id)
            st["total_awarded"] += float(ce.awarded_marks or 0.0)

            topic_stats[topic]["awarded"] += float(ce.awarded_marks or 0.0)
            topic_stats[topic]["max"] += float(rc.max_marks or 0.0)

            gap_type = cls.classify_gap(ce, float(rc.max_marks))
            if gap_type:
                st["struggling_students"].add(student_id)
                st["gap_breakdown"][gap_type] += 1
                topic_stats[topic]["struggling_students"].add(student_id)
                if gap_type == "CONCEPTUAL_MISCONCEPTION":
                    st["contradiction_students"].add(student_id)
                if gap_type in ("CONCEPTUAL_MISCONCEPTION", "INCOMPLETE_ANSWER") and ce.evidence_text:
                    misconception_candidates.append(
                        {
                            "student_id": student_id,
                            "topic": topic,
                            "criterion_description": rc.description,
                            "evidence_text": ce.evidence_text.strip(),
                            "gap_type": gap_type,
                        }
                    )

        criterion_gaps = []
        for st in crit_stats.values():
            n_eval = len(st["students_evaluated"])
            n_struggle = len(st["struggling_students"])
            n_contra = len(st["contradiction_students"])
            criterion_gaps.append(
                {
                    "criterion_id": st["criterion_id"],
                    "description": st["description"],
                    "topic": st["topic"],
                    "max_marks": st["max_marks"],
                    "avg_awarded": round(st["total_awarded"] / n_eval, 2) if n_eval else 0.0,
                    "students_evaluated": n_eval,
                    "struggle_count": n_struggle,
                    "struggle_percentage": round((n_struggle / n_eval) * 100.0, 1) if n_eval else 0.0,
                    "contradiction_count": n_contra,
                    "gap_breakdown": dict(st["gap_breakdown"]),
                }
            )
        criterion_gaps.sort(key=lambda x: x["struggle_percentage"], reverse=True)

        misconception_groups = cls._cluster_misconceptions(
            misconception_candidates, total_students_evaluated
        )

        topic_heatmap = []
        for topic, ts in topic_stats.items():
            avg_pct = round((ts["awarded"] / ts["max"]) * 100.0, 1) if ts["max"] > 0 else 0.0
            topic_heatmap.append(
                {
                    "topic": topic,
                    "avg_percentage": avg_pct,
                    "students_struggling": len(ts["struggling_students"]),
                }
            )
        topic_heatmap.sort(key=lambda x: x["avg_percentage"])

        suggested_revision_topics = [
            cg["description"] for cg in criterion_gaps if cg["struggle_percentage"] >= 30.0
        ][:5]

        result = {
            "total_students_evaluated": total_students_evaluated,
            "criterion_gaps": criterion_gaps,
            "misconception_groups": misconception_groups,
            "topic_heatmap": topic_heatmap,
            "suggested_revision_topics": suggested_revision_topics,
        }
        cls._cache[cache_key] = result
        return result

    @classmethod
    def _cluster_misconceptions(
        cls, candidates: List[Dict[str, Any]], total_students: int
    ) -> List[Dict[str, Any]]:
        if len(candidates) < cls.MIN_GROUP_SIZE:
            return []

        texts = [c["evidence_text"] for c in candidates]
        embs = cls._get_similarity_engine().encode_sentences(texts)

        # Greedy cosine-similarity grouping (avoids unstable K-Means/DBSCAN on small datasets)
        groups: List[List[int]] = []
        group_centroids: List[np.ndarray] = []

        for idx, emb in enumerate(embs):
            norm = np.linalg.norm(emb)
            emb_n = emb / norm if norm > 0 else emb
            placed = False
            for g_idx, cent in enumerate(group_centroids):
                sim = float(np.dot(emb_n, cent))
                if sim >= cls.SIMILARITY_THRESHOLD:
                    groups[g_idx].append(idx)
                    placed = True
                    break
            if not placed:
                groups.append([idx])
                group_centroids.append(emb_n)

        output = []
        for g in groups:
            if len(g) < cls.MIN_GROUP_SIZE:
                continue
            unique_students = {candidates[i]["student_id"] for i in g}
            rep = candidates[g[0]]
            contra_count = sum(
                1 for i in g if candidates[i]["gap_type"] == "CONCEPTUAL_MISCONCEPTION"
            )
            output.append(
                {
                    "label": rep["criterion_description"],
                    "topic": rep["topic"],
                    "student_count": len(unique_students),
                    "percentage": round((len(unique_students) / total_students) * 100.0, 1)
                    if total_students
                    else 0.0,
                    "sample_evidence": rep["evidence_text"][:200],
                    "contradiction_rate": round((contra_count / len(g)) * 100.0, 1),
                }
            )
        output.sort(key=lambda x: x["student_count"], reverse=True)
        return output

    @staticmethod
    def _empty_response() -> Dict[str, Any]:
        return {
            "total_students_evaluated": 0,
            "criterion_gaps": [],
            "misconception_groups": [],
            "topic_heatmap": [],
            "suggested_revision_topics": [],
        }
