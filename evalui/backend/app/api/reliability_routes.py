from fastapi import APIRouter, Depends, HTTPException
from app.core.logging_config import logger
from app.core.security import get_current_user
from app.schemas.reliability_schemas import (
    ReliabilityHealthResponse,
    VerifyRequest,
    VerifyResponse,
)
from app.services.ps2_verification_service import PS2VerificationService

router = APIRouter(tags=["PS2 Reliability Verification"])
_ps2_service = PS2VerificationService()


@router.get("/reliability/health", response_model=ReliabilityHealthResponse)
def reliability_health() -> ReliabilityHealthResponse:
    """Check availability of the independent PS2 verification service."""
    return ReliabilityHealthResponse(
        status="ok",
        service="ps2_verification_service",
        available=True,
    )


@router.post("/verify", response_model=VerifyResponse, dependencies=[Depends(get_current_user)])
def verify_response(request: VerifyRequest) -> VerifyResponse:
    """Verify an AI-generated response against optional trusted source context."""
    if not request.response_text or not request.response_text.strip():
        raise HTTPException(
            status_code=400,
            detail="response_text must not be empty.",
        )

    normalized_source = None
    if isinstance(request.source_context, list):
        non_empty = [doc.strip() for doc in request.source_context if isinstance(doc, str) and doc.strip()]
        normalized_source = "\n".join(non_empty) if non_empty else None
    elif isinstance(request.source_context, str) and request.source_context.strip():
        normalized_source = request.source_context.strip()

    if len(request.response_text) > 12000 or len(normalized_source or "") > 100000:
        raise HTTPException(413, "Split the response or evidence into smaller passages.")

    try:
        result = _ps2_service.verify(
            response_text=request.response_text,
            source_context=normalized_source,
        )
        return VerifyResponse(**result)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("PS2 verification failed unexpectedly")
        raise HTTPException(
            status_code=503,
            detail="Verification unavailable. Check model readiness.",
        ) from exc
