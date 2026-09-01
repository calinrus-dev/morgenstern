"""Tests para funciones puras del pipeline de vídeo."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from herramientas import video_pipeline as vp


def test_elegir_loop_archivo(tmp_path):
    loop = tmp_path / "loop.mp4"
    loop.write_text("", encoding="utf-8")
    pipeline = vp.PipelineVideo("test", visuales=loop)
    assert pipeline._elegir_loop() == loop


def test_elegir_loop_directorio(tmp_path):
    loops = tmp_path / "loops"
    loops.mkdir()
    (loops / "a.mp4").write_text("", encoding="utf-8")
    (loops / "b.mov").write_text("", encoding="utf-8")
    pipeline = vp.PipelineVideo("test", visuales=loops)
    assert pipeline._elegir_loop() == loops / "a.mp4"


def test_elegir_loop_falla_si_vacio(tmp_path):
    loops = tmp_path / "loops"
    loops.mkdir()
    pipeline = vp.PipelineVideo("test", visuales=loops)
    with pytest.raises(FileNotFoundError):
        pipeline._elegir_loop()


def test_detectar_audio_principal(tmp_path, monkeypatch):
    proyecto = tmp_path / "proyectos" / "test_vid"
    audio_dir = proyecto / "distribucion" / "audio"
    audio_dir.mkdir(parents=True)
    wav = audio_dir / "capitulo_001.wav"
    wav.write_text("", encoding="utf-8")
    monkeypatch.setattr(vp, "ROOT_DIR", tmp_path)
    pipeline = vp.PipelineVideo("test_vid")
    assert pipeline._detectar_audio_principal() == wav


def test_detectar_audio_principal_preferencia_wav(tmp_path, monkeypatch):
    proyecto = tmp_path / "proyectos" / "test_vid"
    audio_dir = proyecto / "distribucion" / "audio"
    audio_dir.mkdir(parents=True)
    (audio_dir / "capitulo_001.mp3").write_text("", encoding="utf-8")
    wav = audio_dir / "capitulo_001.wav"
    wav.write_text("", encoding="utf-8")
    monkeypatch.setattr(vp, "ROOT_DIR", tmp_path)
    pipeline = vp.PipelineVideo("test_vid")
    assert pipeline._detectar_audio_principal() == wav


def test_verificar_ffmpeg_falla_si_no_existe():
    pipeline = vp.PipelineVideo("test")
    with (
        patch.object(vp, "FFMPEG_PATH", "ffmpeg_inexistente_xxx"),
        pytest.raises(RuntimeError, match="FFmpeg no encontrado"),
    ):
        pipeline._verificar_ffmpeg()


def test_video_cli_parsea_argumentos():
    args = vp.parse_args(["--proyecto", "p", "--audio", "a.wav", "--visuales", "loop.mp4"])
    assert args.proyecto == "p"
    assert args.audio == "a.wav"
    assert args.visuales == "loop.mp4"


def test_duracion_audio(tmp_path):
    audio = tmp_path / "audio.wav"
    audio.write_text("", encoding="utf-8")
    pipeline = vp.PipelineVideo("test", audio=audio, visuales=tmp_path / "loop.mp4")

    class FakeResult:
        stdout = "123.45"

    with patch("herramientas.video_pipeline.subprocess.run", return_value=FakeResult()):
        duracion = pipeline._duracion_audio(audio)
    assert duracion == 123.45


def test_renderizar_crea_output(tmp_path, monkeypatch):
    proyecto = tmp_path / "proyectos" / "test_vid"
    audio_dir = proyecto / "distribucion" / "audio"
    audio_dir.mkdir(parents=True)
    audio = audio_dir / "capitulo_001.wav"
    audio.write_text("", encoding="utf-8")
    loop = tmp_path / "loop.mp4"
    loop.write_text("", encoding="utf-8")
    monkeypatch.setattr(vp, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(vp, "VIDEO_VALIDATE_OUTPUT", False)

    class FakeResult:
        returncode = 0
        stderr = ""
        stdout = "60.0"

    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        if str(loop) in cmd and str(audio) in cmd:
            Path(cmd[-1]).parent.mkdir(parents=True, exist_ok=True)
            Path(cmd[-1]).write_bytes(b"mp4")
        return FakeResult()

    with patch("herramientas.video_pipeline.subprocess.run", side_effect=fake_run):
        pipeline = vp.PipelineVideo("test_vid", audio=audio, visuales=loop)
        output = pipeline.renderizar()

    assert output.exists()
    assert any(str(loop) in " ".join(c) for c in calls)
