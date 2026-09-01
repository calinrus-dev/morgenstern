"""Rate limiting por token bucket para llamadas a LLM.

Protege al proveedor remoto y al presupuesto limitando:
- RPM: requests por minuto.
- TPM: tokens por minuto.

Ambos límites son opcionales y se configuran por variables de entorno.
"""

from __future__ import annotations

import asyncio
import os
import time
from typing import ClassVar


def _parse_float(var: str) -> float | None:
    valor = os.getenv(var, "").strip()
    if not valor:
        return None
    try:
        return float(valor)
    except ValueError:
        return None


class RateLimiter:
    """Token bucket asíncrono para requests y tokens por minuto."""

    _instance: ClassVar[RateLimiter | None] = None

    _max_rpm: float | None
    _max_tpm: float | None
    _requests_available: float
    _tokens_available: float
    _last_update: float
    _lock: asyncio.Lock

    def __new__(cls) -> RateLimiter:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._max_rpm = _parse_float("LLM_MAX_RPM")
            cls._instance._max_tpm = _parse_float("LLM_MAX_TPM")
            cls._instance._requests_available = float(cls._instance._max_rpm or 0)
            cls._instance._tokens_available = float(cls._instance._max_tpm or 0)
            cls._instance._last_update = time.monotonic()
            cls._instance._lock = asyncio.Lock()
        return cls._instance

    @classmethod
    def reset(cls) -> None:
        """Reinicia el singleton (uso principalmente en tests)."""
        cls._instance = None

    def _refill(self) -> None:
        now = time.monotonic()
        elapsed = now - self._last_update
        self._last_update = now
        if self._max_rpm is not None:
            self._requests_available = min(
                self._max_rpm,
                self._requests_available + self._max_rpm * elapsed / 60.0,
            )
        if self._max_tpm is not None:
            self._tokens_available = min(
                self._max_tpm,
                self._tokens_available + self._max_tpm * elapsed / 60.0,
            )

    async def acquire(self, tokens_in: int = 0) -> None:
        """Espera hasta que haya capacidad para 1 request + tokens_in."""
        if self._max_rpm is None and self._max_tpm is None:
            return
        tokens_in = max(0, tokens_in)
        async with self._lock:
            while True:
                self._refill()
                request_ok = self._max_rpm is None or self._requests_available >= 1
                token_ok = self._max_tpm is None or self._tokens_available >= tokens_in
                if request_ok and token_ok:
                    break
                wait_times: list[float] = []
                if not request_ok and self._max_rpm is not None:
                    wait_times.append((1 - self._requests_available) * 60.0 / self._max_rpm)
                if not token_ok and self._max_tpm is not None:
                    wait_times.append((tokens_in - self._tokens_available) * 60.0 / self._max_tpm)
                wait_time = max(wait_times) if wait_times else 0.0
                await asyncio.sleep(max(0.001, wait_time))

            if self._max_rpm is not None:
                self._requests_available -= 1
            if self._max_tpm is not None:
                self._tokens_available -= tokens_in

    def record_output(self, tokens_out: int) -> None:
        """Registra tokens consumidos en la respuesta para limitar TPM real."""
        if self._max_tpm is None:
            return
        tokens_out = max(0, tokens_out)
        self._refill()
        self._tokens_available -= tokens_out

    @property
    def config(self) -> dict[str, float | None]:
        return {"max_rpm": self._max_rpm, "max_tpm": self._max_tpm}
