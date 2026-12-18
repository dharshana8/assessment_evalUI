from tests.auth_test_helpers import get_auth_headers
import io
import wave
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.main import app
from app.services.audio_service import AudioService, AudioTranscriptionException

client = TestClient(app)


def _make_wav_bytes(duration_sec: float = 0.5, sample_rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00" * int(duration_sec * sample_rate))
    return buf.getvalue()


def _create_assignment() -> str:
    res = client.post(
        headers=get_auth_headers("STAFF"),
        url="/api/v1/assignments",
        json={
            "title": "Audio Test",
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


def test_clear_speech_audio_transcription():
    assignment_id = _create_assignment()
    wav_bytes = _make_wav_bytes()

    mock_seg = SimpleNamespace(start=0.0, end=2.4, text="TCP uses SYN, SYN-ACK, and ACK.", avg_logprob=-0.12)
    mock_info = SimpleNamespace(language="en", language_probability=0.98)
    mock_model = MagicMock()
    mock_model.transcribe.return_value = ([mock_seg], mock_info)

    with patch.object(AudioService, "_load_model", return_value=mock_model):
        res = client.post(
        headers=get_auth_headers("STAFF"),
            url="/api/v1/submissions/audio",
            data={"assignment_id": assignment_id, "student_id": "STU_AUD_1"},
            files={"file": ("speech.wav", wav_bytes, "audio/wav")}
        )

    assert res.status_code == 200
    body = res.json()
    assert body["input_type"] == "AUDIO"
    assert body["extraction_status"] == "SUCCESS"
    assert body["language"] == "en"
    assert len(body["segments"]) == 1
    assert "TCP uses SYN" in body["content"]


def test_noisy_audio_low_confidence_warning():
    assignment_id = _create_assignment()
    wav_bytes = _make_wav_bytes()

    mock_seg = SimpleNamespace(start=0.0, end=1.8, text="TCP handshake", avg_logprob=-1.2)
    mock_info = SimpleNamespace(language="en", language_probability=0.75)
    mock_model = MagicMock()
    mock_model.transcribe.return_value = ([mock_seg], mock_info)

    with patch.object(AudioService, "_load_model", return_value=mock_model):
        res = client.post(
        headers=get_auth_headers("STAFF"),
            url="/api/v1/submissions/audio",
            data={"assignment_id": assignment_id, "student_id": "STU_AUD_NOISE"},
            files={"file": ("noisy.mp3", wav_bytes, "audio/mpeg")}
        )

    assert res.status_code == 200
    body = res.json()
    assert body["extraction_status"] == "LOW_CONFIDENCE"
    assert body["ocr_confidence"] < 50.0
    assert len(body["warnings"]) >= 1


def test_silence_audio_rejected():
    assignment_id = _create_assignment()
    wav_bytes = _make_wav_bytes()

    mock_info = SimpleNamespace(language="en", language_probability=0.5)
    mock_model = MagicMock()
    mock_model.transcribe.return_value = ([], mock_info)

    with patch.object(AudioService, "_load_model", return_value=mock_model):
        res = client.post(
        headers=get_auth_headers("STAFF"),
            url="/api/v1/submissions/audio",
            data={"assignment_id": assignment_id, "student_id": "STU_AUD_SILENT"},
            files={"file": ("silence.wav", wav_bytes, "audio/wav")}
        )

    assert res.status_code == 400
    assert "no speech" in res.json()["detail"].lower()


def test_long_audio_multi_segment_timestamps():
    wav_bytes = _make_wav_bytes(duration_sec=1.0)
    segs = [
        SimpleNamespace(start=0.0, end=15.0, text="First segment of spoken answer.", avg_logprob=-0.15),
        SimpleNamespace(start=15.0, end=32.5, text="Second segment of spoken answer.", avg_logprob=-0.18),
    ]
    mock_info = SimpleNamespace(language="en", language_probability=0.96)
    mock_model = MagicMock()
    mock_model.transcribe.return_value = (segs, mock_info)

    with patch.object(AudioService, "_load_model", return_value=mock_model):
        res = AudioService.transcribe_audio_bytes(wav_bytes, filename="long.m4a")

    assert res["status"] == "SUCCESS"
    assert len(res["segments"]) == 2
    assert res["segments"][0]["start"] == 0.0
    assert res["segments"][1]["end"] == 32.5


def test_unsupported_audio_format_rejected():
    assignment_id = _create_assignment()
    res = client.post(
        headers=get_auth_headers("STAFF"),
        url="/api/v1/submissions/audio",
        data={"assignment_id": assignment_id, "student_id": "STU_AUD_BAD"},
        files={"file": ("notes.txt", b"not audio", "text/plain")}
    )
    assert res.status_code == 400
    assert "unsupported" in res.json()["detail"].lower()


def test_empty_or_corrupted_audio_rejected():
    assignment_id = _create_assignment()
    res = client.post(
        headers=get_auth_headers("STAFF"),
        url="/api/v1/submissions/audio",
        data={"assignment_id": assignment_id, "student_id": "STU_AUD_EMPTY"},
        files={"file": ("empty.wav", b"", "audio/wav")}
    )
    assert res.status_code == 400
    assert "empty" in res.json()["detail"].lower()
