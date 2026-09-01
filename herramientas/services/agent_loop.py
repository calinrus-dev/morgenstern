"""
Bucle multi-step del agente MORGENSTERN.

El AgentLoop mantiene una conversación con el LLM y permite al modelo invocar
herramientas de la jaula semántica en varios pasos consecutivos. Soporta
tool calling nativo (OpenAI/Kimi/Anthropic), tool calling emulado
(respuestas que contienen TOOL:{...}) y acumula costes/tokens en un CostSnapshot.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from herramientas.providers import CompositeLLMClient, LLMClient
from herramientas.services.budget_guard import BudgetExceededError
from herramientas.services.context_shield import ContextShield
from herramientas.services.models import CostSnapshot, HumanConfirmationRequiredError
from herramientas.services.telemetry import get_collector
from herramientas.services.tooling.registry import ToolRegistryLike

logger = logging.getLogger("morgenstern.agent_loop")


class AgentLoopError(Exception):
    """Error controlado del bucle del agente."""


@dataclass
class AgentResult:
    """Resultado de una ejecución del agente multi-step."""

    texto: str
    pasos: int
    cost: CostSnapshot = field(default_factory=CostSnapshot)
    historial: list[dict[str, Any]] = field(default_factory=list)
    pensamientos: list[str] = field(default_factory=list)
    pending_confirmation: dict[str, Any] | None = None


def _extraer_json_balanceado(texto: str, inicio: int) -> str | None:
    """Extrae el primer objeto JSON balanceado a partir de ``inicio``."""
    profundidad = 0
    dentro_cadena = False
    escape = False
    for i in range(inicio, len(texto)):
        char = texto[i]
        if dentro_cadena:
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                dentro_cadena = False
            continue

        if char == '"':
            dentro_cadena = True
        elif char == "{":
            profundidad += 1
        elif char == "}":
            profundidad -= 1
            if profundidad == 0:
                return texto[inicio : i + 1]
    return None


def _parsear_json_comando(json_puro: str) -> dict[str, Any] | None:
    """Parsea una cadena JSON y devuelve un dict o None si no es válido."""
    try:
        parsed = json.loads(json_puro)
    except json.JSONDecodeError:
        logger.error("JSON deforme detectado en el comando emulado del agente.")
        return None
    return parsed if isinstance(parsed, dict) else None


def extraer_comando_jaula(texto_llm: str) -> dict[str, Any] | None:
    """
    Parche de seguridad v2.0.1.

    Busca el patrón ``TOOL:`` y extrae el JSON aislado ignorando metatexto
    descriptivo o bloques de código que el modelo haya podido añadir.
    """
    indice = texto_llm.find("TOOL:")
    if indice == -1:
        return None

    inicio = texto_llm.find("{", indice)
    if inicio == -1:
        return None

    json_puro = _extraer_json_balanceado(texto_llm, inicio)
    if json_puro is None:
        logger.error("JSON deforme detectado en el comando emulado del agente.")
        return None
    return _parsear_json_comando(json_puro)


def _normalizar_mensaje(mensaje: dict[str, Any]) -> dict[str, Any]:
    """Normaliza un mensaje al esquema canónico ``role``/``content``.

    El formato legacy (``rol``/``mensaje``) se acepta en lectura: se copian
    sus valores a las claves canónicas y se eliminan las antiguas.
    """
    normalizado = dict(mensaje)
    if "role" not in normalizado and "rol" in normalizado:
        normalizado["role"] = normalizado.pop("rol")
    else:
        normalizado.pop("rol", None)
    if "content" not in normalizado and "mensaje" in normalizado:
        normalizado["content"] = normalizado.pop("mensaje")
    else:
        normalizado.pop("mensaje", None)
    return normalizado


class AgentLoop:
    """Orquesta llamadas al LLM con capacidad de invocar herramientas."""

    def __init__(
        self,
        llm_client: LLMClient,
        system_prompt: str,
        tool_registry: ToolRegistryLike,
        max_steps: int = 5,
        llm_client_fallback: LLMClient | None = None,
    ) -> None:
        if llm_client_fallback is not None:
            llm_client = CompositeLLMClient(primario=llm_client, fallback=llm_client_fallback)
        self.llm_client = llm_client
        self.system_prompt = system_prompt
        self.tool_registry = tool_registry
        self.max_steps = max(max_steps, 1)
        self._pensamientos: list[str] = []
        self._context_shield = ContextShield(
            modelo=getattr(self.llm_client, "model", None),
            llm_client=self.llm_client,
        )

    async def run(
        self,
        user_message: str,
        context_lines: list[str] | None = None,
        on_token: Callable[[str, str], Awaitable[None] | None] | None = None,
        history: list[dict[str, Any]] | None = None,
    ) -> AgentResult:
        """Ejecuta el bucle del agente y devuelve el resultado final.

        Args:
            user_message: mensaje actual del usuario.
            context_lines: líneas de contexto adicionales (proyecto, nodo, etc.).
            on_token: callback opcional de streaming.
            history: mensajes previos de la conversación; se protegen con
                :class:`ContextShield` para no desbordar la ventana del modelo.
        """
        cost = CostSnapshot()
        self._pensamientos.clear()
        historial = self._construir_historial(
            user_message, context_lines or [], history or []
        )
        ultimo_texto_asistente = ""

        try:
            for pasos in range(1, self.max_steps + 1):
                continuar = await self.procesar_iteracion_agente(historial, cost)
                ultimo_texto_asistente = self._ultimo_texto_asistente(historial)
                if not continuar:
                    result = AgentResult(
                        texto=ultimo_texto_asistente,
                        pasos=pasos,
                        cost=cost,
                        historial=historial,
                        pensamientos=list(self._pensamientos),
                    )
                    if on_token is not None:
                        await self._stream_result(result, on_token)
                    return result
        except HumanConfirmationRequiredError as exc:
            result = AgentResult(
                texto=(
                    f"He preparado un borrador/auditoría en el artefacto "
                    f"'{exc.task_id}'. Revisa el preview y confirma para aplicarlo."
                ),
                pasos=self.max_steps,
                cost=cost,
                historial=historial,
                pensamientos=list(self._pensamientos),
                pending_confirmation={
                    "tool_name": exc.tool_name,
                    "task_id": exc.task_id,
                    "preview": exc.preview,
                    "arguments": exc.arguments,
                },
            )
            if on_token is not None:
                await self._stream_result(result, on_token)
            return result

        result = AgentResult(
            texto=ultimo_texto_asistente,
            pasos=self.max_steps,
            cost=cost,
            historial=historial,
            pensamientos=list(self._pensamientos),
        )
        if on_token is not None:
            await self._stream_result(result, on_token)
        return result

    async def _stream_result(
        self,
        result: AgentResult,
        on_token: Callable[[str, str], Awaitable[None] | None],
    ) -> None:
        """Reproduce el resultado final token a token para dar sensación de streaming."""
        pensamiento = "\n\n".join(result.pensamientos) if result.pensamientos else ""
        texto_limpio = re.sub(
            r"<think>.*?</think>", "", result.texto or "", flags=re.DOTALL
        ).strip()

        if pensamiento:
            acumulado = ""
            for palabra in pensamiento.split():
                acumulado = f"{acumulado} {palabra}".strip()
                maybe_coro = on_token("", acumulado)
                if maybe_coro is not None:
                    await maybe_coro
                await asyncio.sleep(0.01)

        acumulado = ""
        for palabra in texto_limpio.split():
            acumulado = f"{acumulado} {palabra}".strip()
            maybe_coro = on_token(acumulado, pensamiento)
            if maybe_coro is not None:
                await maybe_coro
            await asyncio.sleep(0.01)

    async def procesar_iteracion_agente(
        self,
        historial_mensajes: list[dict[str, Any]],
        cost: CostSnapshot | None = None,
    ) -> bool:
        """
        Soporta ejecución híbrida: Tool Calling nativo + Fallback emulado.

        Devuelve ``True`` si el bucle debe continuar (se ejecutó una herramienta)
        o ``False`` si el modelo emitió una respuesta final de texto.
        """
        esquema = self.tool_registry.obtener_esquema_herramientas_openai()
        mensajes_protegidos = await self._context_shield.proteger_mensajes(historial_mensajes)
        try:
            respuesta_api = await self.llm_client.llamar_llm_nativo(
                mensajes=mensajes_protegidos,
                esquema_tools=esquema,
            )
        except BudgetExceededError:
            raise

        if respuesta_api.pensamiento:
            self._pensamientos.append(respuesta_api.pensamiento)

        if cost is not None:
            cost.agregar(
                tokens_in=respuesta_api.tokens_entrada,
                tokens_out=respuesta_api.tokens_salida,
                coste_usd=0.0,
                tokens_reasoning=respuesta_api.tokens_razonamiento,
            )

        get_collector().record_llm_call(
            tokens_in=respuesta_api.tokens_entrada,
            tokens_out=respuesta_api.tokens_salida,
            tokens_reasoning=respuesta_api.tokens_razonamiento,
            modelo=respuesta_api.modelo,
        )

        # 1. Tool Calling nativo.
        if respuesta_api.tool_calls:
            # OpenAI/Anthropic/Gemini exigen que el mensaje assistant con las
            # tool_calls preceda inmediatamente a los mensajes role: "tool".
            historial_mensajes.append(
                {
                    "role": "assistant",
                    "content": respuesta_api.texto or None,
                    "tool_calls": respuesta_api.tool_calls,
                }
            )
            for tool_call in respuesta_api.tool_calls:
                nombre_tool = tool_call["function"]["name"]
                raw_arguments = tool_call["function"]["arguments"]
                try:
                    argumentos = json.loads(raw_arguments)
                except json.JSONDecodeError as exc:
                    observacion = {
                        "ok": False,
                        "error": f"Argumentos de tool inválidos: {exc}",
                    }
                else:
                    observacion = await self.tool_registry.execute(nombre_tool, argumentos)

                historial_mensajes.append(
                    {
                        "role": "tool",
                        "tool_call_id": tool_call["id"],
                        "name": nombre_tool,
                        "content": json.dumps(observacion, ensure_ascii=False),
                    }
                )
            return True

        # 2. Fallback emulado.
        texto_respuesta = respuesta_api.texto
        comando_emulado = extraer_comando_jaula(texto_respuesta)
        if comando_emulado:
            nombre_tool = comando_emulado.get("nombre", "")
            argumentos = comando_emulado.get("argumentos", {})
            observacion = await self.tool_registry.execute(nombre_tool, argumentos)

            historial_mensajes.append({"role": "assistant", "content": texto_respuesta})
            historial_mensajes.append(
                {
                    "role": "user",
                    "content": f"OBSERVACIÓN JAULA: {json.dumps(observacion, ensure_ascii=False)}",
                }
            )
            return True

        # Fin del bucle: respuesta final en texto plano.
        historial_mensajes.append({"role": "assistant", "content": texto_respuesta})
        return False

    def _construir_historial(
        self,
        user_message: str,
        context_lines: list[str],
        history: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Construye el historial inicial con system, mensajes previos y usuario."""
        system_content = f"{self.system_prompt}\n\n{self.tool_registry.renderizar_esquema()}"
        user_content_parts: list[str] = []
        if context_lines:
            user_content_parts.append("Contexto activo:\n" + "\n".join(context_lines))
        user_content_parts.append(f"Usuario: {user_message}")
        mensajes: list[dict[str, Any]] = [
            {"role": "system", "content": system_content},
        ]
        mensajes.extend(_normalizar_mensaje(m) for m in history)
        mensajes.append({"role": "user", "content": "\n\n".join(user_content_parts)})
        return mensajes

    @staticmethod
    def _ultimo_texto_asistente(historial: list[dict[str, Any]]) -> str:
        """Devuelve el último mensaje de rol assistant del historial."""
        for mensaje in reversed(historial):
            if (mensaje.get("role") or mensaje.get("rol")) == "assistant":
                content = mensaje.get("content", mensaje.get("mensaje", ""))
                return str(content)
        return ""

    def _parsear_tool_call(self, texto: str) -> dict[str, Any] | None:
        """Mantiene compatibilidad con consumidores antiguos del parser."""
        return extraer_comando_jaula(texto)
