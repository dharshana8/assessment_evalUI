from unittest.mock import patch

import fitz

from app.services.audio_service import AudioService
from app.services.evaluation_engine import EvaluationEngine
from app.services.handwriting_ocr_service import HandwritingOCRService
from app.services.ingestion_service import IngestionException, IngestionService
from app.services.parser_service import ParserService
from app.services.video_service import VideoService


def _make_digital_pdf() -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "TCP is a connection-oriented protocol that uses SYN, SYN-ACK, and ACK.")
    data = doc.tobytes()
    doc.close()
    return data


def test_unified_ingestion_all_seven_formats_reach_evaluation_engine():
    rubric = [
        {
            "id": "c1",
            "description": "TCP is a connection-oriented protocol.",
            "max_marks": 2.0,
            "keywords": ["connection-oriented", "protocol"]
        }
    ]
    engine = EvaluationEngine()
    sample_answer = "TCP is a connection-oriented protocol that establishes a connection before data transfer."

    # 1. Plain text
    res_text = IngestionService.ingest(text=sample_answer)
    assert res_text["input_type"] == "TEXT"
    assert res_text["extraction_method"] == "direct_text"

    # 2. Digital PDF
    res_pdf = IngestionService.ingest(filename="digital.pdf", file_bytes=_make_digital_pdf())
    assert res_pdf["input_type"] == "PDF"
    assert res_pdf["extraction_method"] == "pymupdf_digital"

    # 3. Scanned PDF
    with patch.object(
        ParserService,
        "extract_pdf_with_ocr_fallback",
        return_value={"text": sample_answer, "input_type": "SCANNED_PDF", "is_scanned": True, "confidence": 89.0, "status": "SUCCESS", "warnings": []}
    ):
        res_scanned = IngestionService.ingest(filename="scanned.pdf", file_bytes=b"%PDF-fake")
    assert res_scanned["input_type"] == "SCANNED_PDF"
    assert res_scanned["extraction_method"] == "tesseract_ocr"

    # 4. Printed image
    with patch.object(
        ParserService,
        "extract_text_from_image_bytes",
        return_value={"text": sample_answer, "confidence": 92.0, "status": "SUCCESS", "warnings": []}
    ):
        res_img = IngestionService.ingest(filename="printed.png", file_bytes=b"fake-png")
    assert res_img["input_type"] == "IMAGE"
    assert res_img["extraction_method"] == "tesseract_ocr"

    # 5. Handwritten image
    with patch.object(
        HandwritingOCRService,
        "recognize_handwriting_bytes",
        return_value={"text": sample_answer, "confidence": 81.0, "status": "SUCCESS", "warnings": []}
    ):
        res_hw = IngestionService.ingest(filename="hw.jpg", file_bytes=b"fake-jpg", handwritten=True)
    assert res_hw["input_type"] == "HANDWRITTEN_IMAGE"
    assert res_hw["extraction_method"] == "tesseract_handwritten"

    # 6. Audio
    with patch.object(
        AudioService,
        "transcribe_audio_bytes",
        return_value={"text": sample_answer, "language": "en", "segments": [{"start": 0.0, "end": 2.0, "text": sample_answer}], "confidence": 90.0, "status": "SUCCESS", "warnings": []}
    ):
        res_aud = IngestionService.ingest(filename="spoken.wav", file_bytes=b"fake-wav")
    assert res_aud["input_type"] == "AUDIO"
    assert res_aud["extraction_method"] == "faster_whisper_int8"
    assert len(res_aud["segments"]) == 1

    # 7. Video
    with patch.object(
        VideoService,
        "extract_and_transcribe_video",
        return_value={"text": sample_answer, "language": "en", "segments": [{"start": 0.0, "end": 2.5, "text": sample_answer}], "confidence": 88.0, "status": "SUCCESS", "warnings": []}
    ):
        res_vid = IngestionService.ingest(filename="video.mp4", file_bytes=b"fake-mp4")
    assert res_vid["input_type"] == "VIDEO"
    assert res_vid["extraction_method"] == "ffmpeg_faster_whisper_int8"

    # Verify all 7 normalized outputs evaluate identically through EvaluationEngine
    for item in [res_text, res_pdf, res_scanned, res_img, res_hw, res_aud, res_vid]:
        eval_out = engine.evaluate_submission(item["text"], rubric)
        assert eval_out["total_score"] == 2.0
        assert eval_out["criteria"][0]["status"] == "ENTAILED"


def test_unified_ingestion_rejects_empty_extraction():
    with patch.object(
        ParserService,
        "extract_text_from_image_bytes",
        return_value={"text": "", "confidence": 0.0, "status": "EMPTY", "warnings": ["No readable text."]}
    ):
        try:
            IngestionService.ingest(filename="blank.png", file_bytes=b"fake-png")
            assert False, "Expected IngestionException"
        except IngestionException as e:
            assert "no readable text" in str(e).lower()
