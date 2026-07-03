"""
MORGENSTERN — Pipeline de Vídeo

Genera clips promocionales combinando un archivo de audio con loops visuales
mediante FFmpeg. No requiere modelos de difusión: es ensamblaje industrial.
"""

from __future__ import annotations

import argparse
import contextlib
import logging
import os
import subprocess
from pathlib import Path
from typing import Any

from herramientas import config

logger = logging.getLogger("morgenstern.video")

ROOT_DIR = config.ROOT_DIR
FFMPEG_PATH = str(config.FFMPEG_PATH)
FFPROBE_PATH = str(config.FFPROBE_PATH)
VIDEO_WIDTH = int(os.getenv("VIDEO_WIDTH", "1920"))
VIDEO_HEIGHT = int(os.getenv("VIDEO_HEIGHT", "1080"))
VIDEO_FPS = int(os.getenv("VIDEO_FPS", "30"))
VIDEO_BITRATE = os.getenv("VIDEO_BITRATE", "8M")


class PipelineVideo:
    def __init__(
        self,
        proyecto: str,
        audio: Path | None = None,
        visuales: Path | None = None,
    ):
        self.proyecto = proyecto
        self.ruta_proyecto = ROOT_DIR / "proyectos" / proyecto
        self.audio = audio
        self.visuales = visuales or Path(
            os.getenv("VIDEO_LOOPS_DIR", self.ruta_proyecto / "recursos" / "loops")
        )

    def _verificar_ffmpeg(self) -> None:
        try:
            subprocess.run(
                [FFMPEG_PATH, "-version"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                check=True,
            )
        except subprocess.CalledProcessError as exc:
            stderr = exc.stderr.decode("utf-8", errors="replace") if exc.stderr else ""
            logger.error("FFmpeg devolvió error: %s", stderr)
            raise RuntimeError(
                f"FFmpeg no funciona correctamente en {FFMPEG_PATH}. "
                f"stderr: {stderr}. "
                "Instálalo y configura FFMPEG_PATH en .env"
            ) from exc
        except FileNotFoundError as exc:
            raise RuntimeError(
                f"FFmpeg no encontrado en {FFMPEG_PATH}. Instálalo y configura FFMPEG_PATH en .env"
            ) from exc

    def _duracion_audio(self, audio: Path) -> float:
        resultado = subprocess.run(
            [
                FFPROBE_PATH,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(audio),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        return float(resultado.stdout.strip())

    def _elegir_loop(self) -> Path:
        if self.visuales.is_file():
            return self.visuales
        if self.visuales.is_dir():
            loops = sorted(self.visuales.glob("*.mp4"))
            if not loops:
                loops = sorted(self.visuales.glob("*.mov"))
            if loops:
                return loops[0]
        raise FileNotFoundError(
            f"No se encontró material visual en {self.visuales}. "
            "Proporciona un vídeo o una carpeta con loops."
        )

    def renderizar(
        self,
        output: Path | None = None,
        *,
        manifest_manager: Any = None,
    ) -> Path:
        from herramientas.services.manifest_manager import ManifestManager

        mm = manifest_manager if isinstance(manifest_manager, ManifestManager) else None
        manifest = mm.cargar() if mm else None

        audio = self.audio or self._detectar_audio_principal()
        if not audio or not audio.exists():
            raise FileNotFoundError("No se encontró archivo de audio. Usa --audio.")

        loop = self._elegir_loop()

        hash_video = ManifestManager.hash_texto(
            (ManifestManager.hash_archivo(audio) or "")
            + (ManifestManager.hash_archivo(loop) or "")
            + str(self.visuales)
        )
        output = output or (
            self.ruta_proyecto / "distribucion" / "video" / f"{self.proyecto}_trailer.mp4"
        )
        output.parent.mkdir(parents=True, exist_ok=True)

        if manifest is not None and manifest.hash_video == hash_video and output.exists():
            print("[Video] Sin cambios detectados; usando caché.")
            return output

        self._verificar_ffmpeg()
        duracion = self._duracion_audio(audio)

        # Concatenar loop hasta cubrir la duración del audio, luego mezclar.
        filtro = (
            f"[0:v]scale={VIDEO_WIDTH}:{VIDEO_HEIGHT}:force_original_aspect_ratio=decrease,"
            f"pad={VIDEO_WIDTH}:{VIDEO_HEIGHT}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={VIDEO_FPS}[v];"
            f"[1:a]anull[a]"
        )

        cmd = [
            FFMPEG_PATH,
            "-hide_banner",
            "-loglevel",
            "warning",
            "-stream_loop",
            "-1",
            "-i",
            str(loop),
            "-i",
            str(audio),
            "-filter_complex",
            filtro,
            "-map",
            "[v]",
            "-map",
            "[a]",
            "-t",
            str(duracion),
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-b:v",
            VIDEO_BITRATE,
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-pix_fmt",
            "yuv420p",
            "-y",
            str(output),
        ]

        log_file_path = ROOT_DIR / "logs" / "ffmpeg_video.log"
        log_file_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with open(log_file_path, "w", encoding="utf-8") as log_file:
                resultado = subprocess.run(cmd, stdout=log_file, stderr=log_file, text=True)
        except Exception as exc:
            raise RuntimeError(f"Fallo al invocar FFmpeg: {exc}") from exc

        if resultado.returncode != 0:
            stderr_content = getattr(resultado, "stderr", "") or ""
            if not stderr_content and log_file_path.exists():
                with contextlib.suppress(Exception):
                    stderr_content = log_file_path.read_text(encoding="utf-8")
            logger.error(
                "FFmpeg falló con código %d. Revisa el log en %s",
                resultado.returncode,
                log_file_path,
            )
            raise RuntimeError(
                f"FFmpeg falló al renderizar el vídeo (código {resultado.returncode}).\n"
                f"stderr: {stderr_content}"
            )

        if mm is not None and manifest is not None:
            manifest.hash_video = hash_video
            mm.guardar(manifest)

        return output

    def _detectar_audio_principal(self) -> Path | None:
        ruta_audio = self.ruta_proyecto / "distribucion" / "audio"
        if not ruta_audio.exists():
            return None
        archivos = sorted(ruta_audio.glob("*.wav"))
        if not archivos:
            archivos = sorted(ruta_audio.glob("*.mp3"))
        return archivos[0] if archivos else None


def _parse_args(args: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Pipeline de Vídeo MORGENSTERN")
    parser.add_argument("--proyecto", type=str, required=True, help="Slug del proyecto.")
    parser.add_argument("--audio", type=str, help="Ruta al audio.")
    parser.add_argument("--visuales", type=str, help="Vídeo o carpeta de loops.")
    parser.add_argument("--output", type=str, help="Ruta del MP4 resultante.")
    return parser.parse_args(args)


def main() -> None:
    args = _parse_args()
    pipeline = PipelineVideo(
        proyecto=args.proyecto,
        audio=Path(args.audio) if args.audio else None,
        visuales=Path(args.visuales) if args.visuales else None,
    )
    output = pipeline.renderizar(Path(args.output) if args.output else None)
    print(f"Video renderizado: {output}")


if __name__ == "__main__":
    main()
