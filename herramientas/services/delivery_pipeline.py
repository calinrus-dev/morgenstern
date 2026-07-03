"""
MORGENSTERN — Delivery Pipeline

Orquesta la exportación end-to-end de un proyecto: EPUB, audiolibro y vídeo
promocional. Cada paso se ejecuta secuencialmente; si uno falla se registra
el error y se continúa con el resto.
"""

from __future__ import annotations

import asyncio
from typing import Any

from herramientas import config
from herramientas.audio_pipeline import PipelineAudio
from herramientas.compilador import CompiladorEPUB
from herramientas.services.manifest_manager import ManifestManager
from herramientas.video_pipeline import PipelineVideo


class DeliveryPipeline:
    """Pipeline de entrega end-to-end: EPUB + audio + vídeo."""

    def __init__(
        self,
        proyecto: str,
        titulo: str | None = None,
        autor: str = "MORGENSTERN",
    ):
        self.proyecto = proyecto
        self.titulo = titulo or proyecto
        self.autor = autor
        self.ruta_distribucion = config.ROOT_DIR / "proyectos" / proyecto / "distribucion"
        self.manifest_manager = ManifestManager(proyecto)
        self.resultado: dict[str, Any] = {
            "proyecto": proyecto,
            "ok": False,
            "epub": None,
            "audio": None,
            "video": None,
        }

    async def exportar(self) -> dict[str, Any]:
        """Ejecuta la exportación completa y devuelve el estado de cada paso."""
        await self._compilar_epub()
        await self._renderizar_audio()
        await self._renderizar_video()
        self.resultado["ok"] = all(
            isinstance(self.resultado[paso], dict) and self.resultado[paso].get("ok", False)
            for paso in ("epub", "audio", "video")
        )
        return self.resultado

    async def _compilar_epub(self) -> None:
        ruta_salida = self.ruta_distribucion / "epub" / f"{self.proyecto}.epub"
        ruta_salida.parent.mkdir(parents=True, exist_ok=True)
        try:
            compilador = CompiladorEPUB(
                proyecto=self.proyecto,
                titulo=self.titulo,
                autor=self.autor,
            )
            ruta_generada = await asyncio.to_thread(
                compilador.compilar,
                ruta_salida,
                manifest_manager=self.manifest_manager,
            )
            manifest = self.manifest_manager.cargar()
            skipped = manifest.hash_epub == compilador.hash_capitulos() and ruta_salida.exists()
            self.resultado["epub"] = {
                "ok": True,
                "ruta": ruta_generada,
                "skipped": skipped,
            }
        except Exception as exc:
            self.resultado["epub"] = {
                "ok": False,
                "error": f"{type(exc).__name__}: {exc}",
            }

    async def _renderizar_audio(self) -> None:
        ruta_salida = self.ruta_distribucion / "audio"
        ruta_salida.mkdir(parents=True, exist_ok=True)
        try:
            pipeline = PipelineAudio(proyecto=self.proyecto)
            rutas = await asyncio.to_thread(
                pipeline.renderizar,
                ruta_salida,
                manifest_manager=self.manifest_manager,
            )
            self.resultado["audio"] = {"ok": True, "rutas": rutas}
        except Exception as exc:
            self.resultado["audio"] = {
                "ok": False,
                "error": f"{type(exc).__name__}: {exc}",
            }

    async def _renderizar_video(self) -> None:
        ruta_salida = self.ruta_distribucion / "video"
        ruta_salida.mkdir(parents=True, exist_ok=True)
        try:
            pipeline = PipelineVideo(proyecto=self.proyecto)
            ruta_generada = await asyncio.to_thread(
                pipeline.renderizar,
                ruta_salida / f"{self.proyecto}_trailer.mp4",
                manifest_manager=self.manifest_manager,
            )
            self.resultado["video"] = {"ok": True, "ruta": ruta_generada}
        except Exception as exc:
            self.resultado["video"] = {
                "ok": False,
                "error": f"{type(exc).__name__}: {exc}",
            }
