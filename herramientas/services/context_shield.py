"""Context Shield — protección activa contra el desbordamiento de ventana de contexto."""

from __future__ import annotations

import logging
import os
from typing import Any

from herramientas.api_client import LLMClient

logger = logging.getLogger("morgenstern.context_shield")

# Ventanas de contexto aproximadas para los modelos más usados.
VENTANAS_POR_MODELO: dict[str, int] = {
    "kimi-k1-256k": 256_000,
    "kimi-k1-128k": 128_000,
    "kimi-k1-32k": 32_000,
    "gpt-4o": 128_000,
    "gpt-4o-mini": 128_000,
    "gpt-4-turbo": 128_000,
    "claude-3-5-sonnet-20241022": 200_000,
    "claude-3-5-sonnet": 200_000,
    "claude-3-opus": 200_000,
    "gemini-1.5-flash": 1_000_000,
    "gemini-1.5-pro": 2_000_000,
    "qwen2.5:7b": 32_000,
    "qwen2.5:14b": 32_000,
    "qwen2.5:32b": 32_000,
    "llama3.1:8b": 128_000,
    "mock": 128_000,
}
DEFAULT_VENTANA = 128_000


def _ventana_modelo(modelo: str | None) -> int:
    """Resuelve la ventana de contexto de un modelo por nombre o prefijo."""
    if not modelo:
        return DEFAULT_VENTANA
    modelo_norm = modelo.lower().strip()
    if modelo_norm in VENTANAS_POR_MODELO:
        return VENTANAS_POR_MODELO[modelo_norm]
    for clave, ventana in VENTANAS_POR_MODELO.items():
        if clave in modelo_norm or modelo_norm.startswith(clave.replace(":", "-")):
            return ventana
    return int(os.getenv("CONTEXT_TOKEN_BUDGET", DEFAULT_VENTANA))


def _contar_tokens_texto(texto: str) -> int:
    """Cuenta tokens usando tiktoken si está disponible; si no, estima por bytes."""
    try:
        import tiktoken

        enc = tiktoken.get_encoding("cl100k_base")
        return len(enc.encode(texto))
    except Exception:
        return len(texto.encode("utf-8")) // 4


def _contar_tokens_mensajes(mensajes: list[dict[str, Any]]) -> int:
    """Suma tokens de todos los contenidos de mensajes."""
    total = 0
    for mensaje in mensajes:
        contenido = mensaje.get("content") or mensaje.get("mensaje") or ""
        total += _contar_tokens_texto(str(contenido))
        # Cada mensaje consume tokens de metadatos (rol, etc.).
        total += 4
    return total


class ContextShield:
    """Trunca o resume el payload para que nunca exceda la ventana del modelo."""

    def __init__(
        self,
        modelo: str | None = None,
        max_tokens_modelo: int | None = None,
        llm_client: LLMClient | None = None,
        factor_seguridad: float = 0.85,
        mensajes_retener: int = 4,
    ) -> None:
        self.modelo = modelo
        self.max_tokens = max_tokens_modelo or _ventana_modelo(modelo)
        self.umbral = int(self.max_tokens * factor_seguridad)
        self.llm_client = llm_client
        self.mensajes_retener = max(mensajes_retener, 0)

    def tokens_usados(self, mensajes: list[dict[str, Any]]) -> int:
        return _contar_tokens_mensajes(mensajes)

    def texto_en_umbral(self, texto: str) -> bool:
        return _contar_tokens_texto(texto) <= self.umbral

    async def proteger_mensajes(
        self,
        mensajes: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Comprime o trunca el historial de mensajes si supera el umbral."""
        if _contar_tokens_mensajes(mensajes) <= self.umbral:
            return mensajes

        logger.warning(
            "ContextShield: payload de %d tokens supera umbral de %d; comprimiendo.",
            _contar_tokens_mensajes(mensajes),
            self.umbral,
        )

        mensajes_comprimidos = await self._comprimir_mensajes(mensajes)
        if _contar_tokens_mensajes(mensajes_comprimidos) <= self.umbral:
            return mensajes_comprimidos

        # Si aún no cabe, descartamos progresivamente el resumen más antiguo.
        return self._truncar_agresivamente(mensajes_comprimidos)

    def proteger_texto(self, texto: str) -> str:
        """Trunca un texto largo preservando el final (lo más reciente)."""
        tokens = _contar_tokens_texto(texto)
        if tokens <= self.umbral:
            return texto

        logger.warning(
            "ContextShield: texto de %d tokens supera umbral de %d; truncando.",
            tokens,
            self.umbral,
        )
        # Partimos por líneas y vamos descartando desde el principio.
        lineas = texto.split("\n")
        while lineas and _contar_tokens_texto("\n".join(lineas)) > self.umbral:
            lineas.pop(0)
        if not lineas:
            return texto[: self.umbral * 4]
        cabecera = "[...contenido anterior truncado por límite de contexto...]\n\n"
        return cabecera + "\n".join(lineas)

    async def _comprimir_mensajes(
        self,
        mensajes: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Resume los mensajes antiguos y conserva los últimos."""
        total = len(mensajes)
        if total <= self.mensajes_retener:
            return mensajes

        antiguos = mensajes[: total - self.mensajes_retener]
        recientes = mensajes[total - self.mensajes_retener :]

        resumen = await self._generar_resumen(antiguos)
        return [{"role": "system", "content": f"Resumen de contexto previo: {resumen}"}] + recientes

    async def _generar_resumen(self, mensajes: list[dict[str, Any]]) -> str:
        """Resume una lista de mensajes con LLM o fallback manual."""
        if not self.llm_client:
            return self._resumen_manual(mensajes)

        lineas: list[str] = []
        for mensaje in mensajes:
            rol = mensaje.get("role") or mensaje.get("rol", "system")
            contenido = mensaje.get("content") or mensaje.get("mensaje", "")
            lineas.append(f"{rol}: {contenido}")
        texto = "\n".join(lineas)

        system = (
            "Eres un resumidor conciso. Resume el siguiente historial de trabajo "
            "conservando decisiones, hechos clave y tareas pendientes. "
            "Máximo 3 párrafos en español."
        )
        try:
            respuesta = await self.llm_client.generate(
                system,
                f"Historial a resumir:\n{texto}\n\nResumen:",
            )
            return respuesta.texto.strip()
        except Exception as exc:  # pragma: no cover - protección ante fallo de LLM
            logger.warning("ContextShield: fallo al resumir con LLM: %s", exc)
            return self._resumen_manual(mensajes)

    @staticmethod
    def _resumen_manual(mensajes: list[dict[str, Any]]) -> str:
        """Fallback sin LLM: lista roles y primeros caracteres."""
        partes: list[str] = []
        for mensaje in mensajes:
            rol = mensaje.get("role") or mensaje.get("rol", "system")
            contenido = (
                str(mensaje.get("content") or mensaje.get("mensaje", ""))[:80].replace("\n", " ")
            )
            partes.append(f"{rol}: {contenido}...")
        return "\n".join(partes)

    def _truncar_agresivamente(self, mensajes: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Elimina mensajes desde el principio hasta entrar en el umbral."""
        while (
            len(mensajes) > self.mensajes_retener
            and _contar_tokens_mensajes(mensajes) > self.umbral
        ):
            mensajes.pop(0)
        if _contar_tokens_mensajes(mensajes) > self.umbral and mensajes:
            # Último recurso: trunca el contenido del mensaje más antiguo.
            primer = dict(mensajes[0])
            contenido = primer.get("content") or primer.get("mensaje", "")
            max_chars = self.umbral * 2
            primer["content"] = contenido[:max_chars] + "..."
            mensajes[0] = primer
        return mensajes
