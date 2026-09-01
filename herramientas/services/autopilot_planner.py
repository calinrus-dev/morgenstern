"""Planificador conversacional para el piloto automático de MORGENSTERN.

Dado un objetivo de alto nivel, genera un plan desglosado de tareas de
producción (arco, capítulo, descripción) que el AutopilotWorker puede ejecutar.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from herramientas import paths as paths_mod
from herramientas.providers import LLMClient, MockLLMClient

logger = logging.getLogger("morgenstern.autopilot_planner")


class AutopilotPlannerError(Exception):
    """Error controlado del planificador."""


def niveles_hoja_sin_texto(proyecto: str) -> list[tuple[Path, tuple[str, ...]]]:
    """Devuelve los niveles hoja del proyecto que aún no tienen texto versionado.

    Un nivel se considera producido si su carpeta contiene algún
    ``texto_v*.md``. La usan tanto el planificador conversacional como el
    CLI headless para no reescribir niveles ya producidos.
    """
    pendientes: list[tuple[Path, tuple[str, ...]]] = []
    for ruta, slugs in paths_mod.iter_niveles_hoja_con_slugs(proyecto):
        if not slugs:
            continue
        if not list(ruta.glob("texto_v*.md")):
            pendientes.append((ruta, slugs))
    return pendientes


class AutopilotPlanner:
    """Genera planes de producción a partir de un objetivo natural."""

    SYSTEM_PROMPT = (
        "Eres un planificador editorial de MORGENSTERN. "
        "Tu trabajo es desglosar un objetivo de producción en tareas concretas. "
        "Devuelve ÚNICAMENTE un JSON válido con esta estructura exacta:\n\n"
        '{"tareas": ['
        '  {"arco": "slug_arco", "capitulo": "slug_capitulo", "descripcion": "acción a realizar"}'
        "]}\n\n"
        "Reglas:\n"
        "- Usa los slugs exactos de arcos y capítulos del contexto proporcionado.\n"
        "- Si el objetivo implica crear nuevo contenido, elige el arco/capítulo adecuado.\n"
        "- La descripción debe ser breve y accionable.\n"
        "- No incluyas texto fuera del JSON."
    )

    def __init__(self, proyecto: str, llm_client: LLMClient | None = None) -> None:
        self.proyecto = proyecto
        self.llm_client = llm_client

    async def planificar(self, objetivo: str) -> list[dict[str, Any]]:
        """Genera una lista de tareas a partir del objetivo."""
        contexto = self._construir_contexto()
        prompt = (
            f"{contexto}\n\n"
            f"Objetivo del autor: {objetivo}\n\n"
            "Genera el plan de tareas en el formato JSON requerido."
        )

        if self.llm_client is None:
            return self._plan_por_defecto(objetivo)

        try:
            respuesta = await self.llm_client.generate(self.SYSTEM_PROMPT, prompt)
        except Exception as exc:
            logger.warning("LLM no disponible para planificación: %s", exc)
            return self._plan_por_defecto(objetivo)

        return self._parsear_plan(respuesta.texto)

    def _construir_contexto(self) -> str:
        """Construye un resumen de la estructura actual del proyecto."""
        lineas: list[str] = [f"Proyecto: {self.proyecto}", ""]
        niveles = list(paths_mod.iter_niveles_hoja_con_slugs(self.proyecto))
        if niveles:
            lineas.append("Niveles hoja existentes:")
            for _ruta, slugs in niveles:
                lineas.append(f"- {' / '.join(slugs)}")
        else:
            lineas.append("No hay niveles creados todavía.")

        base = paths_mod.ruta_proyecto(self.proyecto)
        ruta_personajes = base / "personajes"
        if ruta_personajes.exists():
            personajes = [p.name for p in ruta_personajes.iterdir() if p.is_dir()]
            if personajes:
                lineas.extend(["", "Personajes existentes:"])
                for nombre in sorted(personajes):
                    lineas.append(f"- {nombre}")
        return "\n".join(lineas)

    def _parsear_plan(self, texto: str) -> list[dict[str, Any]]:
        """Extrae el JSON de tareas de la respuesta del LLM."""
        # Buscar bloque JSON si el modelo lo envuelve en markdown.
        if "```json" in texto:
            texto = texto.split("```json")[1].split("```")[0]
        elif "```" in texto:
            texto = texto.split("```")[1].split("```")[0]
        texto = texto.strip()
        try:
            data = json.loads(texto)
        except json.JSONDecodeError as exc:
            logger.warning("Respuesta del planificador no es JSON válido: %s", exc)
            return []

        tareas = data.get("tareas", []) if isinstance(data, dict) else []
        if not isinstance(tareas, list):
            return []

        resultado: list[dict[str, Any]] = []
        for tarea in tareas:
            if not isinstance(tarea, dict):
                continue
            arco = str(tarea.get("arco", "")).strip()
            capitulo = str(tarea.get("capitulo", "")).strip()
            descripcion = str(tarea.get("descripcion", "")).strip()
            if arco and capitulo:
                resultado.append(
                    {"arco": arco, "capitulo": capitulo, "descripcion": descripcion}
                )
        return resultado

    def _plan_por_defecto(self, objetivo: str) -> list[dict[str, Any]]:
        """Plan de emergencia que recorre niveles hoja sin texto."""
        tareas: list[dict[str, Any]] = []
        for _ruta, slugs in niveles_hoja_sin_texto(self.proyecto):
            tareas.append(
                {
                    "arco": slugs[0],
                    "capitulo": slugs[-1],
                    "descripcion": objetivo or "Redactar capítulo",
                }
            )
        return tareas


class AutopilotPlannerMock(AutopilotPlanner):
    """Planificador de prueba que nunca llama a red."""

    def __init__(self, proyecto: str, *, tareas: list[dict[str, Any]] | None = None) -> None:
        super().__init__(proyecto, llm_client=MockLLMClient())
        self._tareas = tareas or []

    async def planificar(self, objetivo: str) -> list[dict[str, Any]]:
        return list(self._tareas)
