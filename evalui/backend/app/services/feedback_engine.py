from typing import List, Dict, Any, Optional
from app.core.config import settings


class FeedbackEngine:
    @staticmethod
    def detect_keyword_stuffing(
        lexical_score: float,
        semantic_score: float,
        entailment_score: float,
        sentence_text: str = ""
    ) -> bool:
        """
        Detect keyword stuffing:
        Must have high keyword presence (lexical_score >= 0.70).
        If the text is an ungrammatical list or repetitive term string with low entailment/semantic support, flag as keyword stuffing.
        If the sentence is a grammatically coherent sentence with verbs and proper structure, it is NOT keyword stuffing.
        """
        if lexical_score < settings.KEYWORD_STUFFING_LEXICAL_MIN:
            return False

        # Check linguistic coherence first when sentence_text is available:
        # An ungrammatical, repetitive keyword list (no verbs + low unique-word ratio)
        # is keyword stuffing even if bag-of-words semantic similarity is high.
        if sentence_text:
            words = [w.strip(".,!?;:\"'()[]{}").lower() for w in sentence_text.split() if w.strip()]
            unique_words = set(words)
            repetition_ratio = len(unique_words) / len(words) if words else 1.0
            has_verbs = any(
                w.endswith(('ed', 'ing')) or w in {
                    'is', 'are', 'was', 'were', 'be', 'been', 'has', 'have', 'had',
                    'does', 'do', 'did', 'can', 'could', 'may', 'might', 'will', 'would',
                    'uses', 'use', 'establishes', 'establish', 'sends', 'send',
                    'responds', 'respond', 'completes', 'complete', 'converts', 'convert',
                    'transforms', 'transform', 'acknowledges', 'acknowledge', 'begins', 'begin'
                }
                for w in words
            )

            if not has_verbs and repetition_ratio < 0.75:
                return True

            if len(words) >= 6 and has_verbs and (entailment_score >= 0.25 or semantic_score >= 0.45):
                return False

        # If strong entailment (>=0.40) or strong semantic support (>=0.55), NOT keyword stuffing
        if entailment_score >= 0.40 or semantic_score >= 0.55 or (entailment_score >= 0.25 and semantic_score >= 0.45):
            return False

        return True


    @staticmethod
    def generate_criterion_feedback_data(
        status: str,
        criterion_desc: str,
        missing_keywords: List[str],
        keyword_stuffing: bool,
        evidence_text: str = "",
        contradiction_prob: float = 0.0,
        awarded_marks: float = 0.0,
        max_marks: float = 1.0
    ) -> Dict[str, Any]:
        """
        Generate detailed, evidence-grounded, specific, actionable feedback for a single criterion.
        All feedback is derived deterministically from actual evaluation signals — no external LLM.

        Returns structured dictionary containing:
          - criterion_name
          - max_marks
          - awarded_marks
          - status
          - supporting_evidence (supporting sentence)
          - missing_concepts
          - contradiction (if present)
          - improvement_suggestion
          - feedback (combined grounded feedback string)
        """
        crit_name = criterion_desc.strip()
        evidence_clean = evidence_text.strip() if evidence_text else ""
        missing_str = ", ".join(missing_keywords) if missing_keywords else ""

        supporting_sentence = evidence_clean if evidence_clean else None
        contradiction_detail = None
        improvement_suggestion = ""
        feedback_parts = []

        if keyword_stuffing:
            feedback_parts.append("⚠ Keyword stuffing detected: Rubric terms were listed without coherent semantic structure.")

        if status == "ENTAILED":
            if evidence_clean:
                feedback_parts.append(f"Correctly identified: \"{evidence_clean}\" directly supports '{crit_name}'.")
            else:
                feedback_parts.append(f"The requirement for '{crit_name}' is fully satisfied in your response.")

            if missing_keywords:
                improvement_suggestion = f"Consider incorporating additional detail on {missing_str} for maximum technical completeness."
            else:
                improvement_suggestion = "Maintain this level of precision and supporting evidence in your explanations."

        elif status == "PARTIAL":
            if evidence_clean:
                feedback_parts.append(f"Identified partially in answer: \"{evidence_clean}\".")
            else:
                feedback_parts.append(f"The answer partially addresses '{crit_name}'.")

            if missing_keywords:
                feedback_parts.append(f"However, key required concept(s) missing or incomplete: [{missing_str}].")
                improvement_suggestion = f"To earn full credit, explicitly explain how {missing_str} relates to '{crit_name}'."
            else:
                feedback_parts.append("The response lacks sufficient context or depth to satisfy the full rubric criterion.")
                improvement_suggestion = f"Elaborate further on '{crit_name}' with specific explanations and step-by-step detail."

        elif status == "CONTRADICTED":
            if evidence_clean:
                feedback_parts.append(f"Direct contradiction found in answer: \"{evidence_clean}\".")
            else:
                feedback_parts.append(f"The student's statement directly conflicts with '{crit_name}'.")

            contradiction_detail = f"Statement conflicts with factual rubric requirements for '{crit_name}' (contradiction score: {contradiction_prob:.2f})."
            feedback_parts.append(contradiction_detail)

            if missing_keywords:
                improvement_suggestion = f"Correct the contradictory statement and address required concept(s): {missing_str}."
            else:
                improvement_suggestion = f"Review core domain principles for '{crit_name}' and correct the contradictory statement."

        else:  # UNSUPPORTED or REFERENCE_REVIEW_REQUIRED
            if status == "REFERENCE_REVIEW_REQUIRED":
                feedback_parts.append(f"Evaluation suspended for '{crit_name}': Reference answer or rubric requires instructor review.")
                improvement_suggestion = "Pending instructor review of reference answer reliability."
            else:
                feedback_parts.append(f"No supporting evidence found in the student answer for '{crit_name}'.")
                if missing_keywords:
                    feedback_parts.append(f"Missing required concept(s): [{missing_str}].")
                    improvement_suggestion = f"Include a clear explanation addressing '{crit_name}' covering key concept(s): {missing_str}."
                else:
                    improvement_suggestion = f"Provide a direct explanation for '{crit_name}' in your response."

        feedback_parts.append(f"Suggestion: {improvement_suggestion}")
        feedback_text = " ".join(feedback_parts)

        return {
            "criterion_name": crit_name,
            "max_marks": max_marks,
            "awarded_marks": awarded_marks,
            "status": status,
            "supporting_evidence": supporting_sentence,
            "missing_concepts": missing_keywords,
            "contradiction": contradiction_detail,
            "improvement_suggestion": improvement_suggestion,
            "feedback": feedback_text
        }

    @staticmethod
    def generate_criterion_feedback(
        status: str,
        criterion_desc: str,
        missing_keywords: List[str],
        keyword_stuffing: bool,
        evidence_text: str = "",
        contradiction_prob: float = 0.0,
        awarded_marks: float = 0.0,
        max_marks: float = 1.0
    ) -> str:
        """
        Generate deterministic explainable feedback for a single criterion evaluation.
        """
        res = FeedbackEngine.generate_criterion_feedback_data(
            status=status,
            criterion_desc=criterion_desc,
            missing_keywords=missing_keywords,
            keyword_stuffing=keyword_stuffing,
            evidence_text=evidence_text,
            contradiction_prob=contradiction_prob,
            awarded_marks=awarded_marks,
            max_marks=max_marks
        )
        return res["feedback"]

    @staticmethod
    def generate_overall_summary(
        criteria_evals: List[Dict[str, Any]],
        total_score: float,
        max_score: float
    ) -> str:
        """Generate high-level overall summary for student performance."""
        percentage = (total_score / max_score * 100.0) if max_score > 0 else 0.0
        
        contradicted_count = sum(1 for c in criteria_evals if c.get("status") == "CONTRADICTED")
        entailed_count = sum(1 for c in criteria_evals if c.get("status") == "ENTAILED")
        keyword_stuffed_count = sum(1 for c in criteria_evals if c.get("keyword_stuffing_detected"))

        summary = []
        if percentage >= 85:
            summary.append("Excellent answer! The submission demonstrates strong understanding across nearly all rubric criteria.")
        elif percentage >= 60:
            summary.append("Good attempt. Most core concepts are addressed, though some criteria received partial credit.")
        elif percentage >= 30:
            summary.append("Basic understanding shown, but several required rubric criteria are missing or partially explained.")
        else:
            summary.append("The submission does not adequately cover the required concepts or rubric criteria.")

        if contradicted_count > 0:
            summary.append(f"Notice: {contradicted_count} criterion statement(s) contained direct factual contradictions.")

        if keyword_stuffed_count > 0:
            summary.append(f"Warning: Possible keyword stuffing detected in {keyword_stuffed_count} criterion area(s).")

        return " ".join(summary)

