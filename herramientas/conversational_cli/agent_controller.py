"""Controlador del agente conversacional de MORGENSTERN."""

from __future__ import annotations

import asyncio
import json
import logging
import re
from collections.abc import Awaitable, Callable
from pathlib import Path

from herramientas.conversational_cli.global_tools import GlobalToolRegistry
from herramientas.conversational_cli.input_handler import read_attachment
from herramientas.conversational_cli.message_store import Confirmation
from herramientas.conversational_cli.renderer import Renderer
from herramientas.conversational_cli.session import ConversationalSession
from herramientas.paths import ROOT_DIR
from herramientas.services import (
    AgentLoop,
    AgentResult,
    ArtifactService,
    CostSnapshot,
    ToolRegistry,
)
from herramientas.services.confirmation_service import (
    NO_STAGING_TOOLS,
    aplicar_confirmacion_estructural,
)
from herramientas.services.structure_service import StructureService

logger = logging.getLogger("morgenstern.conversational_cli.agent_controller")


def load_system_prompt_cli(proyecto: str | None = None) -> str:
    """Carga el system prompt del agente CLI v3, con fallback inline."""
    rutas: list[Path] = []
    if proyecto:
        rutas.append(
            ROOT_DIR / "proyectos" / proyecto / ".agentes" / "prompts" / "agente_cli_v3.md"
        )
    rutas.append(ROOT_DIR / "herramientas" / "prompts" / "agente_cli_v3.md")
    for ruta in rutas:
        if ruta.exists():
            return ruta.read_text(encoding="utf-8")
    return (
        "Eres el agente conversacional de MORGENSTERN. "
        "Responde siempre en español y usa Markdown. "
        "Nunca escribas directamente en archivos del proyecto; usa herramientas. "
        "Si no hay proyecto activo, pide al usuario que use /project <slug>. "
        "Las herramientas disponibles son: read, create_artifact, edit_staging, "
        "search_lore, audit, plan, compile_verify. "
        "Invócalas con el formato exacto: TOOL:{\"nombre\": \"...\", \"argumentos\": {...}}"
    )


class AgentController:
    """Orquesta una ejecución del agente multi-step."""

    def __init__(self, session: ConversationalSession, renderer: Renderer) -> None:
        self.session = session
        self.renderer = renderer

    async def run(
        self,
        user_text: str,
        attachments: list[str] | None = None,
        on_token: Callable[[str, str], Awaitable[None] | None] | None = None,
    ) -> AgentResult:
        """Ejecuta el agente con el mensaje del usuario."""
        llm_client = self.session.llm_client
        if llm_client is None:
            texto = "No hay cliente LLM disponible. Configura LLM_PROVIDER y LLM_API_KEY."
            self.session.store.add_system(texto)
            return AgentResult(texto=texto, pasos=0)

        proyecto = self.session.project
        if not self.session.auto_mode:
            return await self._run_simple_chat(
                user_text, attachments=attachments, on_token=on_token
            )

        if proyecto:
            tool_registry: ToolRegistry | GlobalToolRegistry = ToolRegistry(
                proyecto=proyecto,
                task_registry=self.session.morgen_session.task_registry,
            )
        else:
            tool_registry = GlobalToolRegistry(session=self.session)

        system_prompt = self._build_system_prompt(proyecto, tool_registry)
        agent = AgentLoop(
            llm_client=llm_client,
            system_prompt=system_prompt,
            tool_registry=tool_registry,
        )

        context_lines: list[str] = []
        context_lines.extend(self._build_session_context())
        if attachments:
            context_lines.extend(self._build_attachments_context(attachments))

        # Enviar historial previo para que el agente mantenga memoria de la
        # conversación. ContextShield en AgentLoop se encarga de truncar si
        # se acerca al límite de la ventana del modelo.
        history = self.session.store.to_chat_history()

        with self.renderer.print_thinking():
            result = await agent.run(
                user_message=user_text,
                context_lines=context_lines,
                on_token=on_token,
                history=history,
            )

        self._digest_result(result, skip_assistant=on_token is not None)
        return result

    async def _run_simple_chat(
        self,
        user_text: str,
        attachments: list[str] | None = None,
        on_token: Callable[[str, str], Awaitable[None] | None] | None = None,
    ) -> AgentResult:
        """Chat simple del modo CHAT: contexto enriquecido, sin AgentLoop ni tools."""
        llm_client = self.session.llm_client
        context_lines = self._build_session_context()
        if attachments:
            context_lines.extend(self._build_attachments_context(attachments))
        system_prompt = "\n".join(
            [
                "Eres el agente conversacional de MORGENSTERN. "
                "Responde siempre en español y usa Markdown.",
                "",
                "## Contexto de sesión",
                *context_lines,
            ]
        )
        prompt = user_text
        history = self.session.store.to_chat_history()
        if history:
            transcript = "\n".join(
                f"{msg.get('role', '?')}: {msg.get('content', '')}"
                for msg in history[-20:]
            )
            prompt = f"Historial reciente:\n{transcript}\n\nUsuario: {user_text}"

        with self.renderer.print_thinking():
            respuesta = await llm_client.generate(system_prompt, prompt)

        cost = CostSnapshot(
            tokens_entrada=respuesta.tokens_entrada,
            tokens_salida=respuesta.tokens_salida,
            tokens_razonamiento=respuesta.tokens_razonamiento or 0,
        )
        result = AgentResult(
            texto=respuesta.texto,
            pasos=1,
            cost=cost,
            historial=[
                {"role": "user", "content": user_text},
                {"role": "assistant", "content": respuesta.texto},
            ],
            pensamientos=[respuesta.pensamiento] if respuesta.pensamiento else [],
        )
        if on_token is not None:
            await self._stream_simple(result, on_token)
        self._digest_result(result, skip_assistant=on_token is not None)
        return result

    @staticmethod
    async def _stream_simple(
        result: AgentResult,
        on_token: Callable[[str, str], Awaitable[None] | None],
    ) -> None:
        """Reproduce la respuesta del chat palabra a palabra (efecto streaming)."""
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

    def _build_system_prompt(
        self, proyecto: str | None, tool_registry: ToolRegistry | GlobalToolRegistry
    ) -> str:
        """Carga el system prompt e inyecta el esquema de herramientas activo."""
        base = load_system_prompt_cli(proyecto)
        partes = [base]
        partes.append("\n## Herramientas disponibles en esta sesión\n")
        partes.append(tool_registry.renderizar_esquema())
        return "\n".join(partes)

    def _build_attachments_context(self, attachments: list[str]) -> list[str]:
        """Lee el contenido real de cada adjunto y lo formatea para el contexto.

        Las rutas relativas se resuelven contra la raíz del proyecto activo
        (o el cwd si no hay proyecto). Los fallos de lectura se devuelven como
        notas en el contexto, nunca como excepciones.
        """
        base_dir: Path | None = None
        if self.session.project:
            base_dir = ROOT_DIR / "proyectos" / self.session.project
        return [read_attachment(nombre, base_dir) for nombre in attachments]

    def _build_session_context(self) -> list[str]:
        """Devuelve líneas de contexto con el estado actual de proyecto/nodo/modelo."""
        lineas: list[str] = []
        if self.session.project:
            lineas.append(f"Proyecto activo: {self.session.project}")
            slugs = self.session.slugs
            if slugs:
                lineas.append(f"Nodo activo: {'/'.join(slugs)}")
            else:
                lineas.append("Nodo activo: raíz del proyecto (obra)")
        else:
            lineas.append("Modo global: no hay proyecto activo.")
        llm = self.session.llm_client
        if llm:
            prov = getattr(llm, "proveedor", "?")
            model = getattr(llm, "model", "?")
            lineas.append(f"Modelo activo: {prov}/{model}")
        if self.session.goal:
            lineas.append(f"Objetivo de sesión: {self.session.goal}")
        return lineas

    def _digest_result(self, result: AgentResult, skip_assistant: bool = False) -> None:
        if result.texto and not skip_assistant:
            self.session.store.add_assistant(result.texto)

        # Unificar tool calls nativos en un único ToolCallMessage por llamada.
        tool_results: dict[str, str] = {}
        for msg in result.historial:
            if msg.get("role") == "tool":
                tool_results[msg.get("tool_call_id", "")] = str(msg.get("content", ""))

        for msg in result.historial:
            if msg.get("role") == "assistant" and msg.get("tool_calls"):
                for tc in msg["tool_calls"]:
                    func = tc.get("function", {})
                    name = func.get("name", "tool")
                    tool_call_id = tc.get("id", "")
                    try:
                        args = json.loads(func.get("arguments", "{}"))
                    except json.JSONDecodeError:
                        args = {}
                    result_text = tool_results.get(tool_call_id, "")
                    self.session.store.add_tool_call(name, args)
                    self.session.store.update_tool_result(
                        len(self.session.store) - 1, result_text
                    )

        if result.pending_confirmation:
            confirmation = Confirmation(
                tool_name=result.pending_confirmation.get("tool_name", "tool"),
                task_id=result.pending_confirmation.get("task_id", ""),
                preview=result.pending_confirmation.get("preview", ""),
                arguments=result.pending_confirmation.get("arguments", {}),
            )
            self.session.add_pending_confirmation(confirmation)
            self.renderer.render_confirmation(confirmation)

    async def resume_after_confirmation(self, accepted: bool) -> None:
        """Resuelve la confirmación pendiente aplicando o rechazando el artefacto."""
        confirmation = self.session.resolve_pending_confirmation(accepted=accepted)
        if confirmation is None:
            self.renderer.print_error("No hay ninguna confirmación pendiente.")
            return

        if confirmation.tool_name == "init_project":
            await self._apply_init_project(confirmation, accepted)
            return

        proyecto = self.session.project
        if not proyecto:
            self.renderer.print_error("No hay ningún proyecto activo.")
            return

        if confirmation.tool_name in NO_STAGING_TOOLS:
            if accepted:
                msg = aplicar_confirmacion_estructural(
                    proyecto, confirmation.tool_name, confirmation.arguments
                )
                self.session.store.add_system(msg)
            else:
                self.session.store.add_system(
                    f"Creación descartada: {confirmation.task_id}"
                )
            return

        if accepted:
            ruta = ArtifactService(proyecto).aplicar(confirmation.task_id)
            self.session.store.add_system(f"Artefacto aplicado: {ruta}")
        else:
            ArtifactService(proyecto).rechazar(confirmation.task_id)
            self.session.store.add_system(f"Artefacto rechazado: {confirmation.task_id}")

    async def _apply_init_project(
        self, confirmation: Confirmation, accepted: bool
    ) -> None:
        """Aplica o rechaza la creación de un nuevo proyecto."""
        if not accepted:
            self.session.store.add_system(
                f"Creación de proyecto rechazada: {confirmation.task_id}"
            )
            return
        args = confirmation.arguments
        slug = str(args.get("slug", confirmation.task_id))
        StructureService().init_project(
            slug=slug,
            nombre=args.get("nombre") or None,
            genero=str(args.get("genero", "fantasia")),
            subgenero=str(args.get("subgenero", "")),
            tono=str(args.get("tono", "oscuro")),
            estilo=str(args.get("estilo", "tercera_persona_cercana")),
            pov=str(args.get("pov", "tercera_persona")),
            publico=str(args.get("publico", "adulto_joven")),
            longitud=str(args.get("longitud", "novela_estandar")),
            tipo_obra=str(args.get("tipo_obra", "novela")),
            esquema=args.get("esquema") or None,
            objetivo=str(args.get("objetivo", "")),
            voz=str(args.get("voz", "")),
            narrador=str(args.get("narrador", "")),
        )
        self.session.set_active_project(slug)
        self.session.store.add_system(
            f"Proyecto creado y activado: {slug}"
        )
