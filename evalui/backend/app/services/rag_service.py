from app.core.config import settings
import json
from typing import Any, Dict, List, Optional

import fitz
import numpy as np
from sqlalchemy.orm import Session

from app.models.db_models import ReferenceChunk, ReferenceDocument
from app.services.similarity_engine import SimilarityEngine


class RAGService:
    """
    Lightweight local RAG service for faculty reference PDFs.
    Reuses PyMuPDF and SimilarityEngine (all-MiniLM-L6-v2) without external vector DBs.
    """

    def __init__(self, similarity_engine: Optional[SimilarityEngine] = None):
        self._similarity_engine = similarity_engine

    @property
    def similarity_engine(self) -> SimilarityEngine:
        if self._similarity_engine is None:
            self._similarity_engine = SimilarityEngine()
        return self._similarity_engine

    @staticmethod
    def extract_pages_from_pdf(pdf_bytes: bytes) -> List[Dict[str, Any]]:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        pages: List[Dict[str, Any]] = []
        try:
            if len(doc) > settings.MAX_PDF_PAGES:
                raise ValueError("Reference PDF exceeds page limit")
            for idx, page in enumerate(doc):
                text = page.get_text("text").strip()
                if len(text) < 20:
                    # OCR fallback for scanned pages
                    try:
                        import pytesseract
                        from PIL import Image
                        import io

                        pix = page.get_pixmap(dpi=200)
                        img = Image.open(io.BytesIO(pix.tobytes("png")))
                        ocr_text = pytesseract.image_to_string(img, timeout=30).strip()
                        if ocr_text:
                            text = ocr_text
                    except Exception:
                        pass
                if text:
                    pages.append({"page_number": idx + 1, "text": text})
        finally:
            doc.close()
        return pages

    @staticmethod
    def chunk_text(text: str, chunk_words: int = 180, overlap_words: int = 30) -> List[str]:
        words = text.split()
        if not words:
            return []
        if len(words) <= chunk_words:
            return [" ".join(words)]
        chunks: List[str] = []
        step = max(1, chunk_words - overlap_words)
        for start in range(0, len(words), step):
            segment = words[start : start + chunk_words]
            if segment:
                chunks.append(" ".join(segment))
            if start + chunk_words >= len(words):
                break
        return chunks

    def index_pdf_document(
        self,
        db: Session,
        doc_record: ReferenceDocument,
        pdf_bytes: bytes,
    ) -> int:
        pages = self.extract_pages_from_pdf(pdf_bytes)
        if not pages:
            raise ValueError("No readable text could be extracted from the PDF.")

        chunk_records: List[Dict[str, Any]] = []
        for p in pages:
            for c_idx, c_text in enumerate(self.chunk_text(p["text"])):
                chunk_records.append(
                    {
                        "page_number": p["page_number"],
                        "chunk_index": c_idx,
                        "content": c_text,
                    }
                )

        texts = [c["content"] for c in chunk_records]
        embeddings = self.similarity_engine.encode_sentences(texts)

        for idx, c in enumerate(chunk_records):
            emb_list = embeddings[idx].tolist() if hasattr(embeddings[idx], "tolist") else list(embeddings[idx])
            db_chunk = ReferenceChunk(
                document_id=doc_record.id,
                faculty_id=doc_record.faculty_id,
                page_number=c["page_number"],
                chunk_index=c["chunk_index"],
                content=c["content"],
                embedding_json=json.dumps(emb_list),
            )
            db.add(db_chunk)

        doc_record.page_count = len(pages)
        doc_record.status = "READY"
        db.commit()
        return len(chunk_records)

    def retrieve_relevant_chunks(
        self,
        db: Session,
        faculty_id: str,
        query_text: str,
        top_k: int = 5,
        min_score: float = 0.25,
    ) -> List[Dict[str, Any]]:
        raw_chunks = (
            db.query(ReferenceChunk)
            .filter(ReferenceChunk.faculty_id == faculty_id)
            .all()
        )
        doc_ids = list({c.document_id for c in raw_chunks})
        docs = db.query(ReferenceDocument).filter(ReferenceDocument.id.in_(doc_ids)).all() if doc_ids else []
        doc_names = {d.id: d.filename for d in docs}
        chunks = [(c, doc_names.get(c.document_id, str())) for c in raw_chunks]
        if not chunks:
            return []

        q_emb = self.similarity_engine.encode_sentences([query_text])[0]
        q_norm = np.linalg.norm(q_emb)
        if q_norm == 0:
            return []

        q_words = {w.lower().strip(".,:;()[]{}") for w in query_text.split() if len(w.strip(".,:;()[]{}")) >= 4}

        scored: List[Dict[str, Any]] = []
        for chunk, filename in chunks:
            if not chunk.embedding_json:
                continue
            c_emb = np.array(json.loads(chunk.embedding_json), dtype=np.float32)
            c_norm = np.linalg.norm(c_emb)
            if c_norm == 0:
                continue
            sim = float(np.dot(q_emb, c_emb) / (q_norm * c_norm))
            c_lower = chunk.content.lower()
            kw_overlap = (sum(1 for w in q_words if w in c_lower) / len(q_words)) if q_words else 0.0
            hybrid_score = 0.75 * sim + 0.25 * kw_overlap
            if sim >= min_score or kw_overlap >= 0.40:
                scored.append(
                    {
                        "chunk_id": chunk.id,
                        "document_id": chunk.document_id,
                        "document_name": filename,
                        "page_number": chunk.page_number,
                        "content": chunk.content,
                        "score": round(hybrid_score, 4),
                    }
                )

        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:top_k]
