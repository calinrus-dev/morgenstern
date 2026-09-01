"""Tests del mastering de audio."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from herramientas.audio_mastering import masterizar_wav


@patch("herramientas.audio_mastering.sf.info")
@patch("herramientas.audio_mastering.subprocess.run")
def test_masterizar_wav_ejecuta_ffmpeg(
    mock_run: MagicMock, mock_info: MagicMock, tmp_path: Path
) -> None:
    mock_info.return_value = MagicMock(duration=10.0)
    mock_run.return_value = MagicMock(returncode=0, stderr="")

    entrada = tmp_path / "cap.wav"
    salida = tmp_path / "cap_master.wav"
    entrada.write_text("dummy")

    resultado = masterizar_wav(entrada, salida)

    assert resultado == salida
    mock_run.assert_called_once()
    cmd = mock_run.call_args[0][0]
    assert "ffmpeg" in cmd[0].lower()
    assert any("loudnorm" in arg for arg in cmd)


@patch("herramientas.audio_mastering.sf.info")
@patch("herramientas.audio_mastering.subprocess.run")
def test_masterizar_wav_lanza_error_si_ffmpeg_falla(
    mock_run: MagicMock, mock_info: MagicMock, tmp_path: Path
) -> None:
    mock_info.return_value = MagicMock(duration=5.0)
    mock_run.return_value = MagicMock(returncode=1, stderr="error")

    entrada = tmp_path / "cap.wav"
    salida = tmp_path / "cap_master.wav"
    entrada.write_text("dummy")

    with pytest.raises(RuntimeError, match="FFmpeg falló"):
        masterizar_wav(entrada, salida)
