"""Circuit breaker de presupuesto para sesiones de streaming.

Acumula el coste estimado de los tokens emitidos en tiempo real. Si el
consumo supera un porcentaje configurable del presupuesto diario, corta el
stream y lanza ``StreamingBudgetExceededError``.
"""

from __future__ import annotations

import logging
import os
import time
from collections.abc import AsyncIterator

from herramientas.services.budget_guard import BudgetExceededError, BudgetGuard
from herramientas.services.cost_matrix import calcular_coste_exacto

logger = logging.getLogger("morgenstern.streaming_cb")

DEFAULT_BUDGET_PCT = float(os.getenv("MORGENSTERN_STREAMING_CB_BUDGET_PCT", "0.5"))
# Estimación conservadora de tokens por byte en salida en streaming.
BYTES_POR_TOKEN = 4.0
# TTL de la caché del estado de gasto leído de disco (segundos).
DEFAULT_CACHE_TTL = float(os.getenv("MORGENSTERN_STREAMING_CB_CACHE_TTL", "5.0"))


def _streaming_cb_enabled() -> bool:
    return os.getenv("MORGENSTERN_STREAMING_CB_ENABLED", "true").lower() in {
        "1",
        "true",
        "yes",
    }


class StreamingBudgetExceededError(BudgetExceededError):
    """El stream ha superado el umbral de gasto configurado."""

    def __init__(self, gastado: float, limite: float, coste_stream: float) -> None:
        super().__init__(gastado + coste_stream, limite)
        self.coste_stream = coste_stream


class StreamingCircuitBreaker:
    """Envuelve un generador de streaming y corta si se dispara el presupuesto."""

    def __init__(
        self,
        proveedor: str,
        modelo: str,
        tokens_in: int,
        budget_pct: float = DEFAULT_BUDGET_PCT,
        budget_guard: BudgetGuard | None = None,
        bytes_por_token: float = BYTES_POR_TOKEN,
        cache_ttl: float = DEFAULT_CACHE_TTL,
    ) -> None:
        self.proveedor = proveedor
        self.modelo = modelo
        self.tokens_in = tokens_in
        self.budget_pct = max(0.0, min(1.0, budget_pct))
        self.budget_guard = budget_guard or BudgetGuard()
        self.bytes_por_token = bytes_por_token
        self.enabled = _streaming_cb_enabled()
        self.bytes_salida = 0
        self._limite_usd: float | None = None
        self._gastado_usd = 0.0
        self._umbral_usd = 0.0
        # TTL de la caché del estado de gasto. Trade-off: releer
        # ``costes_diarios.json`` en cada chunk penaliza streams largos; con
        # una caché de pocos segundos el breaker puede tardar como mucho
        # ``cache_ttl`` en ver gasto registrado por otro proceso.
        self.cache_ttl = max(0.0, cache_ttl)
        self._ultima_lectura = 0.0

    def _calcular_umbral(self) -> float:
        estado = self.budget_guard.estado_hoy()
        self._ultima_lectura = time.monotonic()
        limite = estado["limite_usd"]
        self._gastado_usd = float(estado["gastado_usd"])
        if limite is None:
            self._umbral_usd = float("inf")
            return self._umbral_usd
        limite = float(limite)
        if limite <= 0:
            self._umbral_usd = float("inf")
            return self._umbral_usd
        self._limite_usd = limite
        self._umbral_usd = limite * self.budget_pct
        return self._umbral_usd

    def _coste_acumulado(self) -> float:
        tokens_out_est = max(1, int(self.bytes_salida / self.bytes_por_token))
        return calcular_coste_exacto(
            self.proveedor, self.modelo, self.tokens_in, tokens_out_est
        )

    def _check(self) -> None:
        if not self.enabled:
            return
        if time.monotonic() - self._ultima_lectura >= self.cache_ttl:
            self._calcular_umbral()
        if self._umbral_usd == float("inf"):
            return
        coste = self._coste_acumulado()
        if self._gastado_usd + coste >= self._umbral_usd:
            limite = self._limite_usd or 0.0
            raise StreamingBudgetExceededError(self._gastado_usd, limite, coste)

    async def wrap(
        self,
        stream: AsyncIterator[str],
    ) -> AsyncIterator[str]:
        """Itera sobre ``stream`` cortando si se dispara el circuit breaker."""
        self._calcular_umbral()
        async for chunk in stream:
            self.bytes_salida += len(chunk.encode("utf-8"))
            self._check()
            yield chunk

    @property
    def coste_acumulado_usd(self) -> float:
        """Coste estimado acumulado durante el stream."""
        return self._coste_acumulado()

    @property
    def tokens_out_estimados(self) -> int:
        """Tokens de salida estimados a partir de los bytes recibidos."""
        return max(0, int(self.bytes_salida / self.bytes_por_token))
