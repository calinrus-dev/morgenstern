"""MORGENSTERN — Cliente simulado para tests y dry-runs."""

from __future__ import annotations

from typing import Any

from herramientas.providers.base import LLMClient, RespuestaLLM


class MockLLMClient(LLMClient):
    """Cliente simulado para tests y dry-runs sin gastar tokens."""

    proveedor = "mock"
    model = "mock"

    def __init__(
        self,
        respuesta_fija: str = "Texto simulado del LLM.",
        tool_calls: list[dict[str, Any]] | None = None,
    ):
        super().__init__()
        self.respuesta_fija = respuesta_fija
        self.tool_calls = tool_calls or []

    async def generate(self, system_prompt: str, user_prompt: str) -> RespuestaLLM:
        respuesta = RespuestaLLM(
            texto=self.respuesta_fija,
            tokens_entrada=len(user_prompt.encode("utf-8")) // 4,
            tokens_salida=len(self.respuesta_fija.encode("utf-8")) // 4,
            modelo="mock",
            proveedor="mock",
        )
        self._registrar_coste(respuesta)
        return respuesta

    async def llamar_llm_nativo(
        self,
        mensajes: list[dict[str, Any]],
        esquema_tools: list[dict[str, Any]] | None = None,
    ) -> RespuestaLLM:
        return RespuestaLLM(
            texto=self.respuesta_fija,
            tokens_entrada=(
                sum(len(str(m.get("content", "")).encode("utf-8")) for m in mensajes) // 4
            ),
            tokens_salida=len(self.respuesta_fija.encode("utf-8")) // 4,
            modelo="mock",
            proveedor="mock",
            tool_calls=list(self.tool_calls),
        )
