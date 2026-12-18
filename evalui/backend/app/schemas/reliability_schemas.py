from typing import List, Optional, Union
from pydantic import BaseModel, Field


class VerifyRequest(BaseModel):
    response_text: str = Field(..., description="AI-generated response text to verify")
    source_context: Optional[Union[List[str], str]] = Field(
        default=None,
        description="Optional trusted source document(s) for factual verification",
    )


class ClaimResult(BaseModel):
    claim_id: int
    text: str
    claim_type: str
    status: str
    confidence: float
    explanation: str
    supporting_source: Optional[str] = None


class FlaggedSpan(BaseModel):
    text: str
    start_char: int
    end_char: int
    explanation: str


class SupportingEvidence(BaseModel):
    claim_id: int
    source_text: str
    relation: str


class VerifyResponse(BaseModel):
    reliability_score: float
    hallucination_probability: float
    factual_consistency: Optional[float] = None
    confidence_score: float
    verdict: str
    claims: List[ClaimResult]
    flagged_spans: List[FlaggedSpan]
    supporting_evidence: List[SupportingEvidence]
    recommendations: List[str]


class ReliabilityHealthResponse(BaseModel):
    status: str
    service: str
    available: bool
