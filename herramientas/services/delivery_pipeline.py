"""MORGENSTERN — Delivery Pipeline

Orquesta la exportación end-to-end de un proyecto: EPUB, audiolibro y vídeo
promocional. Cada paso se ejecuta secuencialmente; si uno falla se registra
el error y se continúa con el resto.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from herramientas import config
from herramientas import paths as paths_mod
from herramientas.audio_pipeline import PipelineAudio
from herramientas.compilador import CompiladorEPUB
from herramientas.services.artifact_service import ultima_version_texto, versiones_texto
from herramientas.services.canon_guard import preauditar_nivel
from herramientas.services.manifest_manager import ManifestManager
from herramientas.services.models import DistributionManifest
from herramientas.services.telemetry import get_collector
from herramientas.video_pipeline import PipelineVideo

logger = logging.getLogger("morgenstern.services.delivery_pipeline")


class DeliveryPipelineError(ValueError):
    """Error controlado de configuración del pipeline de entrega."""


class DeliveryPipeline:
    """Pipeline de entrega end-to-end: EPUB + audio + vídeo."""

    def __init__(
        self,
        proyecto: str,
        titulo: str | None = None,
        autor: str = "MORGENSTERN",
        *,
        descripcion: str | None = None,
        serie: str | None = None,
        numero_tomo: str | None = None,
        editorial: str | None = None,
        isbn: str | None = None,
        derechos: str | None = None,
        fecha_publicacion: str | None = None,
        skip_validacion: bool = False,
        force: bool = False,
        slugs: tuple[str, ...] | None = None,
    ):
        self.proyecto = proyecto
        self.force = force
        self.slugs = slugs or ()
        self.titulo = titulo or proyecto
        self.autor = autor
        self.metadatos_epub = {
            "descripcion": descripcion,
            "serie": serie,
            "numero_tomo": numero_tomo,
            "editorial": editorial,
            "isbn": isbn,
            "derechos": derechos,
            "fecha_publicacion": fecha_publicacion,
        }
        self.skip_validacion = skip_validacion
        self.ruta_distribucion = config.ROOT_DIR / "proyectos" / proyecto / "distribucion"
        self.manifest_manager = ManifestManager(proyecto)
        self.resultado: dict[str, Any] = {
            "proyecto": proyecto,
            "ok": False,
            "epub": None,
            "audio": None,
            "video": None,
            "validacion": None,
        }

    async def exportar(
        self, formatos: set[str] | None = None
    ) -> dict[str, Any]:
        """Ejecuta la exportación y devuelve el estado de cada paso."""
        inicio = time.perf_counter()
        formatos = set(formatos or {"epub", "audio", "video"})

        if self.slugs and (formatos - {"epub"}):
            raise DeliveryPipelineError(
                "--slugs solo es compatible con formato 'epub'."
            )

        if self.force:
            self.manifest_manager.ruta.unlink(missing_ok=True)
            logger.info("[Pipeline] Modo force: manifest de caché invalidado.")

        if not self.skip_validacion:
            await self._validar_calidad(formatos)
            validacion = self.resultado.get("validacion")
            if validacion and not validacion.get("ok", True):
                self.resultado["ok"] = False
                return self.resultado

        coros: list[Any] = []
        if "epub" in formatos:
            coros.append(self._compilar_epub())
        if "audio" in formatos:
            coros.append(self._renderizar_audio())
        if "video" in formatos:
            coros.append(self._renderizar_video())
        await asyncio.gather(*coros, return_exceptions=True)

        pasos_solicitados = [p for p in ("epub", "audio", "video") if p in formatos]
        self.resultado["ok"] = all(
            isinstance(self.resultado[paso], dict) and self.resultado[paso].get("ok", False)
            for paso in pasos_solicitados
        )
        duracion = time.perf_counter() - inicio
        get_collector().record_pipeline(duracion)
        return self.resultado

    async def _validar_calidad(self, formatos: set[str]) -> None:
        """Ejecuta CanonGuard y MultiAgentAuditor antes de exportar."""
        import json
        import os
        from datetime import UTC, datetime

        from herramientas.services.multi_agent_audit import MultiAgentAuditor

        usar_canon = os.getenv("MORGENSTERN_USE_CANON_GUARD", "").lower() == "true"
        usar_audit = (
            os.getenv("MORGENSTERN_USE_MULTI_AGENT_AUDIT", "").lower() == "true"
        )

        if not usar_canon and not usar_audit:
            return

        reporte: dict[str, Any] = {"ok": True, "fallos": []}
        niveles = list(paths_mod.iter_niveles_hoja_con_slugs(self.proyecto))
        if not niveles:
            return

        for cap_dir, slugs in niveles:
            versiones = versiones_texto(cap_dir)
            ruta_texto = versiones[-1] if versiones else cap_dir / "texto.md"
            if not ruta_texto.exists():
                continue
            contenido = ruta_texto.read_text(encoding="utf-8")

            if usar_canon:
                canon = preauditar_nivel(self.proyecto, *slugs, texto=contenido)
                if not canon.ok:
                    reporte["ok"] = False
                    for fallo in canon.fallos:
                        reporte["fallos"].append(
                            {
                                "tipo": f"canon:{fallo.tipo}",
                                "descripcion": fallo.descripcion,
                                "fuente": fallo.fuente,
                                "slugs": list(slugs),
                            }
                        )

            if usar_audit:
                llm_client = None
                try:
                    from herramientas.providers import crear_cliente_llm

                    llm_client = crear_cliente_llm()
                    auditor = MultiAgentAuditor(
                        llm_client=llm_client,
                        proyecto=self.proyecto,
                        slugs=slugs,
                    )
                    resultado = await auditor.auditar(contenido)
                    if not resultado.aprobado:
                        reporte["ok"] = False
                        for fallo_audit in resultado.fallos:
                            reporte["fallos"].append(
                                {
                                    "tipo": "audit:editorial",
                                    "descripcion": fallo_audit,
                                    "slugs": list(slugs),
                                }
                            )
                except Exception as exc:
                    reporte["ok"] = False
                    reporte["fallos"].append(
                        {
                            "tipo": "audit:error",
                            "descripcion": str(exc),
                            "slugs": list(slugs),
                        }
                    )
                finally:
                    if llm_client is not None:
                        await llm_client.aclose()

        self.resultado["validacion"] = reporte
        if not reporte["ok"]:
            self.resultado["epub"] = {
                "ok": False,
                "error": "Validación de calidad fallida; usa --skip-validacion para forzar.",
            }
            self.resultado["audio"] = {
                "ok": False,
                "error": "Validación de calidad fallida; usa --skip-validacion para forzar.",
            }
            self.resultado["video"] = {
                "ok": False,
                "error": "Validación de calidad fallida; usa --skip-validacion para forzar.",
            }

        # Persistir reporte
        self.ruta_distribucion.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
        ruta_reporte = self.ruta_distribucion / f"validacion_{timestamp}.json"
        ruta_reporte.write_text(
            json.dumps(reporte, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _hash_por_capitulo(
        self, compilador: CompiladorEPUB
    ) -> tuple[dict[str, str], dict[str, list[str]]]:
        """Calcula hashes por capítulo y grafo de dependencias estructurales."""
        hash_por_capitulo: dict[str, str] = {}
        slugs_por_nivel: list[tuple[str, ...]] = []
        root_dir = config.ROOT_DIR
        for ruta_nivel, slugs in paths_mod.iter_niveles_hoja_con_slugs(
            self.proyecto, root_dir=root_dir
        ):
            if not slugs:
                continue
            nivel_id = "/".join(slugs)
            slugs_por_nivel.append(slugs)
            ultima = ultima_version_texto(ruta_nivel)
            ruta_texto = ultima if ultima is not None else ruta_nivel / "texto.md"
            if ruta_texto.exists():
                hash_por_capitulo[nivel_id] = self.manifest_manager.hash_archivo(ruta_texto) or ""
        grafo = self.manifest_manager.construir_grafo(slugs_por_nivel)
        return hash_por_capitulo, grafo

    async def _compilar_epub(self) -> None:
        sufijo = f"_{'_'.join(self.slugs)}" if self.slugs else ""
        ruta_salida = self.ruta_distribucion / "epub" / f"{self.proyecto}{sufijo}.epub"
        ruta_salida.parent.mkdir(parents=True, exist_ok=True)
        try:
            compilador = CompiladorEPUB(
                proyecto=self.proyecto,
                titulo=self.titulo,
                autor=self.autor,
                descripcion=self.metadatos_epub.get("descripcion"),
                serie=self.metadatos_epub.get("serie"),
                numero_tomo=self.metadatos_epub.get("numero_tomo"),
                editorial=self.metadatos_epub.get("editorial"),
                isbn=self.metadatos_epub.get("isbn"),
                derechos=self.metadatos_epub.get("derechos"),
                fecha_publicacion=self.metadatos_epub.get("fecha_publicacion"),
                slugs=self.slugs or None,
            )
            hash_fuentes = compilador.hash_fuentes()
            hash_por_capitulo, grafo = self._hash_por_capitulo(compilador)

            # Snapshot atómico del estado previo: invalida la caché si hay
            # niveles desactualizados y captura el hash anterior para decidir
            # ``skipped`` contra el estado real previo al paso.
            estado_previo: dict[str, Any] = {}

            def _invalidar_si_desactualizado(manifest: DistributionManifest) -> None:
                estado_previo["hash_epub"] = manifest.hash_epub
                desactualizados = self.manifest_manager.niveles_desactualizados(
                    manifest, hash_por_capitulo
                )
                estado_previo["desactualizados"] = desactualizados
                if desactualizados:
                    manifest.hash_epub = None

            self.manifest_manager.actualizar_bajo_lock(_invalidar_si_desactualizado)
            desactualizados: set[str] = estado_previo["desactualizados"]
            if desactualizados:
                logger.info(
                    "[EPUB] Niveles desactualizados por dependencias: %s",
                    sorted(desactualizados),
                )

            skipped = (
                not desactualizados
                and estado_previo["hash_epub"] == hash_fuentes
                and ruta_salida.exists()
            )
            ruta_generada = await asyncio.to_thread(
                compilador.compilar,
                ruta_salida,
                manifest_manager=self.manifest_manager,
            )

            def _registrar_epub(manifest: DistributionManifest) -> None:
                self.manifest_manager.actualizar(
                    manifest,
                    hash_por_nivel=hash_por_capitulo,
                    hash_epub=hash_fuentes,
                    grafo_dependencias=grafo,
                )

            self.manifest_manager.actualizar_bajo_lock(_registrar_epub)
            logger.info(
                "[EPUB] %s (hash=%s...)",
                "usando caché" if skipped else "regenerado",
                hash_fuentes[:16],
            )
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
            hash_audio = pipeline.hash_fuentes()
            # Snapshot previo al paso para que ``skipped`` refleje la caché real.
            hash_audio_previo = self.manifest_manager.cargar().hash_audio
            rutas = await asyncio.to_thread(
                pipeline.renderizar,
                ruta_salida,
                manifest_manager=self.manifest_manager,
            )
            skipped = (
                hash_audio_previo == hash_audio
                and bool(rutas)
                and all(r.exists() for r in rutas)
            )

            def _registrar_audio(manifest: DistributionManifest) -> None:
                self.manifest_manager.actualizar(manifest, hash_audio=hash_audio)

            self.manifest_manager.actualizar_bajo_lock(_registrar_audio)
            logger.info(
                "[Audio] %s (hash=%s...)",
                "usando caché" if skipped else "regenerado",
                hash_audio[:16] if hash_audio else "none",
            )
            self.resultado["audio"] = {
                "ok": True,
                "rutas": rutas,
                "skipped": skipped,
            }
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
            hash_video = pipeline.hash_fuentes()
            # Snapshot previo al paso para que ``skipped`` refleje la caché real.
            hash_video_previo = self.manifest_manager.cargar().hash_video
            ruta_generada = await asyncio.to_thread(
                pipeline.renderizar,
                ruta_salida / f"{self.proyecto}_trailer.mp4",
                manifest_manager=self.manifest_manager,
            )
            skipped = (
                hash_video_previo == hash_video
                and ruta_generada.exists()
            )

            def _registrar_video(manifest: DistributionManifest) -> None:
                self.manifest_manager.actualizar(manifest, hash_video=hash_video)

            self.manifest_manager.actualizar_bajo_lock(_registrar_video)
            logger.info(
                "[Video] %s (hash=%s...)",
                "usando caché" if skipped else "regenerado",
                hash_video[:16] if hash_video else "none",
            )
            self.resultado["video"] = {
                "ok": True,
                "ruta": ruta_generada,
                "skipped": skipped,
            }
        except Exception as exc:
            self.resultado["video"] = {
                "ok": False,
                "error": f"{type(exc).__name__}: {exc}",
            }
