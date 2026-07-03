"""
Bucle multi-step del agente MORGENSTERN.

El AgentLoop mantiene una conversación con el LLM y permite al modelo invocar
herramientas de la jaula semántica en varios pasos consecutivos. Soporta
tool calling nativo (OpenAI/Kimi/Anthropic), tool calling emulado
(respuestas que contienen TOOL:{...}) y acumula costes/tokens en un CostSnapshot.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any

from herramientas.api_client import CompositeLLMClient, LLMClient
from herramientas.services.budget_guard import BudgetExceededError
from herramientas.services.context_shield import ContextShield
from herramientas.services.models import CostSnapshot
from herramientas.services.tool_registry import ToolRegistry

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


def extraer_comando_jaula(texto_llm: str) -> dict[str, Any] | None:
    """
    Parche de seguridad v2.0.1.

    Busca el patrón ``TOOL:`` y extrae el JSON aislado ignorando metatexto
    descriptivo o bloques de código que el modelo haya podido añadir.
    """
    indice = texto_llm.find("TOOL:")
    if indice == -1:
        return None

    # Localiza el inicio del objeto JSON balanceando llaves.
    inicio = texto_llm.find("{", indice)
    if inicio == -1:
        return None

    profundidad = 0
    dentro_cadena = False
    escape = False
    for i in range(inicio, len(texto_llm)):
        char = texto_llm[i]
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
                json_puro = texto_llm[inicio : i + 1]
                try:
                    parsed = json.loads(json_puro)
                except json.JSONDecodeError:
                    logging.error("[-] JSON deforme detectado en el comando emulado del agente.")
                    return None
                if isinstance(parsed, dict):
                    return parsed
                return None

    logging.error("[-] JSON deforme detectado en el comando emulado del agente.")
    return None


class AgentLoop:
    """Orquesta llamadas al LLM con capacidad de invocar herramientas."""

    TOOL_PATTERN = re.compile(r"TOOL:\s*(\{.*?\})", re.DOTALL)

    def __init__(
        self,
        llm_client: LLMClient,
        system_prompt: str,
        tool_registry: ToolRegistry,
        max_steps: int = 5,
        llm_client_fallback: LLMClient | None = None,
    ) -> None:
        if llm_client_fallback is not None:
            llm_client = CompositeLLMClient(primario=llm_client, fallback=llm_client_fallback)
        self.llm_client = llm_client
        self.llm_client_fallback = None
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
    ) -> AgentResult:
        """Ejecuta el bucle del agente y devuelve el resultado final."""
        cost = CostSnapshot()
        self._pensamientos.clear()
        historial = self._construir_historial(user_message, context_lines or [])
        ultimo_texto_asistente = ""

        for pasos in range(1, self.max_steps + 1):
            continuar = await self.procesar_iteracion_agente(historial, cost)
            ultimo_texto_asistente = self._ultimo_texto_asistente(historial)
            if not continuar:
                return AgentResult(
                    texto=ultimo_texto_asistente,
                    pasos=pasos,
                    cost=cost,
                    historial=historial,
                    pensamientos=list(self._pensamientos),
                )

        return AgentResult(
            texto=ultimo_texto_asistente,
            pasos=self.max_steps,
            cost=cost,
            historial=historial,
            pensamientos=list(self._pensamientos),
        )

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
        except Exception as exc:
            if self.llm_client_fallback is None:
                raise
            logger.warning("LLM primario falló (%s); usando fallback local.", exc)
            respuesta_api = await self.llm_client_fallback.llamar_llm_nativo(
                mensajes=historial_mensajes,
                esquema_tools=esquema,
            )

        if respuesta_api.pensamiento:
            self._pensamientos.append(respuesta_api.pensamiento)

        if cost is not None:
            cost.agregar(
                tokens_in=respuesta_api.tokens_entrada,
                tokens_out=respuesta_api.tokens_salida,
                coste_usd=0.0,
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
                argumentos = json.loads(tool_call["function"]["arguments"])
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
        self, user_message: str, context_lines: list[str]
    ) -> list[dict[str, Any]]:
        """Construye el historial inicial de mensajes con contexto y esquema."""
        system_content = f"{self.system_prompt}\n\n{self.tool_registry.renderizar_esquema()}"
        user_content_parts: list[str] = []
        if context_lines:
            user_content_parts.append("Contexto activo:\n" + "\n".join(context_lines))
        user_content_parts.append(f"Usuario: {user_message}")
        return [
            {"role": "system", "content": system_content},
            {"role": "user", "content": "\n\n".join(user_content_parts)},
        ]

    @staticmethod
    def _ultimo_texto_asistente(historial: list[dict[str, Any]]) -> str:
        """Devuelve el último mensaje de rol assistant del historial."""
        for mensaje in reversed(historial):
            if mensaje.get("role") == "assistant":
                content = mensaje.get("content", "")
                return str(content)
        return ""

    def _parsear_tool_call(self, texto: str) -> dict[str, Any] | None:
        """Mantiene compatibilidad con consumidores antiguos del parser."""
        return extraer_comando_jaula(texto)
