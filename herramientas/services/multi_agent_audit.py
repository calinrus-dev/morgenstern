"""
Auditoría multi-agente de MORGENSTERN.

Coordina un panel de tres especialistas (estilo, canon, estructura) y un
editor jefe que emite un veredicto binario en dos rondas máximo.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from herramientas.providers import LLMClient

logger = logging.getLogger("morgenstern.multi_agent_audit")


class MultiAgentAuditError(Exception):
    """Error controlado de la auditoría multi-agente."""


@dataclass
class SpecialistVerdict:
    """Veredicto de un auditor especialista."""

    especialista: str
    aprobado: bool
    fallos: list[str]
    gravedad: str


@dataclass
class MultiAgentAuditResult:
    """Resultado final del panel de especialistas."""

    aprobado: bool
    fallos: list[str]
    metadata: dict[str, Any]


class MultiAgentAuditor:
    """Panel de especialistas para auditoría editorial de un nivel hoja.

    El nivel se identifica mediante ``slugs`` (tupla de slugs desde la raíz
    hasta la hoja). Las propiedades ``arco`` y ``capitulo`` se mantienen como
    compatibilidad para novelas de dos niveles.

    Example:
        >>> auditor = MultiAgentAuditor(
        ...     llm_client, proyecto="mi_obra", slugs=("001_acto_1", "001_inicio")
        ... )
    """

    PROMPTS_DIR = Path(__file__).resolve().parents[1] / "prompts"
    MAX_CHARS_BORRADOR = 15_000
    MAX_CHARS_SINTESIS = 12_000

    def __init__(
        self,
        llm_client: LLMClient,
        *,
        proyecto: str,
        slugs: tuple[str, ...],
    ) -> None:
        self.llm_client = llm_client
        self.proyecto = proyecto
        self.slugs = slugs

    @property
    def arco(self) -> str:
        return self.slugs[0] if self.slugs else ""

    @property
    def capitulo(self) -> str:
        return self.slugs[-1] if self.slugs else ""

    async def auditar(self, texto: str) -> MultiAgentAuditResult:
        """Ejecuta el panel: ronda 1 en paralelo + ronda 2 de síntesis."""
        tareas = [
            self._consultar_especialista("auditor_estilo.md", "estilo", texto),
            self._consultar_especialista("auditor_canon.md", "canon", texto),
            self._consultar_especialista("auditor_estructura.md", "estructura", texto),
        ]
        resultados = await asyncio.gather(*tareas, return_exceptions=True)

        verdictos: list[SpecialistVerdict] = []
        for nombre, res in zip(["estilo", "canon", "estructura"], resultados, strict=True):
            if isinstance(res, Exception):
                logger.warning("Especialista %s falló: %s", nombre, res)
                verdictos.append(
                    SpecialistVerdict(
                        especialista=nombre,
                        aprobado=False,
                        fallos=[f"Error del especialista: {res}"],
                        gravedad="critico",
                    )
                )
                continue
            verdictos.append(res)  # type: ignore[arg-type]

        resultado = await self._sintesis(texto, verdictos)
        fallos_criticos = [
            v.fallos[0]
            for v in verdictos
            if not v.aprobado and v.gravedad == "critico" and v.fallos
        ]
        if fallos_criticos and not resultado.aprobado:
            resultado.fallos = list(dict.fromkeys(fallos_criticos + resultado.fallos))
        return resultado

    async def _consultar_especialista(
        self, prompt_file: str, nombre: str, texto: str
    ) -> SpecialistVerdict:
        system_prompt = self._cargar_prompt(prompt_file)
        user_prompt = (
            f"BORRADOR DEL CAPÍTULO:\n{texto[: self.MAX_CHARS_BORRADOR]}\n\n"
            "Responde ÚNICAMENTE con el JSON requerido."
        )
        respuesta = await self.llm_client.generate(system_prompt, user_prompt)
        return self._parsear_veredicto(respuesta.texto, nombre)

    async def _sintesis(
        self, texto: str, verdictos: list[SpecialistVerdict]
    ) -> MultiAgentAuditResult:
        system_prompt = self._cargar_prompt("auditor_sintesis.md")
        lineas = []
        for v in verdictos:
            lineas.append(
                f"ESPECIALISTA: {v.especialista}\n"
                f"APROBADO: {v.aprobado}\n"
                f"GRAVEDAD: {v.gravedad}\n"
                f"FALLOS:\n" + "\n".join(f"- {f}" for f in v.fallos)
            )
        dictamenes = "\n\n".join(lineas)
        user_prompt = (
            f"BORRADOR DEL CAPÍTULO:\n{texto[: self.MAX_CHARS_SINTESIS]}\n\n"
            f"DICTÁMENES DE ESPECIALISTAS:\n{dictamenes}\n\n"
            "Responde ÚNICAMENTE con el JSON del veredicto final."
        )
        respuesta = await self.llm_client.generate(system_prompt, user_prompt)
        return self._parsear_sintesis(respuesta.texto, verdictos)

    def _cargar_prompt(self, nombre: str) -> str:
        ruta = self.PROMPTS_DIR / nombre
        if ruta.exists():
            return ruta.read_text(encoding="utf-8")
        logger.warning("Prompt %s no encontrado; usando fallback.", nombre)
        return (
            "Eres un auditor literario. Devuelve JSON con "
            "'aprobado' (bool), 'fallos' (list[str]) y 'gravedad' (critico/mayor/menor)."
        )

    @staticmethod
    def _extraer_json(texto: str) -> str:
        """Extrae el primer bloque JSON del texto, tolerando bloques de código."""
        texto = texto.strip()
        # Bloque de código Markdown.
        match_bloque = re.search(r"```(?:json)?\s*(.*?)\s*```", texto, re.DOTALL)
        if match_bloque:
            return match_bloque.group(1).strip()
        # Objeto JSON suelto.
        match_json = re.search(r"\{.*\}", texto, re.DOTALL)
        if match_json:
            return match_json.group(0).strip()
        return texto

    def _parsear_veredicto(self, texto: str, nombre: str) -> SpecialistVerdict:
        try:
            raw = self._extraer_json(texto)
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise MultiAgentAuditError(
                f"El especialista {nombre} no devolvió JSON válido: {exc}"
            ) from exc

        return SpecialistVerdict(
            especialista=nombre,
            aprobado=bool(data.get("aprobado", False)),
            fallos=list(data.get("fallos", [])),
            gravedad=str(data.get("gravedad", "mayor")).lower(),
        )

    def _parsear_sintesis(
        self, texto: str, verdictos: list[SpecialistVerdict]
    ) -> MultiAgentAuditResult:
        try:
            raw = self._extraer_json(texto)
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            logger.error("El síntesis no devolvió JSON válido: %s", exc)
            # Si el síntesis falla, rechazamos por seguridad.
            return MultiAgentAuditResult(
                aprobado=False,
                fallos=["El agente de síntesis no devolvió un veredicto parseable."],
                metadata={"error": str(exc), "raw": texto},
            )

        aprobado = data.get("veredicto", "").upper() == "APROBADO"
        fallos: list[str] = []
        if not aprobado:
            razones = data.get("razones") or data.get("fallos") or []
            fallos = list(razones)

        metadata = {
            "veredicto": data.get("veredicto"),
            "razones": data.get("razones"),
            "accion_recomendada": data.get("accion_recomendada"),
            "nota_editorial": data.get("nota_editorial"),
            "especialistas": [
                {
                    "especialista": v.especialista,
                    "aprobado": v.aprobado,
                    "gravedad": v.gravedad,
                    "fallos": v.fallos,
                }
                for v in verdictos
            ],
        }
        return MultiAgentAuditResult(aprobado=aprobado, fallos=fallos, metadata=metadata)
