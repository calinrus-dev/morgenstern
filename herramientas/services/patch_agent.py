"""Agente auto-curativo que genera y aplica parches textuales a borradores.

Se invoca desde AutopilotWorker tras el primer rechazo de auditoría. El objetivo
es corregir fallos localizados sin regenerar todo el capítulo, ahorrando tokens
y acelerando la convergencia.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any, cast

from herramientas.api_client import LLMClient

logger = logging.getLogger("morgenstern.patch_agent")


class PatchAgentError(Exception):
    """Error controlado del agente de parches."""


class PatchAgent:
    """Genera parches quirúrgicos para corregir fallos detectados en auditoría."""

    PROMPTS_DIR = Path(__file__).resolve().parents[1] / "prompts"

    def __init__(self, llm_client: LLMClient) -> None:
        self.llm_client = llm_client

    async def generar_parche(
        self,
        texto: str,
        fallos: list[str],
        contexto_canon: str | None = None,
    ) -> dict[str, str]:
        """Pide al LLM un parche JSON con ubicación exacta y texto de reemplazo."""
        system_prompt = self._cargar_prompt()
        user_prompt = self._construir_user_prompt(texto, fallos, contexto_canon)

        respuesta = await self.llm_client.generate(system_prompt, user_prompt)
        parche = self._parsear_parche(respuesta.texto)

        for clave in ("ubicacion", "reemplazo", "justificacion"):
            if clave not in parche:
                raise PatchAgentError(f"El parche generado no contiene la clave '{clave}'.")
            if not isinstance(parche[clave], str):
                raise PatchAgentError(f"La clave '{clave}' del parche no es una cadena.")

        return {
            "ubicacion": parche["ubicacion"],
            "reemplazo": parche["reemplazo"],
            "justificacion": parche["justificacion"],
        }

    def aplicar_parche(self, texto: str, parche: dict[str, str]) -> str:
        """Reemplaza la primera ocurrencia de `ubicacion` por `reemplazo`."""
        ubicacion = parche.get("ubicacion", "")
        reemplazo = parche.get("reemplazo", "")

        if ubicacion not in texto:
            raise PatchAgentError(
                f"No se encontró la ubicación del parche en el texto: {ubicacion!r}"
            )

        return texto.replace(ubicacion, reemplazo, 1)

    def _cargar_prompt(self) -> str:
        ruta = self.PROMPTS_DIR / "patch_agent.md"
        if ruta.exists():
            return ruta.read_text(encoding="utf-8")
        logger.warning("Prompt patch_agent.md no encontrado; usando fallback.")
        return (
            "Eres un editor quirúrgico. Devuelve ÚNICAMENTE un JSON con las claves "
            "'ubicacion' (substring exacto a reemplazar), 'reemplazo' (nuevo texto) "
            "y 'justificacion' (breve)."
        )

    @staticmethod
    def _construir_user_prompt(
        texto: str,
        fallos: list[str],
        contexto_canon: str | None,
    ) -> str:
        lineas = [
            "FALLOS DETECTADOS POR LA AUDITORÍA:",
        ]
        for i, fallo in enumerate(fallos, start=1):
            lineas.append(f"{i}. {fallo}")
        if contexto_canon:
            lineas.extend(["", "CONTEXTO CANÓNICO:", contexto_canon])
        lineas.extend([
            "",
            "BORRADOR A CORREGIR:",
            texto,
            "",
            "Responde ÚNICAMENTE con el JSON del parche.",
        ])
        return "\n".join(lineas)

    @staticmethod
    def _parsear_parche(texto: str) -> dict[str, Any]:
        """Extrae y valida el JSON del parche, tolerando bloques de código."""
        raw = PatchAgent._extraer_json(texto)
        try:
            return cast(dict[str, Any], json.loads(raw))
        except json.JSONDecodeError as exc:
            raise PatchAgentError(f"El LLM no devolvió un JSON válido: {exc}") from exc

    @staticmethod
    def _extraer_json(texto: str) -> str:
        texto = texto.strip()
        match_bloque = re.search(r"```(?:json)?\s*(.*?)\s*```", texto, re.DOTALL)
        if match_bloque:
            return match_bloque.group(1).strip()
        match_json = re.search(r"\{.*\}", texto, re.DOTALL)
        if match_json:
            return match_json.group(0).strip()
        return texto
