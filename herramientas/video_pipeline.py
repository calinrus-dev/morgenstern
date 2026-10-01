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
import time
from pathlib import Path
from typing import Any

from herramientas import config
from herramientas.media_validator import MediaValidator
from herramientas.subtitles import texto_a_srt
from herramientas.utils.hash_utils import SourceHasher
from herramientas.utils.native_runtime import execute_native, media_limits, native_binary

logger = logging.getLogger("morgenstern.video")

ROOT_DIR = config.ROOT_DIR
FFMPEG_PATH = str(config.FFMPEG_PATH)
FFPROBE_PATH = str(config.FFPROBE_PATH)
VIDEO_WIDTH = int(os.getenv("VIDEO_WIDTH", "1920"))
VIDEO_HEIGHT = int(os.getenv("VIDEO_HEIGHT", "1080"))
VIDEO_FPS = int(os.getenv("VIDEO_FPS", "30"))
VIDEO_BITRATE = os.getenv("VIDEO_BITRATE", "8M")
VIDEO_MAX_RETRIES = int(os.getenv("VIDEO_MAX_RETRIES", "3"))
VIDEO_RETRY_BACKOFF = float(os.getenv("VIDEO_RETRY_BACKOFF", "2.0"))
VIDEO_VALIDATE_OUTPUT = os.getenv("VIDEO_VALIDATE_OUTPUT", "true").lower() in {
    "1",
    "true",
    "yes",
}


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

    def hash_fuentes(self) -> str:
        """Devuelve una huella de todo lo que altera el vídeo resultante.

        Incluye el audio, el loop visual, los parámetros de codificación y la
        versión de FFmpeg, invalidando la caché ante cualquier cambio real.
        """
        audio = self.audio or self._detectar_audio_principal()
        loop = self._elegir_loop() if audio and audio.exists() else None
        version_ffmpeg = ""
        try:
            version_ffmpeg = (
                subprocess.run(
                    [FFMPEG_PATH, "-version"],
                    capture_output=True,
                    text=True,
                    check=True,
                )
                .stdout.splitlines()[0]
                .strip()
            )
        except Exception:
            version_ffmpeg = "unknown"
        texto_subtitulos = self._texto_para_subtitulos()
        hasher = SourceHasher()
        if audio and audio.exists():
            hasher.update_file(audio)
        if loop and loop.exists():
            hasher.update_file(loop)
        if texto_subtitulos:
            hasher.update_text(texto_subtitulos)
        return (
            hasher.update_text(str(self.visuales))
            .update_dict(
                {
                    "width": VIDEO_WIDTH,
                    "height": VIDEO_HEIGHT,
                    "fps": VIDEO_FPS,
                    "bitrate": VIDEO_BITRATE,
                }
            )
            .update_text(version_ffmpeg)
            .hexdigest()
        )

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
        from herramientas.services import ManifestManager

        mm = manifest_manager if isinstance(manifest_manager, ManifestManager) else None
        manifest = mm.cargar() if mm else None

        audio = self.audio or self._detectar_audio_principal()
        if not audio or not audio.exists():
            raise FileNotFoundError("No se encontró archivo de audio. Usa --audio.")

        loop = self._elegir_loop()

        hash_video = self.hash_fuentes()
        output = output or (
            self.ruta_proyecto / "distribucion" / "video" / f"{self.proyecto}_trailer.mp4"
        )
        output.parent.mkdir(parents=True, exist_ok=True)

        if manifest is not None and manifest.hash_video == hash_video and output.exists():
            logger.info("[Video] Sin cambios detectados; usando caché.")
            return output

        self._verificar_ffmpeg()
        duracion = self._duracion_audio(audio)

        validator = MediaValidator()
        for intento in range(VIDEO_MAX_RETRIES):
            try:
                self._renderizar_una_vez(audio, loop, output, duracion)
                if VIDEO_VALIDATE_OUTPUT:
                    validator.validar_video(output)
                break
            except Exception as exc:
                logger.warning(
                    "[Video] Renderizado falló (intento %d/%d): %s",
                    intento + 1,
                    VIDEO_MAX_RETRIES,
                    exc,
                )
                if intento == VIDEO_MAX_RETRIES - 1:
                    raise RuntimeError(
                        f"No se pudo renderizar el vídeo tras {VIDEO_MAX_RETRIES} intento(s): {exc}"
                    ) from exc
                time.sleep(VIDEO_RETRY_BACKOFF * (2**intento))

        if mm is not None:
            # Registra el hash bajo lock recargando el manifiesto en disco:
            # los pipelines de entrega corren en paralelo y un guardado con
            # snapshot obsoleto pisaría los hashes de los demás pasos.
            mm.actualizar_bajo_lock(lambda m: setattr(m, "hash_video", hash_video))

        # Generar subtítulos aproximados para el trailer.
        self._generar_subtitulos(output, duracion)

        return output

    def _renderizar_una_vez(
        self,
        audio: Path,
        loop: Path,
        output: Path,
        duracion: float,
    ) -> None:
        """Ejecuta FFmpeg una vez para generar el vídeo."""
        if native_binary():
            limits = media_limits()
            execute_native(
                {
                    "operation": "render_video",
                    "ffmpeg": FFMPEG_PATH,
                    "audio": str(audio.resolve()),
                    "visual": str(loop.resolve()),
                    "output": str(output.resolve()),
                    "duration": duracion,
                    "width": VIDEO_WIDTH,
                    "height": VIDEO_HEIGHT,
                    "fps": VIDEO_FPS,
                    "bitrate": VIDEO_BITRATE,
                    **limits,
                },
                timeout=limits["timeout_seconds"] + 60,
            )
            return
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

    def _texto_para_subtitulos(self) -> str:
        """Devuelve el texto del primer nivel hoja disponible para subtitular."""
        from herramientas import paths as paths_mod
        from herramientas.services.artifact_service import ultima_version_texto

        root_dir = self.ruta_proyecto.parent.parent
        for cap_dir in paths_mod.iter_niveles_hoja(self.proyecto, root_dir=root_dir):
            candidato = ultima_version_texto(cap_dir) or (cap_dir / "texto.md")
            if candidato.exists():
                return candidato.read_text(encoding="utf-8")
        return ""

    def _generar_subtitulos(self, output: Path, duracion: float) -> Path:
        """Genera un archivo SRT junto al MP4."""
        texto = self._texto_para_subtitulos()
        ruta_srt = output.with_suffix(".srt")
        if not texto:
            return ruta_srt
        srt = texto_a_srt(texto, duracion_total=duracion)
        ruta_srt.write_text(srt, encoding="utf-8")
        logger.info("Subtítulos generados: %s", ruta_srt)
        return ruta_srt

    def _detectar_audio_principal(self) -> Path | None:
        ruta_audio = self.ruta_proyecto / "distribucion" / "audio"
        if not ruta_audio.exists():
            return None
        archivos = sorted(ruta_audio.glob("*.wav"))
        if not archivos:
            archivos = sorted(ruta_audio.glob("*.mp3"))
        return archivos[0] if archivos else None


def parse_args(args: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Pipeline de Vídeo MORGENSTERN")
    parser.add_argument("--proyecto", type=str, required=True, help="Slug del proyecto.")
    parser.add_argument("--audio", type=str, help="Ruta al audio.")
    parser.add_argument("--visuales", type=str, help="Vídeo o carpeta de loops.")
    parser.add_argument("--output", type=str, help="Ruta del MP4 resultante.")
    return parser.parse_args(args)


def main() -> None:
    args = parse_args()
    pipeline = PipelineVideo(
        proyecto=args.proyecto,
        audio=Path(args.audio) if args.audio else None,
        visuales=Path(args.visuales) if args.visuales else None,
    )
    output = pipeline.renderizar(Path(args.output) if args.output else None)
    logger.info("Video renderizado: %s", output)


if __name__ == "__main__":
    main()
