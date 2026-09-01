"""Validación de integridad de archivos multimedia generados.

Utiliza ffprobe/ffmpeg para verificar que los archivos de audio y vídeo
no estén corruptos, tengan streams válidos y duración positiva.
"""

from __future__ import annotations

import json
import logging
import subprocess
from pathlib import Path
from typing import Any, cast

from herramientas import config

logger = logging.getLogger("morgenstern.media_validator")

FFPROBE_PATH = str(config.FFPROBE_PATH)
FFMPEG_PATH = str(config.FFMPEG_PATH)


class MediaValidationError(Exception):
    """El archivo multimedia no superó la validación de integridad."""


class MediaValidator:
    """Comprueba la integridad de archivos de audio y vídeo."""

    def __init__(
        self,
        ffprobe_path: str | None = None,
        ffmpeg_path: str | None = None,
    ) -> None:
        self.ffprobe_path = ffprobe_path or FFPROBE_PATH
        self.ffmpeg_path = ffmpeg_path or FFMPEG_PATH

    def _ffprobe(self, ruta: Path) -> dict[str, Any]:
        cmd = [
            self.ffprobe_path,
            "-v",
            "error",
            "-show_entries",
            "format=duration:stream=codec_type",
            "-of",
            "json",
            str(ruta),
        ]
        resultado = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=False,
        )
        if resultado.returncode != 0:
            raise MediaValidationError(
                f"ffprobe falló para {ruta}: {resultado.stderr.strip()}"
            )
        try:
            return cast(dict[str, Any], json.loads(resultado.stdout))
        except json.JSONDecodeError as exc:
            raise MediaValidationError(
                f"ffprobe devolvió JSON inválido para {ruta}: {exc}"
            ) from exc

    def validar_audio(self, ruta: Path, min_duracion: float = 0.0) -> bool:
        """Comprueba que ``ruta`` contenga un stream de audio válido."""
        if not ruta.exists() or ruta.stat().st_size == 0:
            raise MediaValidationError(f"El archivo no existe o está vacío: {ruta}")
        data = self._ffprobe(ruta)
        streams = data.get("streams", [])
        if not any(s.get("codec_type") == "audio" for s in streams):
            raise MediaValidationError(f"No se encontró stream de audio en {ruta}")
        duracion = float(data.get("format", {}).get("duration", 0.0))
        if duracion <= min_duracion:
            raise MediaValidationError(
                f"Duración de audio inválida ({duracion}s) en {ruta}"
            )
        return True

    def validar_video(self, ruta: Path, min_duracion: float = 0.0) -> bool:
        """Comprueba que ``ruta`` contenga streams de vídeo y audio válidos."""
        if not ruta.exists() or ruta.stat().st_size == 0:
            raise MediaValidationError(f"El archivo no existe o está vacío: {ruta}")
        data = self._ffprobe(ruta)
        streams = data.get("streams", [])
        tipos = {s.get("codec_type") for s in streams}
        if "video" not in tipos:
            raise MediaValidationError(f"No se encontró stream de vídeo en {ruta}")
        if "audio" not in tipos:
            raise MediaValidationError(f"No se encontró stream de audio en {ruta}")
        duracion = float(data.get("format", {}).get("duration", 0.0))
        if duracion <= min_duracion:
            raise MediaValidationError(
                f"Duración de vídeo inválida ({duracion}s) en {ruta}"
            )
        return True

    def validar_ffmpeg(self) -> bool:
        """Verifica que FFmpeg responde correctamente."""
        resultado = subprocess.run(
            [self.ffmpeg_path, "-version"],
            capture_output=True,
            text=True,
            check=False,
        )
        if resultado.returncode != 0:
            raise MediaValidationError(
                f"FFmpeg no responde correctamente: {resultado.stderr.strip()}"
            )
        return True
