from app.api.uploads import read_upload
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy.orm import Session
from app.core.security import get_current_user
from app.database.database import get_db
from app.models.db_models import Submission, Assignment
from app.schemas.submission import TextSubmissionCreate, SubmissionResponse
from app.services.parser_service import ParserService, PDFParserException, ImageParserException
from app.services.handwriting_ocr_service import HandwritingOCRService, HandwritingOCRException
from app.services.audio_service import AudioService, AudioTranscriptionException, SUPPORTED_AUDIO_EXTENSIONS
from app.services.video_service import VideoService, VideoProcessingException, SUPPORTED_VIDEO_EXTENSIONS
from app.services.ingestion_service import IngestionService, IngestionException

router = APIRouter(prefix="/submissions", tags=["Submissions"], dependencies=[Depends(get_current_user)])

SUPPORTED_IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif", ".webp")

@router.post("/text", response_model=SubmissionResponse)
def submit_text(
    payload: TextSubmissionCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    assignment = db.query(Assignment).filter(Assignment.id == payload.assignment_id).first()
    if current_user.role == "STUDENT" and assignment and not assignment.is_published:
        raise HTTPException(404, "Assignment not found")
    if assignment and current_user.role in ("STAFF", "INSTRUCTOR") and assignment.created_by != current_user.id:
        raise HTTPException(403, "Assignment belongs to another instructor")
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found")

    if not payload.content.strip():
        raise HTTPException(400, "Answer cannot be blank")
    submission = Submission(
        assignment_id=payload.assignment_id,
        student_id=current_user.id if current_user.role == "STUDENT" else (payload.student_id or "STUDENT_001"),
        input_type="TEXT",
        original_filename=None,
        content=payload.content.strip(),
        ocr_confidence=None,  # Plain text — no OCR involved
    )
    db.add(submission)
    db.commit()
    db.refresh(submission)
    return submission

@router.post("/pdf", response_model=SubmissionResponse)
async def submit_pdf(
    assignment_id: str = Form(...),
    student_id: str = Form("STUDENT_001"),
    handwritten: bool = Form(False),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    from app.api.auth_routes import require_plan_feature
    require_plan_feature(current_user, "ocr_pdf")
    assignment = db.query(Assignment).filter(Assignment.id == assignment_id).first()
    if current_user.role == "STUDENT" and assignment and not assignment.is_published:
        raise HTTPException(404, "Assignment not found")
    if assignment and current_user.role in ("STAFF", "INSTRUCTOR") and assignment.created_by != current_user.id:
        raise HTTPException(403, "Assignment belongs to another instructor")
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found")

    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    pdf_bytes = await read_upload(file)
    if len(pdf_bytes) == 0:
        raise HTTPException(status_code=400, detail="Uploaded PDF file is empty")

    try:
        ocr_res = ParserService.extract_pdf_with_ocr_fallback(pdf_bytes, handwritten=handwritten)
    except PDFParserException as e:
        raise HTTPException(status_code=400, detail=str(e))

    if ocr_res["status"] == "EMPTY" or not ocr_res["text"]:
        raise HTTPException(
            status_code=400,
            detail="PDF contains no extractable or OCR-readable text."
        )

    submission = Submission(
        assignment_id=assignment_id,
        student_id=current_user.id if current_user.role == "STUDENT" else student_id,
        input_type=ocr_res["input_type"],
        original_filename=file.filename,
        content=ocr_res["text"],
        ocr_confidence=ocr_res.get("confidence"),
    )
    db.add(submission)
    db.commit()
    db.refresh(submission)

    return SubmissionResponse(
        id=submission.id,
        assignment_id=submission.assignment_id,
        student_id=submission.student_id,
        input_type=submission.input_type,
        original_filename=submission.original_filename,
        content=submission.content,
        submitted_at=submission.submitted_at,
        ocr_confidence=ocr_res["confidence"],
        extraction_status=ocr_res["status"],
        warnings=ocr_res["warnings"]
    )

@router.post("/image", response_model=SubmissionResponse)
async def submit_image(
    assignment_id: str = Form(...),
    student_id: str = Form("STUDENT_001"),
    handwritten: bool = Form(False),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    from app.api.auth_routes import require_plan_feature
    require_plan_feature(current_user, "ocr_pdf")
    assignment = db.query(Assignment).filter(Assignment.id == assignment_id).first()
    if current_user.role == "STUDENT" and assignment and not assignment.is_published:
        raise HTTPException(404, "Assignment not found")
    if assignment and current_user.role in ("STAFF", "INSTRUCTOR") and assignment.created_by != current_user.id:
        raise HTTPException(403, "Assignment belongs to another instructor")
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found")

    if not file.filename or not file.filename.lower().endswith(SUPPORTED_IMAGE_EXTENSIONS):
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported image format. Supported formats: {', '.join(SUPPORTED_IMAGE_EXTENSIONS)}"
        )

    image_bytes = await read_upload(file)
    if len(image_bytes) == 0:
        raise HTTPException(status_code=400, detail="Uploaded image file is empty")

    try:
        if handwritten:
            ocr_res = HandwritingOCRService.recognize_handwriting_bytes(image_bytes)
            input_type = "HANDWRITTEN_IMAGE"
        else:
            ocr_res = ParserService.extract_text_from_image_bytes(image_bytes)
            input_type = "IMAGE"
    except (ImageParserException, HandwritingOCRException) as e:
        raise HTTPException(status_code=400, detail=str(e))

    if ocr_res["status"] == "EMPTY" or not ocr_res["text"]:
        raise HTTPException(
            status_code=400,
            detail="No readable text could be extracted from the image."
        )

    submission = Submission(
        assignment_id=assignment_id,
        student_id=current_user.id if current_user.role == "STUDENT" else student_id,
        input_type=input_type,
        original_filename=file.filename,
        content=ocr_res["text"],
        ocr_confidence=ocr_res.get("confidence"),
    )
    db.add(submission)
    db.commit()
    db.refresh(submission)

    return SubmissionResponse(
        id=submission.id,
        assignment_id=submission.assignment_id,
        student_id=submission.student_id,
        input_type=submission.input_type,
        original_filename=submission.original_filename,
        content=submission.content,
        submitted_at=submission.submitted_at,
        ocr_confidence=ocr_res["confidence"],
        extraction_status=ocr_res["status"],
        warnings=ocr_res["warnings"]
    )

@router.post("/audio", response_model=SubmissionResponse)
async def submit_audio(
    assignment_id: str = Form(...),
    student_id: str = Form("STUDENT_001"),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    from app.api.auth_routes import require_plan_feature
    require_plan_feature(current_user, "multimodal_av")
    assignment = db.query(Assignment).filter(Assignment.id == assignment_id).first()
    if current_user.role == "STUDENT" and assignment and not assignment.is_published:
        raise HTTPException(404, "Assignment not found")
    if assignment and current_user.role in ("STAFF", "INSTRUCTOR") and assignment.created_by != current_user.id:
        raise HTTPException(403, "Assignment belongs to another instructor")
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found")

    if not file.filename or not file.filename.lower().endswith(SUPPORTED_AUDIO_EXTENSIONS):
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported audio format. Supported formats: {', '.join(SUPPORTED_AUDIO_EXTENSIONS)}"
        )

    audio_bytes = await read_upload(file)
    if len(audio_bytes) == 0:
        raise HTTPException(status_code=400, detail="Uploaded audio file is empty")

    try:
        res = AudioService.transcribe_audio_bytes(audio_bytes, filename=file.filename)
    except AudioTranscriptionException as e:
        raise HTTPException(status_code=400, detail=str(e))

    if res["status"] == "EMPTY" or not res["text"]:
        raise HTTPException(
            status_code=400,
            detail=res["warnings"][0] if res["warnings"] else "No speech detected in audio."
        )

    submission = Submission(
        assignment_id=assignment_id,
        student_id=current_user.id if current_user.role == "STUDENT" else student_id,
        input_type="AUDIO",
        original_filename=file.filename,
        content=res["text"],
        ocr_confidence=res.get("confidence"),
    )
    db.add(submission)
    db.commit()
    db.refresh(submission)

    return SubmissionResponse(
        id=submission.id,
        assignment_id=submission.assignment_id,
        student_id=submission.student_id,
        input_type=submission.input_type,
        original_filename=submission.original_filename,
        content=submission.content,
        submitted_at=submission.submitted_at,
        ocr_confidence=res["confidence"],
        extraction_status=res["status"],
        warnings=res["warnings"],
        language=res.get("language"),
        segments=res.get("segments", [])
    )

@router.post("/video", response_model=SubmissionResponse)
async def submit_video(
    assignment_id: str = Form(...),
    student_id: str = Form("STUDENT_001"),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    from app.api.auth_routes import require_plan_feature
    require_plan_feature(current_user, "multimodal_av")
    assignment = db.query(Assignment).filter(Assignment.id == assignment_id).first()
    if current_user.role == "STUDENT" and assignment and not assignment.is_published:
        raise HTTPException(404, "Assignment not found")
    if assignment and current_user.role in ("STAFF", "INSTRUCTOR") and assignment.created_by != current_user.id:
        raise HTTPException(403, "Assignment belongs to another instructor")
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found")

    if not file.filename or not file.filename.lower().endswith(SUPPORTED_VIDEO_EXTENSIONS):
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported video format. Supported formats: {', '.join(SUPPORTED_VIDEO_EXTENSIONS)}"
        )

    video_bytes = await read_upload(file)
    if len(video_bytes) == 0:
        raise HTTPException(status_code=400, detail="Uploaded video file is empty")

    try:
        res = VideoService.extract_and_transcribe_video(video_bytes, filename=file.filename)
    except VideoProcessingException as e:
        raise HTTPException(status_code=400, detail=str(e))

    if res["status"] == "EMPTY" or not res["text"]:
        raise HTTPException(
            status_code=400,
            detail=res["warnings"][0] if res["warnings"] else "No speech detected in video."
        )

    submission = Submission(
        assignment_id=assignment_id,
        student_id=current_user.id if current_user.role == "STUDENT" else student_id,
        input_type="VIDEO",
        original_filename=file.filename,
        content=res["text"],
        ocr_confidence=res.get("confidence"),
    )
    db.add(submission)
    db.commit()
    db.refresh(submission)

    return SubmissionResponse(
        id=submission.id,
        assignment_id=submission.assignment_id,
        student_id=submission.student_id,
        input_type=submission.input_type,
        original_filename=submission.original_filename,
        content=submission.content,
        submitted_at=submission.submitted_at,
        ocr_confidence=res["confidence"],
        extraction_status=res["status"],
        warnings=res["warnings"],
        language=res.get("language"),
        segments=res.get("segments", [])
    )

@router.post("/ocr/preview")
async def preview_ocr(
    file: UploadFile = File(...),
    handwritten: bool = Form(False)
):
    """
    Unified multi-modal preview endpoint: extracts text from an uploaded image,
    PDF, audio, or video file without creating a submission, allowing students
    to review and correct extracted text/transcript before submitting.
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="Filename is required")

    file_bytes = await read_upload(file)
    import hashlib
    sha256 = hashlib.sha256(file_bytes).hexdigest()[:16]
    from app.core.logging_config import logger
    logger.info(
        f"OCR preview request: filename={file.filename!r}, size={len(file_bytes)}, "
        f"sha256={sha256}, handwritten={handwritten}"
    )
    try:
        res = IngestionService.ingest(
            filename=file.filename,
            file_bytes=file_bytes,
            handwritten=handwritten
        )
    except IngestionException as e:
        raise HTTPException(status_code=400, detail=str(e))

    res["status"] = res["extraction_status"]
    return res

from typing import List, Optional
from app.models.db_models import User

@router.get("", response_model=List[SubmissionResponse])
def list_submissions(
    assignment_id: Optional[str] = None,
    student_id: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(Submission)
    if current_user.role == "STUDENT":
        query = query.filter(Submission.student_id == current_user.id)
    elif current_user.role in ("STAFF", "INSTRUCTOR"):
        owned_asm_ids = [
            a.id for a in db.query(Assignment).all()
            if a.created_by in (current_user.id, current_user.email, None)
        ]
        if not owned_asm_ids:
            return []
        query = query.filter(Submission.assignment_id.in_(owned_asm_ids))
    elif current_user.role == "ORG_ADMIN":
        from app.api.auth_routes import get_org_user_ids
        org_uids = get_org_user_ids(db, current_user)
        org_asm_ids = [a.id for a in db.query(Assignment).all() if a.created_by in org_uids]
        if not org_asm_ids:
            return []
        query = query.filter(Submission.assignment_id.in_(org_asm_ids))

    if assignment_id:
        query = query.filter(Submission.assignment_id == assignment_id)
    if student_id and current_user.role != "STUDENT":
        query = query.filter(Submission.student_id == student_id)
    return query.order_by(Submission.submitted_at.desc()).all()
