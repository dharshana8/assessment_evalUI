import os
import shutil
import subprocess
import tempfile
from typing import Any, Dict

from app.core.config import settings
from app.services.audio_service import AudioService, AudioTranscriptionException

SUPPORTED_VIDEO_EXTENSIONS = (".mp4", ".mov", ".avi", ".mkv", ".webm")


class VideoProcessingException(Exception):
    pass


class VideoService:
    """
    Extracts spoken audio tracks from video submissions using FFmpeg
    and delegates transcription to AudioService (Faster-Whisper INT8).
    """

    @staticmethod
    def extract_and_transcribe_video(video_bytes: bytes, filename: str = "submission.mp4") -> Dict[str, Any]:
        if not video_bytes:
            raise VideoProcessingException("Uploaded video file is empty.")

        max_bytes = settings.MAX_VIDEO_SIZE_MB * 1024 * 1024
        if len(video_bytes) > max_bytes:
            raise VideoProcessingException(
                f"Video file exceeds maximum allowed size of {settings.MAX_VIDEO_SIZE_MB} MB."
            )

        ext = os.path.splitext(filename.lower())[1] or ".mp4"
        if ext not in SUPPORTED_VIDEO_EXTENSIONS:
            raise VideoProcessingException(
                f"Unsupported video format '{ext}'. Supported: {', '.join(SUPPORTED_VIDEO_EXTENSIONS)}"
            )

        if not shutil.which("ffmpeg"):
            raise VideoProcessingException("FFmpeg is required on the server to extract audio from video.")

        with tempfile.TemporaryDirectory() as tmpdir:
            video_path = os.path.join(tmpdir, f"input{ext}")
            audio_path = os.path.join(tmpdir, "extracted.wav")
            with open(video_path, "wb") as f:
                f.write(video_bytes)

            cmd = [
                "ffmpeg", "-nostdin", "-loglevel", "error", "-protocol_whitelist", "file,pipe", "-y", "-i", video_path,
                "-vn",
                "-t", str(settings.MAX_VIDEO_DURATION_SECONDS),
                "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le",
                audio_path
            ]
            try:
                proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
            except subprocess.TimeoutExpired as exc:
                raise VideoProcessingException("Media processing timed out.") from exc
            if proc.returncode != 0 or not os.path.exists(audio_path) or os.path.getsize(audio_path) == 0:
                stderr_text = proc.stderr.decode("utf-8", errors="ignore").lower()
                if "does not contain any stream" in stderr_text or "output file does not contain any stream" in stderr_text:
                    raise VideoProcessingException("Video contains no audio track.")
                raise VideoProcessingException("Corrupted or unreadable video file.")

            with open(audio_path, "rb") as af:
                wav_bytes = af.read()

        try:
            res = AudioService.transcribe_audio_bytes(wav_bytes, filename="extracted.wav")
            res["input_type"] = "VIDEO"
            return res
        except AudioTranscriptionException as e:
            raise VideoProcessingException(str(e))
