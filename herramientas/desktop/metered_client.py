"""Cliente editorial con métricas persistentes por obra, incluidos los reintentos."""

from __future__ import annotations

import asyncio
import time

from herramientas.providers.base import LLMClient, RespuestaLLM
from herramientas.services.cost_matrix import calcular_coste_con_razonamiento
from herramientas.services.dashboard_service import DashboardService
from herramientas.services.lock_manager import lock_proyecto


class MeteredClient(LLMClient):
    """Delega el proveedor y registra cada respuesta, también si se rechaza el texto."""

    def __init__(self, project: str, client: LLMClient) -> None:
        super().__init__()
        self.project = project
        self.client = client
        self.proveedor = client.proveedor
        self.model = str(getattr(client, "model", ""))

    def _record(self, response: RespuestaLLM, duration_ms: int) -> None:
        provider = response.proveedor or self.proveedor
        cost = calcular_coste_con_razonamiento(
            provider,
            response.modelo,
            response.tokens_entrada,
            response.tokens_salida,
            response.tokens_razonamiento,
        )
        with lock_proyecto(self.project).acquire():
            dashboard = DashboardService(self.project)
            dashboard.agregar_coste(
                response.tokens_entrada, response.tokens_salida, cost, response.tokens_razonamiento
            )
            dashboard.registrar_metrica(
                proveedor=provider,
                modelo=response.modelo,
                tokens_in=response.tokens_entrada,
                tokens_out=response.tokens_salida,
                coste_usd=cost,
                duracion_ms=duration_ms,
            )

    async def generate(self, system_prompt: str, user_prompt: str) -> RespuestaLLM:
        """Registra uso antes de la validación editorial de la respuesta."""
        start = time.perf_counter()
        response = await self.client.generate(system_prompt, user_prompt)
        await asyncio.to_thread(self._record, response, int((time.perf_counter() - start) * 1000))
        return response

    async def aclose(self) -> None:
        """Cierra el proveedor delegado."""
        await self.client.aclose()


def main() -> None:
    """CLI mínimo a través del protocolo de escritorio."""
    from herramientas.desktop.bridge import main as bridge_main

    bridge_main()


if __name__ == "__main__":
    main()
