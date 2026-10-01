"""Mastering básico de audio con FFmpeg.

Aplica loudness normalization (LUFS) y fades a archivos WAV generados por el
pipeline de TTS.
"""

from __future__ import annotations

import logging
import subprocess
import tempfile
from pathlib import Path

import soundfile as sf

from herramientas import config
from herramientas.utils.native_runtime import execute_native, media_limits, native_binary

logger = logging.getLogger("morgenstern.audio_mastering")


def _ffmpeg_path() -> str:
    """Devuelve la ruta al binario de FFmpeg disponible en el entorno."""
    return str(config._resolver_ruta_binario("ffmpeg"))


def masterizar_wav(
    ruta_entrada: Path,
    ruta_salida: Path,
    *,
    lufs: float = -16.0,
    true_peak: float = -1.5,
    lra: float = 11.0,
    fade_in: float = 0.5,
    fade_out: float = 1.0,
) -> Path:
    """Normaliza loudness y aplica fades a un WAV.

    Args:
        ruta_entrada: WAV de entrada.
        ruta_salida: WAV de salida.
        lufs: Objetivo de loudness integrado (LUFS).
        true_peak: True peak máximo (dBTP).
        lra: Loudness range objetivo.
        fade_in: Duración del fade-in en segundos.
        fade_out: Duración del fade-out en segundos.

    Returns:
        Ruta al archivo masterizado.
    """
    ruta_entrada = Path(ruta_entrada)
    ruta_salida = Path(ruta_salida)

    if native_binary():
        limits = media_limits()
        execute_native(
            {
                "operation": "master_audio",
                "ffmpeg": _ffmpeg_path(),
                "ffprobe": str(config._resolver_ruta_binario("ffprobe")),
                "input": str(ruta_entrada.resolve()),
                "output": str(ruta_salida.resolve()),
                "lufs": lufs,
                "true_peak": true_peak,
                "lra": lra,
                "fade_in": fade_in,
                "fade_out": fade_out,
                **limits,
            },
            timeout=limits["timeout_seconds"] + 60,
        )
        return ruta_salida

    info = sf.info(str(ruta_entrada))
    duracion = info.duration
    fade_out_start = max(0.0, duracion - fade_out)

    filtros = [
        f"afade=t=in:ss=0:d={fade_in:g}",
        f"loudnorm=I={lufs:g}:TP={true_peak:g}:LRA={lra:g}",
        f"afade=t=out:st={fade_out_start:g}:d={fade_out:g}",
    ]
    filtro = ",".join(filtros)

    ruta_salida.parent.mkdir(parents=True, exist_ok=True)
    # FFmpeg no admite entrada y salida iguales. Se publica solo una salida válida.
    with tempfile.NamedTemporaryFile(suffix=".wav", dir=ruta_salida.parent, delete=False) as tmp:
        temporal = Path(tmp.name)

    limits = media_limits()
    cmd = [
        _ffmpeg_path(),
        "-y",
        "-nostdin",
        "-i",
        str(ruta_entrada),
        "-af",
        filtro,
        "-threads",
        str(limits["threads"]),
        "-filter_threads",
        str(limits["threads"]),
        "-acodec",
        "pcm_s16le",
        str(temporal),
    ]

    logger.debug("Masterizando %s -> %s", ruta_entrada, ruta_salida)
    try:
        resultado = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=False,
            timeout=limits["timeout_seconds"],
        )
        if resultado.returncode != 0:
            raise RuntimeError(f"FFmpeg falló al masterizar {ruta_entrada}: {resultado.stderr}")
        if not temporal.stat().st_size:
            raise RuntimeError("FFmpeg produjo un WAV vacío")
        temporal.replace(ruta_salida)
    finally:
        temporal.unlink(missing_ok=True)

    logger.info("Audio masterizado: %s", ruta_salida)
    return ruta_salida
