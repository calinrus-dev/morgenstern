"""Contrato Python/Rust y trabajos multimedia reales, sin APIs ni proyectos de usuario."""

from __future__ import annotations

import hashlib
import json
import math
import shutil
import struct
import subprocess
import sys
import wave
from pathlib import Path
from unittest.mock import patch

import pytest

from herramientas.audio_mastering import masterizar_wav
from herramientas.utils.hash_utils import hash_archivos
from herramientas.utils.native_runtime import execute_native, media_limits, native_binary


@pytest.fixture
def native(monkeypatch: pytest.MonkeyPatch) -> Path:
    name = "morgenstern-native.exe" if sys.platform == "win32" else "morgenstern-native"
    binary = Path(__file__).resolve().parents[1] / "bin" / name
    if not binary.is_file():
        pytest.skip("Compila el núcleo con npm run native:build para probar el binario real")
    monkeypatch.setenv("MORGENSTERN_NATIVE_BIN", str(binary))
    return binary


def test_explicit_missing_native_and_invalid_limits_fail(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MORGENSTERN_NATIVE_BIN", "/no/existe")
    with pytest.raises(FileNotFoundError):
        native_binary()
    monkeypatch.setenv("MORGENSTERN_MEDIA_THREADS", "17")
    with pytest.raises(ValueError):
        media_limits()


@pytest.mark.parametrize(
    "response", ["not json", "[]", '{"ok":false,"error":"fallo"}', '{"ok":true,"data":[]}']
)
def test_native_rejected_or_corrupt_output_propagates(
    response: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    executable = tmp_path / "native"
    executable.touch()
    monkeypatch.setenv("MORGENSTERN_NATIVE_BIN", str(executable))
    with (
        patch(
            "herramientas.utils.native_runtime.subprocess.run",
            return_value=subprocess.CompletedProcess([], 0, response, ""),
        ),
        pytest.raises(RuntimeError),
    ):
        execute_native({"operation": "hash_files", "paths": []})


def test_real_native_batch_hashes_match_python(native: Path, tmp_path: Path) -> None:
    files = [
        tmp_path / "vacío.md",
        tmp_path / "capítulo ñ.md",
        tmp_path / "binary.dat",
        tmp_path / "segundo.md",
    ]
    for path, data in zip(
        files, [b"", "luz ñ 漢字".encode(), bytes(range(256)) * 1000, b"segundo"], strict=True
    ):
        path.write_bytes(data)
    assert hash_archivos(files) == {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    files[2].unlink()
    with pytest.raises(RuntimeError, match="binary.dat"):
        hash_archivos(files)


def test_real_ffmpeg_inplace_mastering_and_video_are_atomic(
    native: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("FFmpeg no está instalado")
    monkeypatch.setenv("FFMPEG_PATH", ffmpeg)
    monkeypatch.setenv("FFPROBE_PATH", ffprobe)
    audio = tmp_path / "voz ñ.wav"
    with wave.open(str(audio), "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        wav.writeframes(
            b"".join(
                struct.pack("<h", int(3000 * math.sin(i * 2 * math.pi * 440 / 16000)))
                for i in range(16000)
            )
        )
    before = audio.read_bytes()
    assert masterizar_wav(audio, audio) == audio
    assert audio.read_bytes() != before
    probe = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "json", str(audio)],
        capture_output=True,
        text=True,
        check=True,
    )
    assert float(json.loads(probe.stdout)["format"]["duration"]) == pytest.approx(1.0, abs=0.05)
    visual = tmp_path / "portada.ppm"
    visual.write_bytes(b"P6\n16 16\n255\n" + bytes([25, 30, 40]) * 256)
    video = tmp_path / "resultado.mp4"
    request = {
        "operation": "render_video",
        "ffmpeg": ffmpeg,
        "audio": str(audio),
        "visual": str(visual),
        "output": str(video),
        "width": 64,
        "height": 64,
        "fps": 12,
        "bitrate": "100k",
        "duration": 0.5,
        "threads": 1,
        "timeout_seconds": 30,
    }
    execute_native(request, timeout=40)
    assert video.stat().st_size > 100
    original = video.read_bytes()
    with pytest.raises(RuntimeError, match="Bitrate"):
        execute_native({**request, "bitrate": "bad"})
    assert video.read_bytes() == original
    assert not list(tmp_path.glob(".morgenstern-*"))
