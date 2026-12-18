from app.core.config import settings
import math
import os
import shutil
import subprocess
import tempfile
from typing import Any, Dict, List

SUPPORTED_AUDIO_EXTENSIONS = (".wav", ".mp3", ".m4a", ".ogg", ".flac", ".webm")


class AudioTranscriptionException(Exception):
    pass


class AudioService:
    """
    Local CPU speech-to-text transcription service using Faster-Whisper (INT8).
    Lazy-loaded to stay well within the <= 8 GB RAM budget.
    """

    MODEL_SIZE = os.getenv("WHISPER_MODEL_SIZE", "tiny")
    LOW_CONFIDENCE_THRESHOLD = 50.0
    _model = None

    @classmethod
    def _load_model(cls):
        if cls._model is None:
            from faster_whisper import WhisperModel
            cls._model = WhisperModel(
                cls.MODEL_SIZE,
                device="cpu",
                compute_type="int8"
            )
        return cls._model

    @staticmethod
    def _preprocess_audio_to_wav(input_path: str, output_wav_path: str) -> str:
        """
        Convert audio to 16 kHz mono WAV using ffmpeg if available.
        Falls back to the original file if ffmpeg is not on PATH.
        """
        if shutil.which("ffmpeg"):
            cmd = [
                "ffmpeg", "-nostdin", "-loglevel", "error", "-protocol_whitelist", "file,pipe", "-y", "-i", input_path,
                "-t", str(settings.MAX_AUDIO_DURATION_SECONDS), "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le",
                output_wav_path
            ]
            try:
                proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
            except subprocess.TimeoutExpired as exc:
                raise AudioTranscriptionException("Media processing timed out.") from exc
            if proc.returncode != 0:
                raise AudioTranscriptionException("Corrupted or unreadable audio file.")
            return output_wav_path
        return input_path

    @classmethod
    def transcribe_audio_bytes(cls, audio_bytes: bytes, filename: str = "audio.wav") -> Dict[str, Any]:
        """
        Validate, preprocess, and transcribe audio bytes locally using Faster-Whisper.
        Returns text, language, segments with timestamps, confidence, status, and warnings.
        """
        if not audio_bytes:
            raise AudioTranscriptionException("Uploaded audio file is empty.")

        ext = os.path.splitext(filename.lower())[1] or ".wav"
        if ext not in SUPPORTED_AUDIO_EXTENSIONS:
            raise AudioTranscriptionException(
                f"Unsupported audio format '{ext}'. Supported: {', '.join(SUPPORTED_AUDIO_EXTENSIONS)}"
            )

        with tempfile.TemporaryDirectory() as tmpdir:
            raw_path = os.path.join(tmpdir, f"input{ext}")
            wav_path = os.path.join(tmpdir, "normalized.wav")
            with open(raw_path, "wb") as f:
                f.write(audio_bytes)

            target_path = cls._preprocess_audio_to_wav(raw_path, wav_path)

            try:
                model = cls._load_model()
                segments_iter, info = model.transcribe(
                    target_path,
                    beam_size=5,
                    vad_filter=True
                )
                segments_list: List[Dict[str, Any]] = []
                texts: List[str] = []
                confidences: List[float] = []

                for seg in segments_iter:
                    seg_text = (seg.text or "").strip()
                    if seg_text:
                        texts.append(seg_text)
                        segments_list.append({
                            "start": round(float(seg.start), 2),
                            "end": round(float(seg.end), 2),
                            "text": seg_text
                        })
                        avg_lp = getattr(seg, "avg_logprob", -0.5)
                        conf = max(0.0, min(100.0, math.exp(avg_lp) * 100.0))
                        confidences.append(conf)
            except AudioTranscriptionException:
                raise
            except Exception as e:
                raise AudioTranscriptionException(f"Audio transcription failed: {str(e)}")

        full_text = " ".join(texts).strip()
        avg_conf = round(sum(confidences) / len(confidences), 2) if confidences else 0.0
        language = getattr(info, "language", "en") or "en"
        lang_prob = round(float(getattr(info, "language_probability", 0.0)) * 100.0, 2)

        if not full_text:
            return {
                "text": "",
                "language": language,
                "language_probability": lang_prob,
                "segments": [],
                "confidence": 0.0,
                "status": "EMPTY",
                "warnings": ["No speech detected in the audio recording (silence or corrupted audio)."]
            }

        warnings: List[str] = []
        status = "SUCCESS"
        if avg_conf < cls.LOW_CONFIDENCE_THRESHOLD:
            status = "LOW_CONFIDENCE"
            warnings.append(
                f"Low transcription confidence ({avg_conf:.1f}%). Please review and correct the transcript before evaluation."
            )

        return {
            "text": full_text,
            "language": language,
            "language_probability": lang_prob,
            "segments": segments_list,
            "confidence": avg_conf,
            "status": status,
            "warnings": warnings
        }
