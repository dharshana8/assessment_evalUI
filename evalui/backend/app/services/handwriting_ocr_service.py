import io
import os
from typing import Any, Dict, List

import cv2
import numpy as np
import torch
from PIL import Image, ImageOps


class HandwritingOCRException(Exception):
    pass


class HandwritingOCRService:
    """
    Dedicated local CPU handwriting OCR service using microsoft/trocr-small-handwritten.
    Uses EXIF orientation correction, ruled-line removal, and horizontal projection
    line segmentation so TrOCR receives clean single-line crops in reading order.
    """

    MODEL_NAME = os.getenv("HANDWRITING_OCR_MODEL", "microsoft/trocr-small-handwritten")
    LOW_CONFIDENCE_THRESHOLD = 50.0
    _processor = None
    _model = None

    @classmethod
    def _load_model(cls):
        if cls._processor is None or cls._model is None:
            from transformers import TrOCRProcessor, VisionEncoderDecoderModel
            cls._processor = TrOCRProcessor.from_pretrained(cls.MODEL_NAME, use_fast=False)
            cls._model = VisionEncoderDecoderModel.from_pretrained(cls.MODEL_NAME)
            cls._model.eval()
        return cls._processor, cls._model

    @staticmethod
    def segment_handwritten_lines(image_bytes: bytes) -> List[Image.Image]:
        """
        Preprocess a handwritten answer sheet (EXIF transpose, contrast enhancement,
        ruled-line suppression) and segment it into top-to-bottom line crops using
        horizontal projection profiles.
        """
        if not image_bytes:
            raise HandwritingOCRException("Uploaded handwritten image is empty.")

        try:
            pil_img = ImageOps.exif_transpose(Image.open(io.BytesIO(image_bytes))).convert("RGB")
            img = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)
        except Exception as e:
            raise HandwritingOCRException(f"Unable to decode handwritten image: {str(e)}")

        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

        # Improve contrast locally without destroying thin strokes
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        enhanced = clahe.apply(gray)

        # Adaptive thresholding (invert so ink is white=255, background=0)
        binary = cv2.adaptiveThreshold(
            enhanced, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 25, 12
        )

        # Suppress long horizontal ruled notebook lines
        h_img, w_img = binary.shape[:2]
        horiz_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (max(40, w_img // 6), 1))
        detected_lines = cv2.morphologyEx(binary, cv2.MORPH_OPEN, horiz_kernel, iterations=1)
        ink_mask = cv2.subtract(binary, detected_lines)

        # Clean small isolated specks
        ink_mask = cv2.medianBlur(ink_mask, 3)

        # Horizontal projection profile with smoothing to find text-line bands
        row_sums = np.sum(ink_mask > 0, axis=1).astype(np.float32)
        smooth_k = np.ones(5, dtype=np.float32) / 5.0
        smoothed = np.convolve(row_sums, smooth_k, mode="same")

        non_zero = smoothed[smoothed > 0]
        median_ink = float(np.median(non_zero)) if len(non_zero) > 0 else 0.0
        row_threshold = max(8.0, median_ink * 0.25)

        in_line = False
        y_start = 0
        raw_bands = []
        for y, val in enumerate(smoothed):
            if val > row_threshold and not in_line:
                in_line = True
                y_start = y
            elif val <= row_threshold and in_line:
                in_line = False
                if y - y_start >= 10:
                    raw_bands.append((y_start, y))
        if in_line and (h_img - y_start) >= 10:
            raw_bands.append((y_start, h_img))

        # Split any abnormally tall band at local projection minima
        line_bands = []
        heights = [b[1] - b[0] for b in raw_bands]
        med_h = float(np.median(heights)) if heights else 30.0
        for y1, y2 in raw_bands:
            if (y2 - y1) > max(45.0, med_h * 1.8):
                sub = smoothed[y1:y2]
                step = max(18, int(med_h))
                split_pts = [y1]
                pos = step
                while pos < len(sub) - 10:
                    win_start = max(0, pos - step // 3)
                    win_end = min(len(sub), pos + step // 3)
                    local_min = win_start + int(np.argmin(sub[win_start:win_end]))
                    split_pts.append(y1 + local_min)
                    pos = local_min + step
                split_pts.append(y2)
                for a, b in zip(split_pts[:-1], split_pts[1:]):
                    if b - a >= 10:
                        line_bands.append((a, b))
            else:
                line_bands.append((y1, y2))

        if not line_bands:
            return [pil_img]

        crops: List[Image.Image] = []
        for y1, y2 in line_bands:
            pad_y = 6
            cy1 = max(0, y1 - pad_y)
            cy2 = min(h_img, y2 + pad_y)
            band_mask = ink_mask[cy1:cy2, :]
            xs = np.where(np.sum(band_mask > 0, axis=0) > 0)[0]
            if len(xs) == 0:
                continue
            cx1 = max(0, int(xs[0]) - 8)
            cx2 = min(w_img, int(xs[-1]) + 8)
            if (cx2 - cx1) < 15 or (cy2 - cy1) < 10:
                continue
            crop_rgb = cv2.cvtColor(img[cy1:cy2, cx1:cx2], cv2.COLOR_BGR2RGB)
            crops.append(Image.fromarray(crop_rgb))

        return crops if crops else [pil_img]

    @classmethod
    def recognize_handwriting_bytes(cls, image_bytes: bytes) -> Dict[str, Any]:
        """
        Recognize handwritten text from image bytes using line-level Tesseract OCR (--psm 7)
        on segmented line crops, preserving top-to-bottom reading order and real word confidences.
        """
        import pytesseract
        from app.services.parser_service import _resolve_tesseract_cmd

        cmd = _resolve_tesseract_cmd()
        if not cmd:
            raise HandwritingOCRException(
                "Tesseract OCR is not installed or not found. "
                "Install Tesseract OCR to 'C:\\Program Files\\Tesseract-OCR\\tesseract.exe' "
                "or set TESSERACT_CMD."
            )
        pytesseract.pytesseract.tesseract_cmd = cmd

        line_images = cls.segment_handwritten_lines(image_bytes)
        recognized_lines: List[str] = []
        word_confidences: List[float] = []

        try:
            for line_img in line_images:
                ocr_data = pytesseract.image_to_data(
                    line_img,
                    output_type=pytesseract.Output.DICT,
                    config="--psm 7"
                )
                text = pytesseract.image_to_string(line_img, config="--psm 7").strip()
                if text:
                    recognized_lines.append(text)
                    for conf in ocr_data.get("conf", []):
                        try:
                            c_val = float(conf)
                            if c_val >= 0:
                                word_confidences.append(c_val)
                        except (ValueError, TypeError):
                            continue
        except Exception as e:
            raise HandwritingOCRException(f"Handwriting OCR inference failed: {str(e)}")

        combined_text = "\n".join(recognized_lines).strip()
        avg_conf = round(sum(word_confidences) / len(word_confidences), 2) if word_confidences else 0.0

        if not combined_text:
            return {
                "text": "",
                "confidence": 0.0,
                "status": "EMPTY",
                "warnings": ["No readable handwritten text could be extracted. Please upload a clearer image or type your answer."]
            }

        warnings: List[str] = []
        status = "SUCCESS"
        if avg_conf < cls.LOW_CONFIDENCE_THRESHOLD:
            status = "LOW_CONFIDENCE"
            warnings.append(
                f"Low handwriting recognition confidence ({avg_conf:.1f}%). Please review and correct the extracted text before evaluation."
            )

        return {
            "text": combined_text,
            "confidence": avg_conf,
            "status": status,
            "warnings": warnings
        }
