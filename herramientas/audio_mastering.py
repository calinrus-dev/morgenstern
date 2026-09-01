"""Mastering básico de audio con FFmpeg.

Aplica loudness normalization (LUFS) y fades a archivos WAV generados por el
pipeline de TTS.
"""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path

import soundfile as sf

logger = logging.getLogger("morgenstern.audio_mastering")


def _ffmpeg_path() -> str:
    """Devuelve la ruta al binario de FFmpeg disponible en el entorno."""
    from shutil import which

    return which("ffmpeg") or str(Path(__file__).parent.parent / "bin" / "ffmpeg.exe")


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

    info = sf.info(str(ruta_entrada))
    duracion = info.duration
    fade_out_start = max(0.0, duracion - fade_out)

    filtros = [
        f"afade=t=in:ss=0:d={fade_in:g}",
        f"loudnorm=I={lufs:g}:TP={true_peak:g}:LRA={lra:g}",
        f"afade=t=out:st={fade_out_start:g}:d={fade_out:g}",
    ]
    filtro = ",".join(filtros)

    cmd = [
        _ffmpeg_path(),
        "-y",
        "-i",
        str(ruta_entrada),
        "-af",
        filtro,
        "-acodec",
        "pcm_s16le",
        str(ruta_salida),
    ]

    logger.debug("Masterizando %s -> %s", ruta_entrada, ruta_salida)
    resultado = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        check=False,
    )
    if resultado.returncode != 0:
        raise RuntimeError(
            f"FFmpeg falló al masterizar {ruta_entrada}: {resultado.stderr}"
        )

    logger.info("Audio masterizado: %s", ruta_salida)
    return ruta_salida
