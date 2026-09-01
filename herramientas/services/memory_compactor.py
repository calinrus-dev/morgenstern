"""
Compactador de memoria de chat.

Cuando el historial de mensajes supera un umbral de tokens aproximado, llama
al LLM para generar un resumen condensado, lo persiste en disco y trunca el
historial conservando los últimos mensajes de contexto inmediato.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from herramientas.paths import ruta_chat, ruta_memoria
from herramientas.providers import LLMClient

logger = logging.getLogger("morgenstern.memory_compactor")


def _rol_mensaje(mensaje: dict[str, Any], default: str = "system") -> str:
    """Lee el rol de un mensaje; tolera el formato legacy ``rol``."""
    return str(mensaje.get("role") or mensaje.get("rol") or default)


def _contenido_mensaje(mensaje: dict[str, Any]) -> str:
    """Lee el contenido de un mensaje; tolera el formato legacy ``mensaje``."""
    return str(mensaje.get("content") or mensaje.get("mensaje") or "")


def _escritura_atomica(ruta: Path, contenido: str) -> None:
    """Escribe texto de forma atómica (tmp en el mismo directorio + replace)."""
    tmp = ruta.with_suffix(ruta.suffix + ".tmp")
    tmp.write_text(contenido, encoding="utf-8")
    tmp.replace(ruta)


def _ruta_resumen_legacy(
    proyecto: str,
    arco: str,
    capitulo: str,
    sesion: str,
) -> Path:
    """Ubicación histórica de resúmenes: ``<capitulo>/memoria/resumen_<sesion>.md``."""
    return (
        (ruta_chat(proyecto, arco, capitulo, sesion=sesion).parent / ".." / "memoria").resolve()
        / f"resumen_{sesion}.md"
    )


class MemoryCompactorError(Exception):
    """Error controlado del compactador de memoria."""


@dataclass
class CompactResult:
    """Resultado de una compactación de historial."""

    resumen: str
    mensajes_retenidos: int
    mensajes_resumidos: int
    ruta_resumen: Path | None = None


class MemoryCompactor:
    """Resume y persiste historiales de chat largos."""

    DEFAULT_THRESHOLD = 4_000

    def __init__(
        self,
        llm_client: LLMClient | None = None,
        threshold_tokens: int | None = None,
        mensajes_contexto: int = 4,
    ) -> None:
        self.llm_client = llm_client
        self.threshold_tokens = threshold_tokens or int(
            os.getenv("MEMORY_COMPACT_THRESHOLD_TOKENS", self.DEFAULT_THRESHOLD)
        )
        self.mensajes_contexto = max(mensajes_contexto, 0)

    def necesita_compactar(self, historial: list[dict[str, Any]]) -> bool:
        """Devuelve True si el historial supera el umbral de tokens aproximado."""
        return self._contar_tokens(historial) > self.threshold_tokens

    async def compactar(
        self,
        historial: list[dict[str, Any]],
        proyecto: str,
        arco: str,
        capitulo: str,
        sesion: str = "default",
    ) -> CompactResult:
        """Resume el historial, guarda el resumen y devuelve el resultado."""
        if not historial:
            return CompactResult("", 0, 0)

        total = len(historial)
        if total <= self.mensajes_contexto:
            return CompactResult("", total, 0)

        a_resumir = historial[: total - self.mensajes_contexto]
        a_conservar = historial[total - self.mensajes_contexto :]

        resumen = await self._generar_resumen(a_resumir)
        ruta_resumen = self._guardar_resumen(
            resumen,
            proyecto=proyecto,
            arco=arco,
            capitulo=capitulo,
            sesion=sesion,
        )

        # Reemplazamos el historial original in-place para que la UI vea la versión compactada.
        historial[:] = [
            {"role": "system", "content": f"Resumen previo: {resumen}"}
        ] + a_conservar

        return CompactResult(
            resumen=resumen,
            mensajes_retenidos=len(a_conservar) + 1,
            mensajes_resumidos=len(a_resumir),
            ruta_resumen=ruta_resumen,
        )

    async def _generar_resumen(self, mensajes: list[dict[str, Any]]) -> str:
        """Llama al LLM para resumir una lista de mensajes."""
        if not self.llm_client:
            return self._resumen_manual(mensajes)

        texto = "\n".join(
            f"{_rol_mensaje(m)}: {_contenido_mensaje(m)}" for m in mensajes
        )
        system = (
            "Eres un resumidor conciso. Resume el siguiente chat de trabajo "
            "conservando decisiones, hechos clave y tareas pendientes. "
            "Máximo 3 párrafos en español."
        )
        try:
            respuesta = await self.llm_client.generate(
                system,
                f"Chat a resumir:\n{texto}\n\nResumen:",
            )
            return respuesta.texto.strip()
        except Exception as exc:  # pragma: no cover - protección ante fallo de LLM
            logger.exception("Fallo al generar resumen con LLM; usando resumen manual.")
            return f"[Error generando resumen: {exc}] " + self._resumen_manual(mensajes)

    @staticmethod
    def _resumen_manual(mensajes: list[dict[str, Any]]) -> str:
        """Fallback si no hay LLM: lista los roles y primeros caracteres."""
        lineas = []
        for m in mensajes:
            rol = _rol_mensaje(m)
            contenido = _contenido_mensaje(m)[:80].replace("\n", " ")
            lineas.append(f"{rol}: {contenido}...")
        return "\n".join(lineas)

    def _guardar_resumen(
        self,
        resumen: str,
        proyecto: str,
        arco: str,
        capitulo: str,
        sesion: str,
    ) -> Path:
        """Persiste el resumen en ``proyectos/<slug>/.agentes/memoria/``.

        La ubicación canónica es la de :func:`herramientas.paths.ruta_memoria`;
        los resúmenes antiguos en ``<capitulo>/memoria/`` se leen como
        fallback desde :meth:`cargar_resumen` pero nunca se migran ni borran.
        """
        ruta = ruta_memoria(proyecto)
        ruta.mkdir(parents=True, exist_ok=True)
        archivo = ruta / f"resumen_{sesion}.md"
        _escritura_atomica(
            archivo,
            f"# Resumen de sesión '{sesion}'\n\n{resumen}\n",
        )
        # Guardamos metadatos para saber cuántos mensajes se resumieron.
        meta = archivo.with_suffix(".json")
        _escritura_atomica(
            meta,
            json.dumps(
                {
                    "proyecto": proyecto,
                    "arco": arco,
                    "capitulo": capitulo,
                    "sesion": sesion,
                    "caracteres": len(resumen),
                },
                indent=2,
                ensure_ascii=False,
            ),
        )
        return archivo

    @staticmethod
    def cargar_resumen(
        proyecto: str,
        arco: str,
        capitulo: str,
        sesion: str = "default",
    ) -> str | None:
        """Carga el resumen persistido de una sesión.

        Lee primero la ubicación canónica (``ruta_memoria``); si no existe,
        usa como fallback la ubicación legacy ``<capitulo>/memoria/`` sin
        migrar ni borrar el archivo original.
        """
        candidatas = [
            ruta_memoria(proyecto) / f"resumen_{sesion}.md",
            _ruta_resumen_legacy(proyecto, arco, capitulo, sesion),
        ]
        for ruta in candidatas:
            if ruta.exists():
                try:
                    return ruta.read_text(encoding="utf-8")
                except OSError as exc:
                    logger.warning("No se pudo leer el resumen %s: %s", ruta, exc)
        return None

    @staticmethod
    def _contar_tokens(historial: list[dict[str, Any]]) -> int:
        """Estimación rápida de tokens (4 chars/token)."""
        texto = "\n".join(_contenido_mensaje(m) for m in historial)
        return len(texto.encode("utf-8")) // 4
