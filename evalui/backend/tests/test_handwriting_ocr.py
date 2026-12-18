from tests.auth_test_helpers import get_auth_headers
import io
from unittest.mock import patch

import fitz
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app.main import app
from app.services.handwriting_ocr_service import HandwritingOCRService

client = TestClient(app)


def _make_handwritten_sample_bytes() -> bytes:
    img = Image.new("RGB", (500, 200), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.line([(30, 50), (420, 55)], fill=(20, 20, 20), width=4)
    draw.line([(30, 120), (380, 125)], fill=(20, 20, 20), width=4)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_handwritten_pdf_bytes() -> bytes:
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_image(fitz.Rect(50, 50, 500, 250), stream=_make_handwritten_sample_bytes())
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _create_assignment() -> str:
    res = client.post(
        headers=get_auth_headers("STAFF"),
        url="/api/v1/assignments",
        json={
            "title": "Handwriting Test",
            "subject": "Networks",
            "question": "Explain TCP handshake.",
            "reference_answer": "TCP uses SYN, SYN-ACK, and ACK.",
            "total_marks": 2.0,
            "rubric_criteria": [
                {
                    "description": "TCP uses SYN, SYN-ACK, and ACK.",
                    "max_marks": 2.0,
                    "keywords": ["SYN", "SYN-ACK", "ACK"]
                }
            ]
        }
    )
    assert res.status_code == 200
    return res.json()["id"]


def test_handwritten_line_segmentation_returns_crops():
    img_bytes = _make_handwritten_sample_bytes()
    crops = HandwritingOCRService.segment_handwritten_lines(img_bytes)
    assert len(crops) >= 1
    assert all(isinstance(c, Image.Image) for c in crops)


def test_handwritten_image_submission_success():
    assignment_id = _create_assignment()
    img_bytes = _make_handwritten_sample_bytes()

    with patch.object(
        HandwritingOCRService,
        "recognize_handwriting_bytes",
        return_value={
            "text": "TCP uses SYN, SYN-ACK, and ACK.",
            "confidence": 84.5,
            "status": "SUCCESS",
            "warnings": []
        }
    ):
        res = client.post(
        headers=get_auth_headers("STAFF"),
            url="/api/v1/submissions/image",
            data={"assignment_id": assignment_id, "student_id": "STU_HW_1", "handwritten": "true"},
            files={"file": ("handwritten.png", img_bytes, "image/png")}
        )

    assert res.status_code == 200
    body = res.json()
    assert body["input_type"] == "HANDWRITTEN_IMAGE"
    assert body["extraction_status"] == "SUCCESS"
    assert body["ocr_confidence"] == 84.5


def test_handwritten_low_confidence_flagged():
    assignment_id = _create_assignment()
    img_bytes = _make_handwritten_sample_bytes()

    with patch.object(
        HandwritingOCRService,
        "recognize_handwriting_bytes",
        return_value={
            "text": "TCP SYN",
            "confidence": 32.0,
            "status": "LOW_CONFIDENCE",
            "warnings": ["Low handwriting recognition confidence (32.0%). Please review and correct the extracted text before evaluation."]
        }
    ):
        res = client.post(
        headers=get_auth_headers("STAFF"),
            url="/api/v1/submissions/image",
            data={"assignment_id": assignment_id, "student_id": "STU_HW_2", "handwritten": "true"},
            files={"file": ("messy.png", img_bytes, "image/png")}
        )

    assert res.status_code == 200
    body = res.json()
    assert body["extraction_status"] == "LOW_CONFIDENCE"
    assert len(body["warnings"]) == 1


def test_handwritten_scanned_pdf_submission():
    assignment_id = _create_assignment()
    pdf_bytes = _make_handwritten_pdf_bytes()

    with patch.object(
        HandwritingOCRService,
        "recognize_handwriting_bytes",
        return_value={
            "text": "Client sends SYN packet.",
            "confidence": 78.0,
            "status": "SUCCESS",
            "warnings": []
        }
    ):
        res = client.post(
        headers=get_auth_headers("STAFF"),
            url="/api/v1/submissions/pdf",
            data={"assignment_id": assignment_id, "student_id": "STU_HW_PDF", "handwritten": "true"},
            files={"file": ("hw_scanned.pdf", pdf_bytes, "application/pdf")}
        )

    assert res.status_code == 200
    body = res.json()
    assert body["input_type"] == "HANDWRITTEN_PDF"
    assert "Client sends SYN" in body["content"]


def test_handwritten_empty_image_rejected():
    assignment_id = _create_assignment()
    res = client.post(
        headers=get_auth_headers("STAFF"),
        url="/api/v1/submissions/image",
        data={"assignment_id": assignment_id, "student_id": "STU_HW_EMPTY", "handwritten": "true"},
        files={"file": ("empty.png", b"", "image/png")}
    )
    assert res.status_code == 400
