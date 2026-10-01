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

    def render(cmd: list[str], **kwargs: object) -> MagicMock:
        Path(cmd[-1]).write_bytes(b"WAV masterizado")
        return MagicMock(returncode=0, stderr="")

    mock_run.side_effect = render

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


@patch("herramientas.audio_mastering.sf.info")
@patch("herramientas.audio_mastering.subprocess.run")
def test_mastering_in_place_preserves_source_until_success(
    mock_run: MagicMock, mock_info: MagicMock, tmp_path: Path
) -> None:
    source = tmp_path / "capitulo.wav"
    source.write_bytes(b"original")
    mock_info.return_value = MagicMock(duration=10.0)

    def render(cmd: list[str], **kwargs: object) -> MagicMock:
        assert source.read_bytes() == b"original"
        assert Path(cmd[-1]) != source
        Path(cmd[-1]).write_bytes(b"masterizado")
        return MagicMock(returncode=0)

    mock_run.side_effect = render
    masterizar_wav(source, source)
    assert source.read_bytes() == b"masterizado"
    mock_run.return_value = MagicMock(returncode=1, stderr="fallo")
    mock_run.side_effect = None
    with pytest.raises(RuntimeError, match="FFmpeg falló"):
        masterizar_wav(source, source)
    assert source.read_bytes() == b"masterizado"
    assert not list(tmp_path.glob("tmp*.wav"))
