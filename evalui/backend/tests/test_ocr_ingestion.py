from tests.auth_test_helpers import get_auth_headers
import io
from unittest.mock import patch

import fitz  # PyMuPDF
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app.main import app
from app.services.parser_service import ImageParserException, ParserService

client = TestClient(app)


def _make_png_bytes(text_hint: bool = True, size=(400, 120)) -> bytes:
    img = Image.new("RGB", size, color=(255, 255, 255))
    if text_hint:
        draw = ImageDraw.Draw(img)
        draw.rectangle([20, 30, 380, 90], outline=(0, 0, 0), width=3)
        draw.text((40, 50), "TCP three-way handshake uses SYN, SYN-ACK, and ACK.", fill=(0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_scanned_pdf_bytes(num_pages: int = 1) -> bytes:
    """Create a PDF containing only embedded images (no selectable text)."""
    doc = fitz.open()
    img_bytes = _make_png_bytes(text_hint=True)
    for _ in range(num_pages):
        page = doc.new_page(width=595, height=842)
        page.insert_image(fitz.Rect(50, 50, 500, 200), stream=img_bytes)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _create_test_assignment() -> str:
    res = client.post(
        headers=get_auth_headers("STAFF"),
        url="/api/v1/assignments",
        json={
            "title": "OCR Test Assignment",
            "subject": "Computer Networks",
            "question": "Explain TCP three-way handshake.",
            "reference_answer": "TCP uses SYN, SYN-ACK, and ACK.",
            "total_marks": 2.0,
            "rubric_criteria": [
                {
                    "description": "Client sends SYN, server responds with SYN-ACK, client sends ACK.",
                    "max_marks": 2.0,
                    "keywords": ["SYN", "SYN-ACK", "ACK"]
                }
            ]
        }
    )
    assert res.status_code == 200
    return res.json()["id"]


def test_clear_printed_image_ocr():
    assignment_id = _create_test_assignment()
    img_bytes = _make_png_bytes(text_hint=True)

    with patch("app.services.parser_service.pytesseract.image_to_data") as mock_data, \
         patch("app.services.parser_service.pytesseract.image_to_string") as mock_str:
        mock_data.return_value = {"conf": ["95", "92", "94"]}
        mock_str.return_value = "TCP three-way handshake\nuses SYN, SYN-ACK, and ACK."

        res = client.post(
        headers=get_auth_headers("STAFF"),
            url="/api/v1/submissions/image",
            data={"assignment_id": assignment_id, "student_id": "STU_OCR_1"},
            files={"file": ("answer.png", img_bytes, "image/png")}
        )

    assert res.status_code == 200
    body = res.json()
    assert body["input_type"] == "IMAGE"
    assert "TCP three-way handshake" in body["content"]
    assert body["ocr_confidence"] > 90.0
    assert body["extraction_status"] == "SUCCESS"
    assert body["warnings"] == []


def test_blurry_image_low_confidence_warning():
    assignment_id = _create_test_assignment()
    img_bytes = _make_png_bytes(text_hint=True)

    with patch("app.services.parser_service.pytesseract.image_to_data") as mock_data, \
         patch("app.services.parser_service.pytesseract.image_to_string") as mock_str:
        mock_data.return_value = {"conf": ["28", "35", "31"]}
        mock_str.return_value = "TCP handshake SYN"

        res = client.post(
        headers=get_auth_headers("STAFF"),
            url="/api/v1/submissions/image",
            data={"assignment_id": assignment_id, "student_id": "STU_OCR_2"},
            files={"file": ("blurry.jpg", img_bytes, "image/jpeg")}
        )

    assert res.status_code == 200
    body = res.json()
    assert body["extraction_status"] == "LOW_CONFIDENCE"
    assert body["ocr_confidence"] < 50.0
    assert len(body["warnings"]) >= 1
    assert "Low OCR confidence" in body["warnings"][0]


def test_scanned_pdf_ocr_fallback():
    assignment_id = _create_test_assignment()
    pdf_bytes = _make_scanned_pdf_bytes(num_pages=1)

    with patch("app.services.parser_service.pytesseract.image_to_data") as mock_data, \
         patch("app.services.parser_service.pytesseract.image_to_string") as mock_str:
        mock_data.return_value = {"conf": ["88", "90"]}
        mock_str.return_value = "Client sends SYN and receives SYN-ACK."

        res = client.post(
        headers=get_auth_headers("STAFF"),
            url="/api/v1/submissions/pdf",
            data={"assignment_id": assignment_id, "student_id": "STU_PDF_1"},
            files={"file": ("scanned.pdf", pdf_bytes, "application/pdf")}
        )

    assert res.status_code == 200
    body = res.json()
    assert body["input_type"] == "SCANNED_PDF"
    assert "Client sends SYN" in body["content"]
    assert body["extraction_status"] == "SUCCESS"


def test_multipage_scanned_pdf_preserves_page_order():
    pdf_bytes = _make_scanned_pdf_bytes(num_pages=2)

    with patch("app.services.parser_service.pytesseract.image_to_data") as mock_data, \
         patch("app.services.parser_service.pytesseract.image_to_string") as mock_str:
        mock_data.return_value = {"conf": ["91", "89"]}
        mock_str.side_effect = ["Page one content.", "Page two content."]

        res = ParserService.extract_pdf_with_ocr_fallback(pdf_bytes)

    assert res["input_type"] == "SCANNED_PDF"
    assert res["status"] == "SUCCESS"
    assert res["text"].index("Page one content.") < res["text"].index("Page two content.")


def test_empty_image_rejected():
    assignment_id = _create_test_assignment()
    res = client.post(
        headers=get_auth_headers("STAFF"),
        url="/api/v1/submissions/image",
        data={"assignment_id": assignment_id, "student_id": "STU_EMPTY"},
        files={"file": ("empty.png", b"", "image/png")}
    )
    assert res.status_code == 400
    assert "empty" in res.json()["detail"].lower()


def test_unsupported_file_rejected():
    assignment_id = _create_test_assignment()
    res = client.post(
        headers=get_auth_headers("STAFF"),
        url="/api/v1/submissions/image",
        data={"assignment_id": assignment_id, "student_id": "STU_BAD_EXT"},
        files={"file": ("notes.txt", b"hello world", "text/plain")}
    )
    assert res.status_code == 400
    assert "unsupported" in res.json()["detail"].lower()


def test_ocr_extraction_failure_handled():
    assignment_id = _create_test_assignment()
    img_bytes = _make_png_bytes(text_hint=True)

    with patch("app.services.parser_service.pytesseract.image_to_data", side_effect=RuntimeError("Tesseract crashed")):
        res = client.post(
        headers=get_auth_headers("STAFF"),
            url="/api/v1/submissions/image",
            data={"assignment_id": assignment_id, "student_id": "STU_FAIL"},
            files={"file": ("broken.png", img_bytes, "image/png")}
        )

    assert res.status_code == 400
    assert "ocr engine failed" in res.json()["detail"].lower()
