"""
MORGENSTERN — Orquestador Concurrente de Producción Literaria

Motor asíncrono con pool de workers nativos (asyncio.Queue).
Responsabilidades:
  - Encolar y procesar capítulos de múltiples IPs en paralelo.
  - Segmentar el contexto en capas para maximizar el prompt caching de la API.
  - Cachear la capa inmutable por proyecto (mundo + reglas duras).
  - Filtrar personajes según aparición en el borrador.
  - Ejecutar el bucle cerrado de agentes: Redactor → Auditor Narrativo → Auditor de Formato.
  - Versionar artefactos sin sobrescribir nunca el trabajo previo.
  - Registrar costes por proyecto en tiempo real.
  - Gestionar locks por capítulo y checkpoints de estado.

No uses este script para una sola llamada síncrona. Eso es desperdicio.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import logging
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# ─────────────────────────────────────────────────────────────
# CONFIGURACIÓN
# ─────────────────────────────────────────────────────────────
from herramientas import config
from herramientas import paths as paths_mod
from herramientas.providers import (
    LLMClient,
    RespuestaLLM,
    cargar_system_prompt,
    crear_cliente_llm,
)
from herramientas.services import ContextShield, siguiente_version_texto
from herramientas.services.character_filter import filtrar_personajes
from herramientas.services.lock_manager import ProjectLockError, lock_nivel
from herramientas.utils.validation import validar_slug

ROOT_DIR = config.ROOT_DIR
LOG_DIR = config.LOG_DIR
CACHE_DIR = config.CACHE_DIR
LOG_DIR.mkdir(parents=True, exist_ok=True)
CACHE_DIR.mkdir(parents=True, exist_ok=True)

logger = logging.getLogger("morgenstern")

COSTE_INPUT_USD_PER_1K = float(os.getenv("LLM_COST_INPUT_1K", "0.003"))
COSTE_OUTPUT_USD_PER_1K = float(os.getenv("LLM_COST_OUTPUT_1K", "0.009"))
MAX_INTENTOS_AUDITORIA = int(os.getenv("MAX_INTENTOS_AUDITORIA", "3"))


# ─────────────────────────────────────────────────────────────
# MODELOS DE DATOS
# ─────────────────────────────────────────────────────────────
@dataclass
class TareaProduccion:
    proyecto: str
    arco: str
    capitulo: str
    modo: str = "escritura"


@dataclass
class Artefacto:
    proyecto: str
    arco: str
    capitulo: str
    version: int
    ruta_texto: Path
    ruta_analisis: Path
    ruta_contexto: Path
    ruta_log_narrativo: Path
    ruta_log_formato: Path


# ─────────────────────────────────────────────────────────────
# MOTOR PRINCIPAL
# ─────────────────────────────────────────────────────────────
class MotorMorgenstern:
    def __init__(self, num_workers: int = 4, proveedor_llm: str | None = None):
        self.cola_tareas: asyncio.Queue[TareaProduccion | None] = asyncio.Queue()
        self.num_workers = max(1, num_workers)
        self.llm_client: LLMClient = crear_cliente_llm(proveedor_llm)
        self._context_shield = ContextShield(
            modelo=getattr(self.llm_client, "model", None),
            llm_client=self.llm_client,
        )
        self.registro_costes: dict[str, dict[str, Any]] = {}
        logger.info("Cliente LLM inicializado: %s", self.llm_client.__class__.__name__)

    # ── Observabilidad ───────────────────────────────────────
    def registrar_gasto(self, proyecto: str, tokens_in: int, tokens_out: int) -> float:
        coste = (tokens_in * COSTE_INPUT_USD_PER_1K / 1000) + (
            tokens_out * COSTE_OUTPUT_USD_PER_1K / 1000
        )

        if proyecto not in self.registro_costes:
            self.registro_costes[proyecto] = {
                "tokens_entrada": 0,
                "tokens_salida": 0,
                "dinero_quemado_usd": 0.0,
                "iteraciones": 0,
            }

        self.registro_costes[proyecto]["tokens_entrada"] += tokens_in
        self.registro_costes[proyecto]["tokens_salida"] += tokens_out
        self.registro_costes[proyecto]["dinero_quemado_usd"] += coste
        self.registro_costes[proyecto]["iteraciones"] += 1

        logger.info(
            "METRICA [%s]: +$%.4f | acumulado $%.4f | tokens in=%d out=%d",
            proyecto,
            coste,
            self.registro_costes[proyecto]["dinero_quemado_usd"],
            tokens_in,
            tokens_out,
        )
        return coste

    def _guardar_registro_costes(self) -> None:
        ruta = LOG_DIR / f"costes_{time.time_ns()}.json"
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(self.registro_costes, f, indent=2, ensure_ascii=False)
        logger.info("Registro de costes volcado en %s", ruta)

    # ── Caché de contexto inmutable ──────────────────────────
    @staticmethod
    def hash_archivos(rutas: list[Path]) -> str:
        """Calcula un hash de los contenidos de una lista de archivos."""
        h = hashlib.sha256()
        for ruta in rutas:
            if ruta.exists():
                h.update(ruta.read_bytes())
            else:
                h.update(b"__ausente__")
        return h.hexdigest()[:16]

    def _ruta_cache_inmutable(self, proyecto: str, hash_inmutable: str) -> Path:
        return CACHE_DIR / f"ctx_inmutable_{proyecto}_{hash_inmutable}.md"

    def _cargar_capa_inmutable(self, proyecto: str) -> tuple[str, list[Path]]:
        ruta_proyecto = ROOT_DIR / "proyectos" / proyecto
        archivos_inmutables: list[Path] = []

        # Setting y reglas del mundo (siempre presentes).
        for subpath in (
            "mundo/setting/genero.md",
            "mundo/setting/tono.md",
            "mundo/setting/reglas_del_mundo.md",
            "mundo/setting/tecnologia_o_magia.md",
            "mundo/eventos_pasivos.md",
        ):
            archivos_inmutables.append(ruta_proyecto / subpath)

        # Sistemas de poder (opcionales según género).
        for subpath in (
            "mundo/sistemas/magia_dura.md",
            "mundo/sistemas/poderes.md",
            "mundo/sistemas/limites.md",
        ):
            archivos_inmutables.append(ruta_proyecto / subpath)

        # Geografía y facciones.
        for subpath in (
            "mundo/geografia/facciones.md",
            "mundo/geografia/mapa/regiones.md",
            "mundo/geografia/mapa/ciudades.md",
            "mundo/geografia/mapa/rutas_y_lugares.md",
        ):
            archivos_inmutables.append(ruta_proyecto / subpath)

        hash_inm = self.hash_archivos(archivos_inmutables)
        ruta_cache = self._ruta_cache_inmutable(proyecto, hash_inm)

        if ruta_cache.exists():
            logger.debug("[Cache] Capa inmutable recuperada de %s", ruta_cache)
            return ruta_cache.read_text(encoding="utf-8"), archivos_inmutables

        partes = ["[CAPA_INMUTABLE]"]
        for ruta in archivos_inmutables:
            partes.append(self._leer(ruta))
        contenido = "\n\n".join(partes)
        ruta_cache.write_text(contenido, encoding="utf-8")
        logger.info("[Cache] Capa inmutable generada y guardada: %s", ruta_cache)
        return contenido, archivos_inmutables

    # ── Filtro inteligente de personajes ─────────────────────
    def _filtrar_personajes(self, proyecto: str, borrador: str) -> list[Path]:
        """Carga solo las fichas de personajes cuyo nombre o alias aparezcan en el borrador.

        Delega en ``services.character_filter``, la implementación única
        compartida con ``ContextBuilder`` (palabra completa con ``\\b``, mínimo
        3 caracteres, aliases y fichas modulares ficha/evolución/relaciones).
        """
        return filtrar_personajes(ROOT_DIR / "proyectos" / proyecto, borrador)

    # ── Constructor de contexto por capas ────────────────────
    def cargar_contexto_capas(self, proyecto: str, arco: str, capitulo: str) -> str:
        ruta_proyecto = ROOT_DIR / "proyectos" / proyecto
        if not ruta_proyecto.exists():
            raise FileNotFoundError(f"No existe el proyecto: {ruta_proyecto}")

        ruta_capitulo = paths_mod.ruta_nivel(proyecto, arco, capitulo, root_dir=ROOT_DIR)
        # El contenedor padre se usa para leer las capas de arco/parte/etc.
        ruta_arco = ruta_capitulo.parent.parent

        capa_inmutable, _ = self._cargar_capa_inmutable(proyecto)
        config_proyecto = self._leer(ruta_proyecto / "config_proyecto.md")
        borrador = self._leer(ruta_capitulo / "borrador.md")

        # Orden estricto de mayor a menor estabilidad para maximizar el prompt
        # caching de proveedores como Kimi/Moonshot y Anthropic. Los bloques que
        # cambian con menos frecuencia deben aparecer primero.
        partes = [capa_inmutable]
        partes.append("\n[CONFIGURACION_DEL_PROYECTO]")
        partes.append(config_proyecto)
        partes.append("\n[CAPA_DINAMICA_MACRO]")
        partes.append(self._leer(ruta_proyecto / "tension" / "curva_maestra.md"))
        partes.append(self._leer(ruta_proyecto / "linea_temporal" / "cronologia.md"))
        partes.append("\n[CAPA_ARCO]")
        partes.append(self._leer(ruta_arco / "resumen_arco.md"))
        partes.append(self._leer(ruta_arco / "curva_tension.md"))
        partes.append(self._leer(ruta_arco / "objetivos.md"))
        partes.append("\n[CAPA_CAPITULO]")
        partes.append(self._leer(ruta_capitulo / "resumen_capitulo.md"))

        # Personajes filtrados por aparición en el borrador.
        rutas_personajes = self._filtrar_personajes(proyecto, borrador)
        for ruta in rutas_personajes:
            partes.append(self._leer(ruta))

        partes.append("\n[CAPA_TRABAJO]")
        partes.append(borrador)
        partes.append(self._leer(ruta_capitulo / "cambios_cliente.txt"))

        return "\n\n".join(partes)

    @staticmethod
    def _leer(ruta: Path) -> str:
        if ruta.exists():
            return f"<!-- {ruta.name} -->\n" + ruta.read_text(encoding="utf-8")
        return f"<!-- {ruta.name} [AUSENTE] -->\n"

    # ── Locks por capítulo ───────────────────────────────────
    # Se delega en ``services.lock_manager.lock_nivel`` (filelock), que ya
    # implementa recuperación de locks huérfanos vía metadatos con PID y no
    # crea el directorio del capítulo solo para consultar el lock. El lock
    # vive en ``proyectos/<slug>/.agentes/locks/<arco>_<capitulo>.lock``.
    @staticmethod
    def _lock_capitulo(proyecto: str, arco: str, capitulo: str) -> Any:
        # timeout=0.0: si el lock está ocupado se omite la tarea de inmediato
        # (semántica histórica del orquestador), reintentando una única vez
        # solo si el lock pertenece a un proceso muerto (huérfano).
        return lock_nivel(proyecto, arco, capitulo, timeout=0.0)

    # ── Checkpoints ──────────────────────────────────────────
    # Un archivo por capítulo para eliminar condiciones de carrera entre workers.
    def _ruta_checkpoint(self, proyecto: str, arco: str, capitulo: str) -> Path:
        checkpoint_id = f"{arco}_{capitulo}"
        ruta = (
            ROOT_DIR / "proyectos" / proyecto / ".agentes" / "checkpoints" / f"{checkpoint_id}.json"
        )
        ruta.parent.mkdir(parents=True, exist_ok=True)
        return ruta

    def _guardar_checkpoint(
        self, proyecto: str, arco: str, capitulo: str, estado: str, version: int
    ) -> None:
        ruta = self._ruta_checkpoint(proyecto, arco, capitulo)
        data = {
            "proyecto": proyecto,
            "arco": arco,
            "capitulo": capitulo,
            "estado": estado,
            "version": version,
            "timestamp": time.time_ns(),
        }
        ruta.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    # ── API de agentes ───────────────────────────────────────
    async def llamar_api_llm(self, prompt_trabajo: str, agente: str) -> RespuestaLLM:
        """Llama al LLM con el system prompt del agente solicitado."""
        system_prompt = cargar_system_prompt(agente, root_dir=ROOT_DIR)
        prompt_protegido = self._context_shield.proteger_texto(prompt_trabajo)
        return await self.llm_client.generate(system_prompt, prompt_protegido)

    @staticmethod
    def _veredicto_aprobado(texto: str) -> bool:
        """Parsea el veredicto del auditor de forma robusta.

        Se considera APROBADO solo si el texto contiene "APROBADO" y NO
        contiene marcas de rechazo ("NO APROBADO" o "RECHAZADO"), todo en
        comparación case-insensitive. Así, "NO APROBADO" nunca cuenta como
        aprobación aunque contenga la subcadena "APROBADO".
        """
        upper = texto.upper()
        if "NO APROBADO" in upper or "RECHAZADO" in upper:
            return False
        return "APROBADO" in upper

    # ── Bucle cerrado de agentes ─────────────────────────────
    async def procesar_ciclo_capitulo(
        self,
        proyecto: str,
        arco: str,
        capitulo: str,
        contexto_base: str,
        skip_auditoria: bool = False,
    ) -> tuple[str, list[RespuestaLLM], RespuestaLLM] | None:
        """
        Ejecuta Redactor → Auditor Narrativo en bucle (max 3 intentos)
        y finalmente Auditor de Formato.
        Devuelve (texto_final, logs_auditoria_narrativa, log_auditoria_formato) o None si encalla.
        """
        capitulo_id = f"{arco}_{capitulo}"
        intentos = 0
        feedback_auditoria = ""
        logs_narrativos: list[RespuestaLLM] = []

        while intentos < MAX_INTENTOS_AUDITORIA:
            intentos += 1
            logger.info(
                "[Ciclo] %s :: %s | Redactor intento %d/%d",
                proyecto,
                capitulo_id,
                intentos,
                MAX_INTENTOS_AUDITORIA,
            )

            prompt_redactor = contexto_base
            if feedback_auditoria:
                prompt_redactor += (
                    "\n\n[ALERTA - RECHAZO ANTERIOR]: "
                    "Corrige imperativamente estos errores detectados por el auditor:\n"
                    f"{feedback_auditoria}"
                )

            resp_redactor = await self.llamar_api_llm(prompt_redactor, "redactor")
            self.registrar_gasto(
                proyecto, resp_redactor.tokens_entrada, resp_redactor.tokens_salida
            )

            if skip_auditoria:
                logger.info("[Ciclo] %s :: %s | Auditoria omitida (skip)", proyecto, capitulo_id)
                log_formato_mock = RespuestaLLM(
                    texto=resp_redactor.texto, tokens_entrada=0, tokens_salida=0, modelo="skip"
                )
                return resp_redactor.texto, logs_narrativos, log_formato_mock

            logger.info(
                "[Ciclo] %s :: %s | Auditor narrativo intento %d",
                proyecto,
                capitulo_id,
                intentos,
            )
            resp_auditoria = await self.llamar_api_llm(resp_redactor.texto, "auditor_narrativo")
            logs_narrativos.append(resp_auditoria)
            self.registrar_gasto(
                proyecto, resp_auditoria.tokens_entrada, resp_auditoria.tokens_salida
            )

            if self._veredicto_aprobado(resp_auditoria.texto):
                logger.info(
                    "[Ciclo] %s :: %s | Auditoria narrativa APROBADA",
                    proyecto,
                    capitulo_id,
                )
                break

            feedback_auditoria = re.sub(
                r"RECHAZADO", "", resp_auditoria.texto, flags=re.IGNORECASE
            ).strip()
            logger.warning(
                "[Ciclo] %s :: %s | Auditoria narrativa RECHAZADA. Reintentando...",
                proyecto,
                capitulo_id,
            )

        if intentos >= MAX_INTENTOS_AUDITORIA and not self._veredicto_aprobado(
            logs_narrativos[-1].texto
        ):
            logger.error(
                "[Ciclo] %s :: %s | Capitulo ENCALLADO. Requiere supervision humana.",
                proyecto,
                capitulo_id,
            )
            return None

        logger.info(
            "[Ciclo] %s :: %s | Auditor de formato final",
            proyecto,
            capitulo_id,
        )
        resp_formato = await self.llamar_api_llm(resp_redactor.texto, "auditor_formato")
        self.registrar_gasto(proyecto, resp_formato.tokens_entrada, resp_formato.tokens_salida)

        # El auditor de formato puede devolver el texto corregido o solo el veredicto.
        # Separamos limpiamente la primera línea (veredicto) del resto (texto pulido)
        # para no inyectar metatexto en el manuscrito final.
        texto_final = self._aplicar_correcciones_formato(resp_redactor.texto, resp_formato.texto)

        return texto_final, logs_narrativos, resp_formato

    @staticmethod
    def _aplicar_correcciones_formato(texto_redactor: str, texto_formato: str) -> str:
        """Aplica las correcciones del auditor de formato sin contaminar el manuscrito."""
        lineas = texto_formato.splitlines()
        veredicto = lineas[0].strip() if lineas else ""

        if not MotorMorgenstern._veredicto_aprobado(veredicto):
            return texto_redactor

        texto_limpio = "\n".join(lineas[1:]).strip()
        # Eliminamos cualquier metatexto residual del auditor.
        texto_limpio = re.sub(r"\bAPROBADO\b", "", texto_limpio, flags=re.IGNORECASE).strip()

        if not texto_limpio:
            return texto_redactor

        # Heurísticas para detectar si el auditor devolvió un informe técnico
        # en lugar del manuscrito corregido.
        es_reporte_tecnico = (
            re.match(r"^[-*]\s", texto_limpio) is not None
            or re.match(r"^\d+\.\s", texto_limpio) is not None
            or "# " not in texto_limpio
        )
        if es_reporte_tecnico:
            return texto_redactor

        if len(texto_limpio) > len(texto_redactor) * 0.5:
            return texto_limpio
        return texto_redactor

    # ── Worker ───────────────────────────────────────────────
    async def worker(self, worker_id: int) -> None:
        while True:
            tarea = await self.cola_tareas.get()
            if tarea is None:
                self.cola_tareas.task_done()
                break

            proyecto, arco, capitulo = tarea.proyecto, tarea.arco, tarea.capitulo
            capitulo_id = f"{arco}_{capitulo}"
            logger.info("[Worker-%d] Iniciando %s :: %s", worker_id, proyecto, capitulo_id)

            lock = self._lock_capitulo(proyecto, arco, capitulo)
            try:
                async with lock.aacquire(task_id=capitulo_id):
                    try:
                        await self.procesar_capitulo(proyecto, arco, capitulo, tarea.modo)
                    except Exception as exc:
                        logger.exception(
                            "[Worker-%d] ERROR CRITICO en %s :: %s: %s",
                            worker_id,
                            proyecto,
                            capitulo_id,
                            exc,
                        )
                        self._guardar_checkpoint(proyecto, arco, capitulo, "ERROR", 0)
            except ProjectLockError:
                logger.warning(
                    "[Worker-%d] %s :: %s YA ESTA EN PROCESO. Se omite.",
                    worker_id,
                    proyecto,
                    capitulo_id,
                )
            finally:
                self.cola_tareas.task_done()

    async def procesar_capitulo(
        self, proyecto: str, arco: str, capitulo: str, modo: str, skip_auditoria: bool = False
    ) -> None:
        """Procesa un nivel hoja completo: contexto, ciclo de agentes y artefacto.

        API pública del motor para que las capas superiores (p. ej.
        ``ApplicationService``) no dependan de métodos privados.
        """
        self._guardar_checkpoint(proyecto, arco, capitulo, "EN_PROCESO", 0)
        capitulo_id = f"{arco}_{capitulo}"

        contexto = self.cargar_contexto_capas(proyecto, arco, capitulo)
        tokens_estimados_in = len(contexto.encode("utf-8")) // 4
        logger.info(
            "[Contexto] %s :: %s | tokens estimados entrada: %d",
            proyecto,
            capitulo_id,
            tokens_estimados_in,
        )

        if modo == "reescritura":
            # Modo quirurgico: usa client_injector.
            from herramientas.client_injector import ClientInjector

            injector = ClientInjector(proyecto, arco, capitulo)
            ruta = await injector.inyectar()
            logger.info("[Worker] Reescritura quirurgica guardada en %s", ruta)
            self._guardar_checkpoint(proyecto, arco, capitulo, "COMPLETADO", 0)
            return

        resultado = await self.procesar_ciclo_capitulo(
            proyecto, arco, capitulo, contexto, skip_auditoria=skip_auditoria
        )
        if resultado is None:
            self._guardar_checkpoint(proyecto, arco, capitulo, "ENCALLADO", 0)
            return

        texto_final, logs_narrativos, log_formato = resultado
        artefacto = self._guardar_artefacto(
            proyecto,
            arco,
            capitulo,
            texto_final,
            contexto,
            logs_narrativos,
            log_formato,
        )
        self._guardar_checkpoint(proyecto, arco, capitulo, "COMPLETADO", artefacto.version)

        logger.info(
            "[Worker] %s :: %s finalizado. Artefacto: %s",
            proyecto,
            capitulo_id,
            artefacto.ruta_texto,
        )

    # Alias legacy por compatibilidad con callers/tests previos.
    _procesar_capitulo = procesar_capitulo

    @staticmethod
    def _extraer_resumen_capitulo(texto: str) -> str | None:
        """Extrae el bloque de resumen generado por el redactor."""
        marker = "<!-- RESUMEN_CAPITULO -->"
        idx = texto.find(marker)
        if idx == -1:
            return None
        return texto[idx + len(marker) :].strip()

    def _guardar_artefacto(
        self,
        proyecto: str,
        arco: str,
        capitulo: str,
        texto: str,
        contexto: str,
        logs_narrativos: list[RespuestaLLM],
        log_formato: RespuestaLLM,
    ) -> Artefacto:
        ruta_salida = paths_mod.ruta_nivel_hoja(proyecto, arco, capitulo, root_dir=ROOT_DIR)
        ruta_salida.mkdir(parents=True, exist_ok=True)
        capitulo_id = f"{arco}_{capitulo}"
        # Versionado secuencial unificado con ArtifactService. Las versiones
        # legacy con time.time_ns() se respetan y la siguiente continúa desde
        # el máximo entero existente.
        version = siguiente_version_texto(ruta_salida)

        # Extraer y guardar resumen aislado en la carpeta del capítulo.
        resumen = self._extraer_resumen_capitulo(texto)
        if resumen:
            (ruta_salida / "resumen_capitulo.md").write_text(
                f"# Resumen generado — {capitulo_id}\n\n{resumen}",
                encoding="utf-8",
            )
            # Limpiar el bloque de resumen del texto principal de la novela.
            marker = "<!-- RESUMEN_CAPITULO -->"
            idx = texto.find(marker)
            if idx != -1:
                texto = texto[:idx].strip()

        ruta_texto = ruta_salida / f"texto_v{version:03d}.md"
        ruta_texto.write_text(texto, encoding="utf-8")

        ruta_analisis = ruta_salida / f"analisis_ritmo_v{version}.md"
        ruta_analisis.write_text(
            f"# Analisis de Ritmo :: {capitulo_id} (v{version})\n\n"
            "Placeholder del Auditor Narrativo.\n",
            encoding="utf-8",
        )

        ruta_contexto = ruta_salida / f"contexto_enviado_v{version}.md"
        ruta_contexto.write_text(contexto, encoding="utf-8")

        ruta_log_narrativo = ruta_salida / f"log_auditoria_narrativa_v{version}.md"
        contenido_log_narrativo = "\n\n---\n\n".join(
            f"## Iteracion {i + 1}\n\n{log.texto}" for i, log in enumerate(logs_narrativos)
        )
        ruta_log_narrativo.write_text(contenido_log_narrativo, encoding="utf-8")

        ruta_log_formato = ruta_salida / f"log_auditoria_formato_v{version}.md"
        ruta_log_formato.write_text(log_formato.texto, encoding="utf-8")

        return Artefacto(
            proyecto=proyecto,
            arco=arco,
            capitulo=capitulo,
            version=version,
            ruta_texto=ruta_texto,
            ruta_analisis=ruta_analisis,
            ruta_contexto=ruta_contexto,
            ruta_log_narrativo=ruta_log_narrativo,
            ruta_log_formato=ruta_log_formato,
        )

    # ── Arranque de la fábrica ───────────────────────────────
    async def iniciar_linea_de_montaje(self, tareas: list[TareaProduccion]) -> None:
        if not tareas:
            logger.warning("No hay ordenes de produccion. La fabrica no arranca.")
            return

        for tarea in tareas:
            await self.cola_tareas.put(tarea)

        workers = [asyncio.create_task(self.worker(i)) for i in range(self.num_workers)]
        await self.cola_tareas.join()

        for _ in workers:
            await self.cola_tareas.put(None)
        await asyncio.gather(*workers, return_exceptions=True)

        self._guardar_registro_costes()
        logger.info("Línea de montaje completada. Workers apagados.")


# ─────────────────────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────────────────────
def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Orquestador MORGENSTERN")
    parser.add_argument("--proyecto", type=validar_slug, required=True, help="Slug del proyecto.")
    parser.add_argument("--arco", type=str, default="001_genesis", help="Slug del arco narrativo.")
    parser.add_argument(
        "--capitulo", type=str, default="001_despertar", help="Identificador del capitulo."
    )
    parser.add_argument(
        "--workers", type=int, default=int(os.getenv("ORQUESTADOR_WORKERS", "4")), help="Workers."
    )
    parser.add_argument(
        "--modo",
        type=str,
        default="escritura",
        choices=["escritura", "reescritura", "auditoria"],
        help="Modo de procesamiento.",
    )
    parser.add_argument(
        "--cantidad", type=int, default=1, help="Repetir la misma orden N veces (simulacion)."
    )
    parser.add_argument(
        "--proveedor",
        type=str,
        default=os.getenv("LLM_PROVIDER", "kimi"),
        choices=["kimi", "openai", "mock"],
        help="Proveedor de LLM.",
    )
    return parser.parse_args()


def main() -> None:
    args = _parse_args()

    tareas = [
        TareaProduccion(
            proyecto=args.proyecto,
            arco=args.arco,
            capitulo=args.capitulo,
            modo=args.modo,
        )
        for _ in range(args.cantidad)
    ]

    motor = MotorMorgenstern(num_workers=args.workers, proveedor_llm=args.proveedor)
    asyncio.run(motor.iniciar_linea_de_montaje(tareas))

    logger.info("Resumen final de costes:")
    for proyecto, datos in motor.registro_costes.items():
        logger.info(
            "  %s: $%.4f | in=%d | out=%d | iter=%d",
            proyecto,
            datos["dinero_quemado_usd"],
            datos["tokens_entrada"],
            datos["tokens_salida"],
            datos["iteraciones"],
        )


if __name__ == "__main__":
    main()
