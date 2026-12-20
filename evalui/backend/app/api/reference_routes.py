from app.api.uploads import read_upload
import hashlib
from typing import List

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.security import require_roles
from app.database.database import get_db
from app.models.db_models import ReferenceDocument, User
from app.services.rag_service import RAGService

router = APIRouter(prefix="/references", tags=["Reference Library"])
_rag_service = RAGService()

FACULTY_ADMIN_ROLES = ("PLATFORM_ADMIN", "ORG_ADMIN", "STAFF", "INSTRUCTOR")


@router.post("/upload")
async def upload_reference_pdf(
    subject: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*FACULTY_ADMIN_ROLES)),
):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")
    from app.api.auth_routes import require_plan_feature
    require_plan_feature(current_user, "rag_ps2")

    pdf_bytes = await read_upload(file)
    if not pdf_bytes:
        raise HTTPException(status_code=400, detail="Uploaded PDF file is empty.")

    file_hash = hashlib.sha256(pdf_bytes).hexdigest()
    duplicate = (
        db.query(ReferenceDocument)
        .filter(
            ReferenceDocument.faculty_id == current_user.id,
            ReferenceDocument.file_hash == file_hash,
        )
        .first()
    )
    if duplicate:
        raise HTTPException(
            status_code=409,
            detail=f"Duplicate document: '{duplicate.filename}' is already in your Reference Library.",
        )

    doc_record = ReferenceDocument(
        faculty_id=current_user.id,
        filename=file.filename,
        subject=subject.strip() or "General",
        file_hash=file_hash,
        status="PROCESSING",
    )
    db.add(doc_record)
    db.commit()
    db.refresh(doc_record)

    try:
        chunk_count = _rag_service.index_pdf_document(db, doc_record, pdf_bytes)
        return {
            "id": doc_record.id,
            "filename": doc_record.filename,
            "subject": doc_record.subject,
            "status": doc_record.status,
            "page_count": doc_record.page_count,
            "chunk_count": chunk_count,
            "created_at": doc_record.created_at,
        }
    except Exception as exc:
        doc_record.status = "FAILED"
        doc_record.error_message = str(exc)
        db.commit()
        raise HTTPException(status_code=400, detail=f"Failed to process PDF: {exc}") from exc


@router.get("")
def list_reference_documents(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*FACULTY_ADMIN_ROLES)),
):
    query = db.query(ReferenceDocument)
    if current_user.role in ("STAFF", "INSTRUCTOR"):
        query = query.filter(ReferenceDocument.faculty_id == current_user.id)
    docs = query.order_by(ReferenceDocument.created_at.desc()).all()
    return [
        {
            "id": d.id,
            "filename": d.filename,
            "subject": d.subject,
            "status": d.status,
            "error_message": d.error_message,
            "page_count": d.page_count,
            "created_at": d.created_at,
        }
        for d in docs
    ]


@router.delete("/{doc_id}")
def delete_reference_document(
    doc_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*FACULTY_ADMIN_ROLES)),
):
    doc = db.query(ReferenceDocument).filter(ReferenceDocument.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Reference document not found.")
    if current_user.role in ("STAFF", "INSTRUCTOR") and doc.faculty_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to delete this document.")

    db.delete(doc)
    db.commit()
    return {"status": "ok", "deleted_id": doc_id}
