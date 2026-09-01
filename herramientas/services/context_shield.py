"""Context Shield — protección activa contra el desbordamiento de ventana de contexto.

Agrupa el contexto en tres capas de criticidad:

- ``IMMUTABLE``: system prompts, reglas de estilo, voz y lore esencial. Nunca se
  comprimen ni truncan.
- ``DYNAMIC``: fragmentos RAG, resúmenes de canon, contexto recuperado. Se
  resumen o eliminan duplicados si es necesario.
- ``VOLATILE``: historial de chat y mensajes transitorios. Se truncan desde el
  principio.

Si ``IMMUTABLE + DYNAMIC`` supera el 70 % de la ventana, el motor frena con
``ContextShieldHaltedError`` en lugar de enviar un prompt inútil.
"""

from __future__ import annotations

import logging
import os
from enum import StrEnum
from typing import Any

from herramientas.providers import LLMClient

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

# Umbral de freno preventivo para IMMUTABLE + DYNAMIC.
FACTOR_HALT = 0.70


class ContextTier(StrEnum):
    """Capas de criticidad del contexto."""

    IMMUTABLE = "immutable"
    DYNAMIC = "dynamic"
    VOLATILE = "volatile"


class ContextShieldHaltedError(Exception):
    """El contexto inmutable + dinámico excede el umbral de seguridad."""

    def __init__(self, tokens_criticos: int, umbral: int) -> None:
        super().__init__(
            f"ContextShield: zona crítica de {tokens_criticos} tokens supera "
            f"el umbral de seguridad ({umbral}). Se requiere intervención humana."
        )
        self.tokens_criticos = tokens_criticos
        self.umbral = umbral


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


def _tier_mensaje(mensaje: dict[str, Any]) -> ContextTier:
    """Resuelve el tier de un mensaje."""
    explicit = mensaje.get("tier") or mensaje.get("metadata", {}).get("tier")
    if explicit:
        try:
            return ContextTier(explicit)
        except ValueError:
            pass
    rol = str(mensaje.get("role") or mensaje.get("rol", "user")).lower()
    if rol == "system":
        return ContextTier.IMMUTABLE
    if rol in {"tool", "function"}:
        return ContextTier.DYNAMIC
    return ContextTier.VOLATILE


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
        self.umbral_halt = int(self.max_tokens * FACTOR_HALT)
        self.llm_client = llm_client
        self.mensajes_retener = max(mensajes_retener, 0)

    def tokens_usados(self, mensajes: list[dict[str, Any]]) -> int:
        return _contar_tokens_mensajes(mensajes)

    def texto_en_umbral(self, texto: str) -> bool:
        return _contar_tokens_texto(texto) <= self.umbral

    @staticmethod
    def _tiene_tiers_explicitos(mensajes: list[dict[str, Any]]) -> bool:
        return any(
            "tier" in m or "tier" in m.get("metadata", {})
            for m in mensajes
        )

    async def proteger_mensajes(
        self,
        mensajes: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Comprime o trunca el historial de mensajes si supera el umbral.

        Mantiene el comportamiento legacy (resume mensajes antiguos) salvo que
        los mensajes incluyan un campo ``tier`` o ``metadata.tier`` explícito,
        en cuyo caso delega en la protección por capas.
        """
        if self._tiene_tiers_explicitos(mensajes):
            return await self.proteger_mensajes_por_capas(mensajes)
        return await self._proteger_mensajes_legacy(mensajes)

    async def _proteger_mensajes_legacy(
        self,
        mensajes: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Comportamiento original: resume los mensajes antiguos."""
        if _contar_tokens_mensajes(mensajes) <= self.umbral:
            return mensajes

        logger.warning(
            "ContextShield: payload de %d tokens supera umbral de %d; comprimiendo.",
            _contar_tokens_mensajes(mensajes),
            self.umbral,
        )

        mensajes_comprimidos = await self._comprimir_mensajes(list(mensajes))
        if _contar_tokens_mensajes(mensajes_comprimidos) <= self.umbral:
            return mensajes_comprimidos

        return self._truncar_agresivamente(list(mensajes_comprimidos))

    async def proteger_mensajes_por_capas(
        self,
        mensajes: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Protege el payload respetando la criticidad de cada capa.

        - ``IMMUTABLE`` nunca se comprime ni trunca.
        - ``DYNAMIC`` se resume si es necesario.
        - ``VOLATILE`` se trunca desde el principio.

        Si ``IMMUTABLE + DYNAMIC`` supera el 70 % de la ventana, lanza
        ``ContextShieldHaltedError``.
        """
        if not mensajes:
            return []

        tokens_total = _contar_tokens_mensajes(mensajes)
        if tokens_total <= self.umbral:
            return mensajes

        inmutable = [dict(m) for m in mensajes if _tier_mensaje(m) == ContextTier.IMMUTABLE]
        dinamico = [dict(m) for m in mensajes if _tier_mensaje(m) == ContextTier.DYNAMIC]
        volatil = [dict(m) for m in mensajes if _tier_mensaje(m) == ContextTier.VOLATILE]

        tokens_inmutable = _contar_tokens_mensajes(inmutable)
        tokens_dinamico = _contar_tokens_mensajes(dinamico)
        tokens_criticos = tokens_inmutable + tokens_dinamico

        if tokens_criticos > self.umbral_halt:
            logger.error(
                "ContextShield: zona crítica (%d tokens) supera umbral de freno (%d).",
                tokens_criticos,
                self.umbral_halt,
            )
            raise ContextShieldHaltedError(tokens_criticos, self.umbral_halt)

        logger.warning(
            "ContextShield: payload de %d tokens supera umbral de %d; comprimiendo por capas.",
            tokens_total,
            self.umbral,
        )

        # Presupuesto restante para volátil después de reservar crítico.
        presupuesto_volatil = max(0, self.umbral - tokens_criticos)
        volatil = self._truncar_mensajes(volatil, presupuesto_volatil)

        # Si aún excedemos, resumir dinámico.
        resultado = inmutable + dinamico + volatil
        if _contar_tokens_mensajes(resultado) > self.umbral:
            dinamico = await self._resumir_dinamico(dinamico)
            resultado = inmutable + dinamico + volatil

        # Último recurso: truncar volátil agresivamente.
        if _contar_tokens_mensajes(resultado) > self.umbral:
            presupuesto_volatil = max(
                0, self.umbral - _contar_tokens_mensajes(inmutable + dinamico)
            )
            volatil = self._truncar_mensajes_agresivamente(volatil, presupuesto_volatil)
            resultado = inmutable + dinamico + volatil

        return resultado

    def proteger_texto(self, texto: str, *, tier: ContextTier = ContextTier.DYNAMIC) -> str:
        """Trunca un texto largo preservando el final (lo más reciente).

        Args:
            texto: texto a proteger.
            tier: capa de criticidad. ``IMMUTABLE`` nunca se trunca.
        """
        if tier == ContextTier.IMMUTABLE:
            return texto

        tokens = _contar_tokens_texto(texto)
        if tokens <= self.umbral:
            return texto

        logger.warning(
            "ContextShield: texto de %d tokens supera umbral de %d; truncando.",
            tokens,
            self.umbral,
        )
        # Estimación rápida en una pasada: tokens por línea + saltos de línea.
        # Así evitamos re-tokenizar el texto completo en cada pop (O(n²)).
        lineas = texto.split("\n")
        tokens_nl = _contar_tokens_texto("\n")
        conteos = [_contar_tokens_texto(linea) for linea in lineas]
        restante = sum(conteos) + tokens_nl * max(0, len(lineas) - 1)
        idx = 0
        while idx < len(lineas) and restante > self.umbral:
            restante -= conteos[idx] + tokens_nl
            idx += 1
        # Ajuste exacto: la suma por líneas puede diferir del conteo real por
        # fusiones BPE en los bordes. Se corrige en ambos sentidos para que el
        # resultado sea idéntico al recorte línea a línea clásico.
        while idx > 0 and _contar_tokens_texto("\n".join(lineas[idx - 1 :])) <= self.umbral:
            idx -= 1
        while idx < len(lineas) and _contar_tokens_texto("\n".join(lineas[idx:])) > self.umbral:
            idx += 1
        lineas = lineas[idx:]
        if not lineas:
            return texto[: self.umbral * 4]
        cabecera = "[...contenido anterior truncado por límite de contexto...]\n\n"
        return cabecera + "\n".join(lineas)

    async def _comprimir_mensajes(
        self,
        mensajes: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Resume los mensajes antiguos y conserva los últimos (método legacy)."""
        total = len(mensajes)
        if total <= self.mensajes_retener:
            return mensajes

        antiguos = mensajes[: total - self.mensajes_retener]
        recientes = mensajes[total - self.mensajes_retener :]

        resumen = await self._generar_resumen(antiguos)
        return [{"role": "system", "content": f"Resumen de contexto previo: {resumen}"}] + recientes

    async def _resumir_dinamico(
        self,
        mensajes: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Resume mensajes dinámicos conservando los más recientes."""
        if len(mensajes) <= self.mensajes_retener:
            return mensajes

        antiguos = mensajes[: len(mensajes) - self.mensajes_retener]
        recientes = mensajes[len(mensajes) - self.mensajes_retener :]
        resumen = await self._generar_resumen(antiguos)
        return [
            {"role": "system", "content": f"Resumen de contexto recuperado: {resumen}"}
        ] + recientes

    def _truncar_mensajes(
        self,
        mensajes: list[dict[str, Any]],
        presupuesto: int,
    ) -> list[dict[str, Any]]:
        """Trunca mensajes volátiles desde el principio hasta entrar en presupuesto."""
        mensajes = list(mensajes)
        while mensajes and _contar_tokens_mensajes(mensajes) > presupuesto:
            mensajes.pop(0)
        return mensajes

    def _truncar_mensajes_agresivamente(
        self,
        mensajes: list[dict[str, Any]],
        presupuesto: int,
    ) -> list[dict[str, Any]]:
        """Elimina mensajes volátiles hasta quedar solo los últimos."""
        mensajes = list(mensajes)
        while (
            len(mensajes) > self.mensajes_retener
            and _contar_tokens_mensajes(mensajes) > presupuesto
        ):
            mensajes.pop(0)
        if mensajes and _contar_tokens_mensajes(mensajes) > presupuesto:
            primer = dict(mensajes[0])
            contenido = primer.get("content") or primer.get("mensaje", "")
            max_chars = max(0, presupuesto * 2)
            primer["content"] = contenido[:max_chars] + "..."
            primer.pop("mensaje", None)  # Escribimos siempre en el esquema canónico.
            mensajes[0] = primer
        return mensajes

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
        """Elimina mensajes desde el principio hasta entrar en el umbral (legacy)."""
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
            primer.pop("mensaje", None)  # Escribimos siempre en el esquema canónico.
            mensajes[0] = primer
        return mensajes
