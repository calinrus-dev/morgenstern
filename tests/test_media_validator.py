"""Tests para MediaValidator."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from herramientas.media_validator import MediaValidationError, MediaValidator


def _fake_result(streams: list[dict[str, str]], duration: str = "1.0"):
    class FakeResult:
        returncode = 0
        stdout = json.dumps({"streams": streams, "format": {"duration": duration}})
        stderr = ""

    return FakeResult()


def test_validar_audio_requiene_stream_audio(tmp_path: Path) -> None:
    audio = tmp_path / "audio.wav"
    audio.write_bytes(b"fake")
    validator = MediaValidator(ffprobe_path="ffprobe", ffmpeg_path="ffmpeg")
    fake = _fake_result([{"codec_type": "video"}])
    with (
        patch("herramientas.media_validator.subprocess.run", return_value=fake),
        pytest.raises(MediaValidationError, match="No se encontró stream de audio"),
    ):
        validator.validar_audio(audio)


def test_validar_video_requiene_streams(tmp_path: Path) -> None:
    video = tmp_path / "video.mp4"
    video.write_bytes(b"fake")
    validator = MediaValidator(ffprobe_path="ffprobe", ffmpeg_path="ffmpeg")
    fake = _fake_result([{"codec_type": "video"}])
    with (
        patch("herramientas.media_validator.subprocess.run", return_value=fake),
        pytest.raises(MediaValidationError, match="No se encontró stream de audio"),
    ):
        validator.validar_video(video)


def test_validar_video_acepta_audio_y_video(tmp_path: Path) -> None:
    video = tmp_path / "video.mp4"
    video.write_bytes(b"fake")
    validator = MediaValidator(ffprobe_path="ffprobe", ffmpeg_path="ffmpeg")
    fake = _fake_result([{"codec_type": "video"}, {"codec_type": "audio"}], "10.5")
    with patch("herramientas.media_validator.subprocess.run", return_value=fake):
        assert validator.validar_video(video) is True
