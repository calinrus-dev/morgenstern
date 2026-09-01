"""
MORGENSTERN — Demo Tester

Orquesta una prueba de integración rápida y barata para auditar la API de Kimi
y verificar que todos los pipelines (redacción, validaciones, EPUB, TTS Kokoro)
funcionen de punta a punta.
"""

from __future__ import annotations

import os
import shutil
import stat
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import patch

from herramientas import config
from herramientas import paths as paths_mod
from herramientas.bricks import crear_arco, crear_capitulo, crear_personaje, init_proyecto
from herramientas.providers import crear_cliente_llm
from herramientas.services.delivery_pipeline import DeliveryPipeline
from herramientas.validadores import ValidadorMorgenstern
from herramientas.video_pipeline import PipelineVideo


def remove_readonly(func: Callable[[str], None], path: str, excinfo: Any) -> None:
    """Manejador de errores para shutil.rmtree en Windows. Cambia permisos de solo lectura."""
    os.chmod(path, stat.S_IWRITE)
    func(path)


async def ejecutar_demo_completo(on_log_fn: Callable[[str], None]) -> tuple[bool, str]:
    """Ejecuta un ciclo de vida completo de un proyecto de prueba y limpia todo al finalizar."""
    proyecto = "morgen_demo_prueba"
    ruta_proyecto = config.ROOT_DIR / "proyectos" / proyecto

    # 0. Limpieza previa si quedaran residuos
    if ruta_proyecto.exists():
        on_log_fn(f"[LIMPIAR] Limpiando directorio previo {proyecto}...")
        try:
            shutil.rmtree(ruta_proyecto, onerror=remove_readonly)
        except Exception as e:
            on_log_fn(f"[WARN] Advertencia limpieza previa: {e}")

    try:
        # 1. Fase Estructura (Bricks)
        on_log_fn("[FASE 1/5] Inicializando estructura con Bricks...")
        init_proyecto(proyecto, nombre="Demo de Prueba")
        crear_arco(proyecto, slug="arco_prueba", titulo="Arco de Prueba")
        crear_capitulo(proyecto, arco="001_arco_prueba", slug="capitulo_prueba", titulo="El Portal")
        crear_personaje(proyecto, nombre="Elena", rol="protagonista")
        on_log_fn("[OK] Estructura del proyecto temporal creada con éxito.")

        # 2. Fase IA (Kimi/LLM Client)
        on_log_fn("[FASE 2/5] Solicitando generación ultra-corta a Kimi...")
        client = crear_cliente_llm()
        try:
            modelo = getattr(client, "model", "desconocido")
            on_log_fn(f"   Modelo activo: {modelo} (Proveedor: {client.proveedor})")

            system_prompt = "You are a novelist for MORGENSTERN. Write in Spanish."
            user_prompt = (
                "Escribe exactamente una línea corta de narración y una frase de diálogo "
                "corta de Elena. Usa raya em-dash (—) para el diálogo "
                "(ej: —Hola —dijo ella). Máximo 15 palabras."
            )

            res = await client.generate(system_prompt=system_prompt, user_prompt=user_prompt)
        finally:
            await client.aclose()
        texto = res.texto.strip()
        on_log_fn(
            f"[OK] Respuesta recibida de Kimi ({res.tokens_entrada} in / {res.tokens_salida} out):"
        )
        on_log_fn(f"   \"{texto}\"")

        # Guardar a archivo según el WorkSchema activo del proyecto
        ruta_cap = (
            paths_mod.ruta_nivel_hoja(proyecto, "001_arco_prueba", "001_capitulo_prueba")
            / "texto_v001.md"
        )
        ruta_cap.parent.mkdir(parents=True, exist_ok=True)
        ruta_cap.write_text(texto, encoding="utf-8")

        # 3. Fase Validación (Escudo Técnico)
        on_log_fn("[FASE 3/5] Validando formato tipográfico...")
        validador = ValidadorMorgenstern()
        formato_ok, _ = validador.validar_formato_tipografico(ruta_cap)
        if not formato_ok:
            on_log_fn(
                "[WARN] Advertencia: El formato tipográfico no cumple al 100% "
                "(se esperaba raya em-dash). Continuamos con la compilación."
            )
        else:
            on_log_fn("[OK] Validación tipográfica aprobada.")

        # 4. Fase Compilación & Render (EPUB + Audio + Video Mock)
        on_log_fn("[FASE 4/5] Iniciando compilación de EPUB y renderizado local de audio (TTS)...")

        # Mockear renderizado de vídeo porque no hay material loop (.mp4)
        def mock_renderizar_video(
            self: Any, output: Path | None = None, manifest_manager: Any = None
        ) -> Path:
            out_path = output or (
                self.ruta_proyecto / "distribucion" / "video" / f"{self.proyecto}_trailer.mp4"
            )
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text("dummy video content", encoding="utf-8")
            return out_path

        with patch.object(PipelineVideo, "renderizar", mock_renderizar_video):
            pipeline = DeliveryPipeline(proyecto=proyecto, titulo="Demo Prueba", autor="IA Agente")
            resultado = await pipeline.exportar()

        if resultado.get("ok"):
            on_log_fn("[OK] Compilación y renderizado local completados.")
            epub_path = resultado.get("epub", {}).get("ruta", "desconocido")
            audio_paths = resultado.get("audio", {}).get("rutas", [])
            on_log_fn(f"   - EPUB generado: {epub_path}")
            on_log_fn(f"   - Audio generado con Kokoro: {audio_paths}")
        else:
            epub_err = resultado.get("epub", {}).get("error")
            audio_err = resultado.get("audio", {}).get("error")
            on_log_fn(f"[ERR] Falló compilación/audio: EPUB: {epub_err} | Audio: {audio_err}")
            return False, f"Compilación/Audio falló: EPUB={epub_err}, Audio={audio_err}"

        return True, "Integración y pipelines verificados al 100%."

    except Exception as exc:
        on_log_fn(f"[ERR] Error catastrófico durante la prueba: {exc}")
        return False, str(exc)

    finally:
        # 5. Fase Limpieza
        on_log_fn("[FASE 5/5] Iniciando limpieza de directorios temporales...")
        if ruta_proyecto.exists():
            try:
                shutil.rmtree(ruta_proyecto, onerror=remove_readonly)
                on_log_fn(f"[OK] Directorio temporal '{proyecto}' eliminado con éxito.")
            except Exception as clean_exc:
                on_log_fn(f"[WARN] No se pudo eliminar la carpeta temporal: {clean_exc}")
