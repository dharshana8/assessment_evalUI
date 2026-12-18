import os
import time
from typing import Any, Dict, Optional

from app.services.audio_service import AudioService, AudioTranscriptionException, SUPPORTED_AUDIO_EXTENSIONS
from app.services.handwriting_ocr_service import HandwritingOCRService, HandwritingOCRException
from app.services.parser_service import ImageParserException, PDFParserException, ParserService
from app.services.video_service import SUPPORTED_VIDEO_EXTENSIONS, VideoProcessingException, VideoService

SUPPORTED_IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif", ".webp")


class IngestionException(Exception):
    pass


class IngestionService:
    """
    Unified multi-modal ingestion orchestrator.
    Validates input, detects format, delegates to modular extractors,
    and returns a common normalized payload for EvaluationEngine.
    """

    @staticmethod
    def detect_format(filename: Optional[str], text: Optional[str], handwritten: bool = False) -> str:
        if text is not None and not filename:
            return "TEXT"
        if not filename:
            raise IngestionException("Either text content or a file must be provided.")

        fname = filename.lower()
        if fname.endswith(".pdf"):
            return "HANDWRITTEN_PDF" if handwritten else "PDF"
        if fname.endswith(SUPPORTED_IMAGE_EXTENSIONS):
            return "HANDWRITTEN_IMAGE" if handwritten else "IMAGE"
        if fname.endswith(SUPPORTED_AUDIO_EXTENSIONS):
            return "AUDIO"
        if fname.endswith(SUPPORTED_VIDEO_EXTENSIONS):
            return "VIDEO"

        raise IngestionException(
            f"Unsupported file format '{os.path.splitext(fname)[1]}'. "
            f"Supported: .pdf, {', '.join(SUPPORTED_IMAGE_EXTENSIONS)}, "
            f"{', '.join(SUPPORTED_AUDIO_EXTENSIONS)}, {', '.join(SUPPORTED_VIDEO_EXTENSIONS)}"
        )

    @staticmethod
    def ingest(
        filename: Optional[str] = None,
        file_bytes: Optional[bytes] = None,
        text: Optional[str] = None,
        handwritten: bool = False
    ) -> Dict[str, Any]:
        start_time = time.time()
        fmt = IngestionService.detect_format(filename=filename, text=text, handwritten=handwritten)

        if fmt == "TEXT":
            cleaned = (text or "").strip()
            if not cleaned:
                raise IngestionException("Text submission cannot be empty.")
            return {
                "text": cleaned,
                "input_type": "TEXT",
                "extraction_method": "direct_text",
                "extraction_status": "SUCCESS",
                "confidence": 100.0,
                "warnings": [],
                "language": None,
                "segments": [],
                "processing_time": round(time.time() - start_time, 4)
            }

        if not file_bytes:
            raise IngestionException("Uploaded file is empty.")

        try:
            if fmt in ("PDF", "HANDWRITTEN_PDF"):
                res = ParserService.extract_pdf_with_ocr_fallback(file_bytes, handwritten=handwritten)
                method = "pymupdf_digital" if not res.get("is_scanned") else ("tesseract_handwritten" if handwritten else "tesseract_ocr")
            elif fmt == "HANDWRITTEN_IMAGE":
                res = HandwritingOCRService.recognize_handwriting_bytes(file_bytes)
                res["input_type"] = "HANDWRITTEN_IMAGE"
                method = "tesseract_handwritten"
            elif fmt == "IMAGE":
                res = ParserService.extract_text_from_image_bytes(file_bytes)
                res["input_type"] = "IMAGE"
                method = "tesseract_ocr"
            elif fmt == "AUDIO":
                res = AudioService.transcribe_audio_bytes(file_bytes, filename=filename or "audio.wav")
                res["input_type"] = "AUDIO"
                method = "faster_whisper_int8"
            elif fmt == "VIDEO":
                res = VideoService.extract_and_transcribe_video(file_bytes, filename=filename or "video.mp4")
                res["input_type"] = "VIDEO"
                method = "ffmpeg_faster_whisper_int8"
            else:
                raise IngestionException(f"Unsupported format: {fmt}")
        except (PDFParserException, ImageParserException, HandwritingOCRException, AudioTranscriptionException, VideoProcessingException) as e:
            raise IngestionException(str(e))

        if res.get("status") == "EMPTY" or not (res.get("text") or "").strip():
            warnings = res.get("warnings") or []
            raise IngestionException(warnings[0] if warnings else "No readable text or speech could be extracted.")

        return {
            "text": res["text"],
            "input_type": res.get("input_type", fmt),
            "extraction_method": method,
            "extraction_status": res.get("status", "SUCCESS"),
            "confidence": res.get("confidence", 100.0),
            "warnings": res.get("warnings", []),
            "language": res.get("language"),
            "segments": res.get("segments", []),
            "processing_time": round(time.time() - start_time, 4)
        }
