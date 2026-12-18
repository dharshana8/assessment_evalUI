import re
from typing import Any, Dict, List, Optional

from app.services.nli_engine import NLIEngine
from app.services.similarity_engine import SimilarityEngine
from app.services.text_processor import TextProcessor


class PS2VerificationService:
    """
    Standalone PS2 AI Hallucination Detection & Reliability Verification Service.
    Reuses NLIEngine, SimilarityEngine, and TextProcessor as read-only dependencies
    without modifying any PS6 evaluation logic.
    """

    OPINION_MARKERS = (
        "i think", "i believe", "in my opinion", "arguably", "probably",
        "maybe", "perhaps", "might", "could be", "seems", "appears",
        "it is possible", "we assume", "assuming", "likely", "should"
    )

    def __init__(
        self,
        nli_engine: Optional[NLIEngine] = None,
        similarity_engine: Optional[SimilarityEngine] = None,
    ):
        self._nli_engine = nli_engine
        self._similarity_engine = similarity_engine

    @property
    def nli_engine(self) -> NLIEngine:
        if self._nli_engine is None:
            self._nli_engine = NLIEngine()
        return self._nli_engine

    @property
    def similarity_engine(self) -> SimilarityEngine:
        if self._similarity_engine is None:
            self._similarity_engine = SimilarityEngine()
        return self._similarity_engine

    FRAMING_MARKERS = (
        "following are", "in conclusion", "to summarize", "below are",
        "several advantages", "key advantages", "main advantages",
    )

    @staticmethod
    def _classify_claim_type(sentence: str) -> str:
        lower = sentence.lower()
        if any(marker in lower for marker in PS2VerificationService.OPINION_MARKERS):
            return "opinion_or_assumption"
        if any(marker in lower for marker in PS2VerificationService.FRAMING_MARKERS) and len(lower.split()) <= 16:
            return "framing"
        return "factual"

    @staticmethod
    def _extract_numbers(text: str) -> List[str]:
        return re.findall(r"\b\d+(?:\.\d+)?\b", text)

    @staticmethod
    def _split_into_claims(sentence: str) -> List[str]:
        """Split a compound sentence into individual sub-claims when safe."""
        parts = re.split(r"\s*;\s*|,\s+(?:and|but|while|whereas)\s+", sentence)
        valid_parts = [p.strip() for p in parts if len(p.strip().split()) >= 3]
        if len(valid_parts) == len(parts) >= 2 and all(p in sentence for p in valid_parts):
            return valid_parts
        return [sentence]

    def verify(
        self,
        response_text: str,
        source_context: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Verify AI-generated response_text against optional source_context.

        Note: reliability_score, hallucination_probability, factual_consistency,
        and confidence_score are heuristic estimates (0-100) derived from NLI
        and semantic similarity signals, not calibrated statistical probabilities.

        Scoring Formula (when source_context is provided and factual claims exist):
        - factual_consistency = (supported_count / factual_count) * 100
        - hallucination_probability = ((contradicted_count * 1.0 + (unsupported_count + unverifiable_count) * 0.4) / factual_count) * 100 (clamped 0-100)
        - reliability_score = max(0, min(100, 100 - hallucination_probability))
        When no source_context is provided:
        - External factual verification is not performed; factual_consistency is None,
          verdict is "unverifiable" (unless internal contradictions are detected).
        """
        if not response_text or not isinstance(response_text, str) or not response_text.strip():
            return {
                "reliability_score": 0.0,
                "hallucination_probability": 0.0,
                "factual_consistency": None,
                "confidence_score": 0.0,
                "verdict": "unverifiable",
                "claims": [],
                "flagged_spans": [],
                "supporting_evidence": [],
                "recommendations": ["Provide non-empty AI response text for verification."],
            }

        raw_sents = [s["text"] for s in TextProcessor.segment_sentences(response_text)]
        if not raw_sents:
            raw_sents = [response_text.strip()]
        resp_sents: List[str] = []
        for s in raw_sents:
            resp_sents.extend(self._split_into_claims(s))

        if len(resp_sents) > 64:
            raise ValueError("Verify at most 64 claims per request.")

        has_source = bool(source_context and source_context.strip())
        source_sents = (
            [s["text"] for s in TextProcessor.segment_sentences(source_context)]
            if has_source
            else []
        )
        if len(source_sents) > 1000:
            raise ValueError("Provide at most 1000 evidence sentences.")
        source_embs = self.similarity_engine.encode_sentences(source_sents) if source_sents else None

        # Check internal contradictions between factual sentences
        internal_contra_indices = set()
        factual_indices = [
            i for i, s in enumerate(resp_sents) if self._classify_claim_type(s) == "factual"
        ]
        neg_words = {"no", "not", "never", "without", "cannot", "doesn't", "don't", "isn't", "aren't", "prevents", "lacks"}
        if len(factual_indices) >= 2:
            resp_embs = self.similarity_engine.encode_sentences(resp_sents)
            for idx_a in range(len(factual_indices)):
                i = factual_indices[idx_a]
                sims_i = self.similarity_engine.compute_similarity_with_embs(resp_sents[i], resp_embs)
                i_neg = bool(neg_words.intersection(set(resp_sents[i].lower().split())))
                for idx_b in range(idx_a + 1, len(factual_indices)):
                    j = factual_indices[idx_b]
                    j_neg = bool(neg_words.intersection(set(resp_sents[j].lower().split())))
                    if sims_i[j] >= 0.35 and i_neg != j_neg:
                        pair_res = self.nli_engine.evaluate_pair(resp_sents[i], resp_sents[j])
                        if pair_res["contradiction"] > 0.85:
                            internal_contra_indices.add(i)
                            internal_contra_indices.add(j)

        claims_out: List[Dict[str, Any]] = []
        flagged_spans: List[Dict[str, Any]] = []
        supporting_evidence: List[Dict[str, Any]] = []
        claim_confidences: List[float] = []

        cursor = 0
        supported_count = 0
        contradicted_count = 0
        unsupported_count = 0
        unverifiable_count = 0
        factual_count = 0

        for idx, sent in enumerate(resp_sents):
            start_char = response_text.find(sent, cursor)
            if start_char == -1:
                start_char = cursor
            end_char = start_char + len(sent)
            cursor = end_char

            claim_type = self._classify_claim_type(sent)
            if claim_type != "factual":
                claims_out.append({
                    "claim_id": idx,
                    "text": sent,
                    "claim_type": claim_type,
                    "status": "unverifiable",
                    "confidence": 80.0,
                    "explanation": "Opinion, assumption, or hedged statement; not treated as a factual hallucination.",
                    "supporting_source": None,
                })
                claim_confidences.append(80.0)
                continue

            factual_count += 1

            if idx in internal_contra_indices and not has_source:
                contradicted_count += 1
                expl = "Claim contradicts another factual statement within the same response."
                claims_out.append({
                    "claim_id": idx,
                    "text": sent,
                    "claim_type": claim_type,
                    "status": "contradicted",
                    "confidence": 85.0,
                    "explanation": expl,
                    "supporting_source": None,
                })
                flagged_spans.append({"text": sent, "start_char": start_char, "end_char": end_char, "explanation": expl})
                claim_confidences.append(85.0)
                continue

            if not has_source:
                unverifiable_count += 1
                claims_out.append({
                    "claim_id": idx,
                    "text": sent,
                    "claim_type": claim_type,
                    "status": "unverifiable",
                    "confidence": 50.0,
                    "explanation": "No source context provided; external factual verification was not performed.",
                    "supporting_source": None,
                })
                claim_confidences.append(50.0)
                continue

            # Compare against source_sents
            sims = self.similarity_engine.compute_similarity_with_embs(sent, source_embs)
            # Run the expensive cross-encoder only on the closest evidence.
            candidates = sorted(range(len(sims)), key=sims.__getitem__, reverse=True)[:8]
            predictions = self.nli_engine.evaluate_sentences(
                hypothesis=sent, premises=[source_sents[i] for i in candidates]
            )
            nli_list = dict(zip(candidates, predictions))

            best_idx = 0
            best_score = -1.0
            for s_i in candidates:
                ent = nli_list[s_i]["entailment"]
                sim = sims[s_i] if s_i < len(sims) else 0.0
                score = sim * 0.65 + ent * 0.35
                if score > best_score:
                    best_score = score
                    best_idx = s_i

            best_src = source_sents[best_idx]
            best_nli = nli_list[best_idx]
            best_sim = sims[best_idx] if best_idx < len(sims) else 0.0

            # Numeric mismatch check against best matching source sentence
            claim_nums = set(self._extract_numbers(sent))
            src_nums = set(self._extract_numbers(best_src))
            numeric_mismatch = bool(claim_nums and src_nums and not claim_nums.intersection(src_nums) and best_sim >= 0.45)

            neg_words = {"no", "not", "never", "without", "cannot", "doesn't", "don't", "isn't", "aren't", "prevents", "lacks"}
            sent_neg = bool(neg_words.intersection(set(sent.lower().split())))
            src_neg = bool(neg_words.intersection(set(best_src.lower().split())))
            polarity_flip = sent_neg != src_neg

            if best_sim < 0.35 and best_nli["entailment"] < 0.25 and idx not in internal_contra_indices:
                status = "unsupported"
                unsupported_count += 1
                conf = round((1.0 - best_sim) * 80.0, 2)
                expl = "Claim is not mentioned or supported in the provided source context (not necessarily fabricated)."
                flagged_spans.append({"text": sent, "start_char": start_char, "end_char": end_char, "explanation": expl})
            elif (
                best_nli["contradiction"] > 0.85
                or (best_nli["contradiction"] > 0.65 and polarity_flip)
                or numeric_mismatch
                or (not has_source and idx in internal_contra_indices)
            ):
                status = "contradicted"
                contradicted_count += 1
                conf = round(max(best_nli["contradiction"], 0.75 if numeric_mismatch else 0.0) * 100.0, 2)
                expl = (
                    f"Numerical mismatch with source ('{best_src}')."
                    if numeric_mismatch
                    else f"Claim contradicts source evidence: \"{best_src}\"."
                )
                flagged_spans.append({"text": sent, "start_char": start_char, "end_char": end_char, "explanation": expl})
                supporting_evidence.append({"claim_id": idx, "source_text": best_src, "relation": "contradiction"})
            elif (
                best_nli["entailment"] >= 0.55
                or (best_nli["entailment"] >= 0.30 and best_sim >= 0.50)
                or (best_sim >= 0.80 and best_nli["entailment"] >= 0.20 and not polarity_flip)
            ):
                status = "supported"
                supported_count += 1
                conf = round(max(best_nli["entailment"], best_sim) * 100.0, 2)
                expl = f"Supported by source: \"{best_src}\"."
                supporting_evidence.append({"claim_id": idx, "source_text": best_src, "relation": "entailment"})
            else:
                status = "unverifiable"
                unverifiable_count += 1
                conf = 50.0
                expl = "Insufficient confidence to classify claim against the provided source."

            claim_confidences.append(conf)
            claims_out.append({
                "claim_id": idx,
                "text": sent,
                "claim_type": claim_type,
                "status": status,
                "confidence": conf,
                "semantic_similarity": round(float(best_sim), 4),
                "nli_entailment": round(float(best_nli["entailment"]), 4),
                "nli_contradiction": round(float(best_nli["contradiction"]), 4),
                "explanation": expl,
                "supporting_source": best_src if status in ("supported", "contradicted") else None,
            })

        # Scoring
        avg_conf = round(sum(claim_confidences) / len(claim_confidences), 2) if claim_confidences else 0.0
        recommendations: List[str] = []

        if not has_source:
            factual_consistency = None
            if contradicted_count > 0:
                hallucination_prob = round(min(100.0, (contradicted_count / max(1, factual_count)) * 100.0), 2)
                reliability_score = round(max(0.0, 100.0 - hallucination_prob), 2)
                verdict = "misleading"
                recommendations.append("Resolve internal contradictions between factual claims.")
            else:
                hallucination_prob = 0.0
                reliability_score = 50.0
                verdict = "unverifiable"
                recommendations.append("External factual verification was not performed because no source_context was provided.")
        elif factual_count == 0:
            factual_consistency = None
            hallucination_prob = 0.0
            reliability_score = 70.0
            verdict = "unverifiable"
            recommendations.append("Response contains only opinions or assumptions; no factual claims to verify.")
        else:
            factual_consistency = round((supported_count / factual_count) * 100.0, 2)
            raw_halluc = ((contradicted_count * 1.0 + (unsupported_count + unverifiable_count) * 0.4) / factual_count) * 100.0
            hallucination_prob = round(max(0.0, min(100.0, raw_halluc)), 2)
            reliability_score = round(max(0.0, min(100.0, 100.0 - hallucination_prob)), 2)

            if contradicted_count > 0 and supported_count == 0:
                verdict = "fabricated"
            elif contradicted_count > 0:
                verdict = "partially_reliable" if reliability_score >= 60.0 else "misleading"
            elif supported_count == factual_count:
                verdict = "trustworthy"
            elif supported_count > 0:
                verdict = "partially_reliable"
            else:
                verdict = "unverifiable"

            if contradicted_count > 0:
                recommendations.append("Correct or remove claims that contradict the source context.")
            if unsupported_count > 0:
                recommendations.append("Add citations or verify unsupported claims against trusted sources.")
            if not recommendations:
                recommendations.append("All factual claims are supported by the provided source.")

        return {
            "reliability_score": reliability_score,
            "hallucination_probability": hallucination_prob,
            "factual_consistency": factual_consistency,
            "confidence_score": avg_conf,
            "verdict": verdict,
            "claims": claims_out,
            "flagged_spans": flagged_spans,
            "supporting_evidence": supporting_evidence,
            "recommendations": recommendations,
        }
