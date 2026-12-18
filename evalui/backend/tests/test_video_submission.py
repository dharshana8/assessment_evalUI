from tests.auth_test_helpers import get_auth_headers
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.services.video_service import VideoProcessingException, VideoService

client = TestClient(app)


def _create_assignment() -> str:
    res = client.post(
        headers=get_auth_headers("STAFF"),
        url="/api/v1/assignments",
        json={
            "title": "Video Test",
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


def test_video_submission_success_with_timestamps():
    assignment_id = _create_assignment()

    with patch.object(
        VideoService,
        "extract_and_transcribe_video",
        return_value={
            "text": "TCP uses SYN, SYN-ACK, and ACK.",
            "language": "en",
            "language_probability": 97.5,
            "segments": [{"start": 0.0, "end": 3.2, "text": "TCP uses SYN, SYN-ACK, and ACK."}],
            "confidence": 91.2,
            "status": "SUCCESS",
            "warnings": [],
            "input_type": "VIDEO"
        }
    ):
        res = client.post(
        headers=get_auth_headers("STAFF"),
            url="/api/v1/submissions/video",
            data={"assignment_id": assignment_id, "student_id": "STU_VID_1"},
            files={"file": ("answer.mp4", b"fake-mp4-bytes", "video/mp4")}
        )

    assert res.status_code == 200
    body = res.json()
    assert body["input_type"] == "VIDEO"
    assert body["extraction_status"] == "SUCCESS"
    assert len(body["segments"]) == 1
    assert body["segments"][0]["end"] == 3.2


def test_video_without_audio_rejected():
    assignment_id = _create_assignment()

    with patch.object(
        VideoService,
        "extract_and_transcribe_video",
        side_effect=VideoProcessingException("Video contains no audio track.")
    ):
        res = client.post(
        headers=get_auth_headers("STAFF"),
            url="/api/v1/submissions/video",
            data={"assignment_id": assignment_id, "student_id": "STU_VID_NOAUD"},
            files={"file": ("silent.mov", b"fake-mov-bytes", "video/quicktime")}
        )

    assert res.status_code == 400
    assert "no audio" in res.json()["detail"].lower()


def test_video_unsupported_format_rejected():
    assignment_id = _create_assignment()
    res = client.post(
        headers=get_auth_headers("STAFF"),
        url="/api/v1/submissions/video",
        data={"assignment_id": assignment_id, "student_id": "STU_VID_BAD"},
        files={"file": ("notes.txt", b"not video", "text/plain")}
    )
    assert res.status_code == 400
    assert "unsupported" in res.json()["detail"].lower()


def test_video_empty_file_rejected():
    assignment_id = _create_assignment()
    res = client.post(
        headers=get_auth_headers("STAFF"),
        url="/api/v1/submissions/video",
        data={"assignment_id": assignment_id, "student_id": "STU_VID_EMPTY"},
        files={"file": ("empty.mp4", b"", "video/mp4")}
    )
    assert res.status_code == 400
    assert "empty" in res.json()["detail"].lower()


def test_video_size_limit_enforced():
    orig = settings.MAX_VIDEO_SIZE_MB
    settings.MAX_VIDEO_SIZE_MB = 0
    try:
        try:
            VideoService.extract_and_transcribe_video(b"12345", filename="big.mp4")
            assert False, "Expected VideoProcessingException"
        except VideoProcessingException as e:
            assert "maximum allowed size" in str(e).lower()
    finally:
        settings.MAX_VIDEO_SIZE_MB = orig
