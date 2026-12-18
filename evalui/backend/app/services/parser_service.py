from app.core.config import settings
import io
import os
import re
import shutil
from typing import Any, Dict, List, Optional, Tuple

import cv2
import fitz  # PyMuPDF
import numpy as np
import pytesseract
from PIL import Image


class PDFParserException(Exception):
    pass


class ImageParserException(Exception):
    pass


def _resolve_tesseract_cmd() -> Optional[str]:
    """Resolve Tesseract executable path from env, PATH, or standard Windows install locations."""
    env_cmd = os.getenv("TESSERACT_CMD")
    if env_cmd and os.path.exists(env_cmd):
        return env_cmd

    which_cmd = shutil.which("tesseract")
    if which_cmd:
        return which_cmd

    for candidate in (
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Tesseract-OCR\tesseract.exe"),
    ):
        if candidate and os.path.exists(candidate):
            return candidate
    return None


_resolved_tesseract = _resolve_tesseract_cmd()
if _resolved_tesseract:
    pytesseract.pytesseract.tesseract_cmd = _resolved_tesseract


class ParserService:
    LOW_CONFIDENCE_THRESHOLD = 50.0
    MIN_DIGITAL_PDF_CHARS = 15

    @staticmethod
    def check_tesseract_available() -> Dict[str, Any]:
        """Verify Tesseract OCR executable availability for startup health checks."""
        cmd = _resolve_tesseract_cmd()
        if not cmd:
            return {
                "available": False,
                "path": None,
                "version": None,
                "error": (
                    "Tesseract OCR is not installed or not found. "
                    "Install Tesseract OCR to 'C:\\Program Files\\Tesseract-OCR\\tesseract.exe' "
                    "or set TESSERACT_CMD."
                ),
            }
        pytesseract.pytesseract.tesseract_cmd = cmd
        try:
            ver = str(pytesseract.get_tesseract_version())
            return {"available": True, "path": cmd, "version": ver, "error": None}
        except Exception as e:
            return {"available": False, "path": cmd, "version": None, "error": str(e)}

    @staticmethod
    def normalize_text(text: str) -> str:
        """Clean and normalize extracted text whitespace and formatting artifacts."""
        if not text:
            return ""
        cleaned = re.sub(r'\r\n|\r|\n', ' ', text)
        cleaned = re.sub(r'\s+', ' ', cleaned)
        return cleaned.strip()

    @staticmethod
    def normalize_ocr_text(text: str) -> str:
        """
        Normalize OCR-extracted text while preserving paragraph and line ordering.
        """
        if not text:
            return ""
        lines = [re.sub(r'[ \t]+', ' ', line).strip() for line in text.splitlines()]
        # Collapse consecutive blank lines into a single blank line
        normalized_lines: List[str] = []
        prev_blank = False
        for line in lines:
            if not line:
                if not prev_blank and normalized_lines:
                    normalized_lines.append("")
                prev_blank = True
            else:
                normalized_lines.append(line)
                prev_blank = False
        return "\n".join(normalized_lines).strip()

    @staticmethod
    def preprocess_image_for_ocr(image_bytes: bytes) -> np.ndarray:
        """
        Preprocess an image using OpenCV for optimal Tesseract OCR:
        1. Decode image bytes
        2. Grayscale conversion
        3. Noise removal
        4. Adaptive / Otsu thresholding
        5. Deskewing
        """
        if not image_bytes:
            raise ImageParserException("Uploaded image file is empty.")

        np_arr = np.frombuffer(image_bytes, np.uint8)
        img = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
        if img is None:
            try:
                pil_img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
                img = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)
            except Exception as e:
                raise ImageParserException(f"Unable to decode image: {str(e)}")

        # 1. Grayscale conversion
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

        # 2. Noise removal
        denoised = cv2.medianBlur(gray, 3)

        # 3. Thresholding (Otsu's binarization)
        _, thresh = cv2.threshold(denoised, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

        # 4. Deskewing
        coords = np.column_stack(np.where(thresh < 255))
        if len(coords) > 20:
            angle = cv2.minAreaRect(coords)[-1]
            if angle < -45:
                angle = -(90 + angle)
            else:
                angle = -angle

            if 0.5 < abs(angle) < 15.0:
                (h, w) = thresh.shape[:2]
                center = (w // 2, h // 2)
                M = cv2.getRotationMatrix2D(center, angle, 1.0)
                thresh = cv2.warpAffine(
                    thresh, M, (w, h),
                    flags=cv2.INTER_CUBIC,
                    borderMode=cv2.BORDER_REPLICATE
                )

        return thresh

    @staticmethod
    def extract_text_from_image_bytes(image_bytes: bytes) -> Dict[str, Any]:
        """
        Run OpenCV preprocessing + Tesseract OCR on image bytes.
        Returns dict with text, confidence, status, and warnings.
        """
        processed = ParserService.preprocess_image_for_ocr(image_bytes)
        warnings: List[str] = []

        try:
            ocr_data = pytesseract.image_to_data(
                processed,
                output_type=pytesseract.Output.DICT,
                config="--psm 6"
            )
            raw_text = pytesseract.image_to_string(processed, config="--psm 6")
        except Exception as e:
            raise ImageParserException(f"OCR engine failed: {str(e)}")

        confidences = []
        for conf in ocr_data.get("conf", []):
            try:
                c_val = float(conf)
                if c_val >= 0:
                    confidences.append(c_val)
            except (ValueError, TypeError):
                continue

        avg_conf = round(sum(confidences) / len(confidences), 2) if confidences else 0.0
        normalized_text = ParserService.normalize_ocr_text(raw_text)

        if not normalized_text:
            return {
                "text": "",
                "confidence": 0.0,
                "status": "EMPTY",
                "warnings": ["No readable text could be extracted from the image."]
            }

        status = "SUCCESS"
        if avg_conf < ParserService.LOW_CONFIDENCE_THRESHOLD:
            status = "LOW_CONFIDENCE"
            warnings.append(
                f"Low OCR confidence ({avg_conf:.1f}%). Please review and correct the extracted text before submitting."
            )

        return {
            "text": normalized_text,
            "confidence": avg_conf,
            "status": status,
            "warnings": warnings
        }

    @staticmethod
    def extract_text_from_pdf_bytes(pdf_bytes: bytes) -> Tuple[str, bool]:
        """
        Extract text from PDF file bytes using PyMuPDF.
        Returns (extracted_text, is_scanned_or_empty).
        """
        try:
            doc = fitz.open(stream=pdf_bytes, filetype="pdf")
            extracted_pages = []
            MAX_PAGES = settings.MAX_PDF_PAGES
            if len(doc) > MAX_PAGES:
                doc.close()
                raise PDFParserException("PDF exceeds page limit")
            for i, page in enumerate(doc):
                if i >= MAX_PAGES:
                    break
                text = page.get_text()
                if text:
                    extracted_pages.append(text)
            doc.close()

            raw_text = "\n".join(extracted_pages)
            normalized = ParserService.normalize_text(raw_text)

            is_scanned_or_empty = len(normalized.strip()) < ParserService.MIN_DIGITAL_PDF_CHARS
            return normalized, is_scanned_or_empty

        except Exception as e:
            raise PDFParserException(f"Failed to parse PDF document: {str(e)}")

    @staticmethod
    def extract_pdf_with_ocr_fallback(pdf_bytes: bytes, handwritten: bool = False) -> Dict[str, Any]:
        """
        Attempt digital PDF text extraction first; if empty/insufficient,
        render pages to images and run either Tesseract OCR (printed) or
        Tesseract (handwritten) page by page in order.
        """
        digital_text, is_scanned = ParserService.extract_text_from_pdf_bytes(pdf_bytes)
        if not is_scanned:
            return {
                "text": digital_text,
                "input_type": "PDF",
                "is_scanned": False,
                "confidence": 100.0,
                "status": "SUCCESS",
                "warnings": []
            }

        # Scanned PDF fallback: render pages to images and run OCR
        try:
            from app.services.handwriting_ocr_service import HandwritingOCRService, HandwritingOCRException

            doc = fitz.open(stream=pdf_bytes, filetype="pdf")
            page_texts: List[str] = []
            page_confidences: List[float] = []
            engine_label = "Tesseract handwriting recognition" if handwritten else "local Tesseract OCR"
            warnings: List[str] = [f"Scanned PDF detected; applied {engine_label}."]
            MAX_OCR_PAGES = 50

            for i, page in enumerate(doc):
                if i >= MAX_OCR_PAGES:
                    warnings.append(f"OCR truncated at {MAX_OCR_PAGES} pages for memory safety.")
                    break
                pix = page.get_pixmap(dpi=200)
                img_bytes = pix.tobytes("png")
                if handwritten:
                    ocr_res = HandwritingOCRService.recognize_handwriting_bytes(img_bytes)
                else:
                    ocr_res = ParserService.extract_text_from_image_bytes(img_bytes)
                if ocr_res["text"]:
                    page_texts.append(ocr_res["text"])
                    page_confidences.append(ocr_res["confidence"])
                if ocr_res["warnings"]:
                    for w in ocr_res["warnings"]:
                        if w not in warnings:
                            warnings.append(f"Page {i + 1}: {w}")

            doc.close()
        except (ImageParserException, HandwritingOCRException) as e:
            raise PDFParserException(f"Scanned PDF OCR failed: {str(e)}")
        except Exception as e:
            raise PDFParserException(f"Failed to process scanned PDF: {str(e)}")

        combined_text = "\n\n".join(page_texts).strip()
        avg_conf = round(sum(page_confidences) / len(page_confidences), 2) if page_confidences else 0.0
        target_input_type = "HANDWRITTEN_PDF" if handwritten else "SCANNED_PDF"

        if not combined_text:
            return {
                "text": "",
                "input_type": target_input_type,
                "is_scanned": True,
                "confidence": 0.0,
                "status": "EMPTY",
                "warnings": ["Scanned PDF contained no readable text."]
            }

        status = "LOW_CONFIDENCE" if avg_conf < ParserService.LOW_CONFIDENCE_THRESHOLD else "SUCCESS"
        return {
            "text": combined_text,
            "input_type": target_input_type,
            "is_scanned": True,
            "confidence": avg_conf,
            "status": status,
            "warnings": warnings
        }
