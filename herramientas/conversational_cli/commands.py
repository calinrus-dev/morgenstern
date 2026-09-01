"""Comandos slash del CLI conversacional de MORGENSTERN."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from rich.console import Console

from herramientas.conversational_cli import theme as theme_mod
from herramientas.conversational_cli.clipboard import copy_to_clipboard
from herramientas.conversational_cli.global_tools import (
    MODELOS_POR_PROVEEDOR,
    PROVEEDORES_SOPORTADOS,
    GlobalToolRegistry,
)
from herramientas.conversational_cli.input_handler import split_command_args
from herramientas.conversational_cli.message_store import Confirmation
from herramientas.conversational_cli.renderer import Renderer
from herramientas.conversational_cli.session import ConversationalSession
from herramientas.paths import ROOT_DIR
from herramientas.services import (
    ApplicationService,
    ArtifactService,
    DashboardService,
    StructureService,
    ToolRegistry,
    cargar_esquema_proyecto,
    use_cases,
)
from herramientas.services.confirmation_service import (
    NO_STAGING_TOOLS,
    aplicar_confirmacion_estructural,
)
from herramientas.services.tooling.registry import ToolRegistryLike
from herramientas.services.use_cases import UseCaseCallbacks

logger = logging.getLogger(__name__)


class _NoOpSpinner:
    """Spinner silencioso para entornos donde no se quiere overlay de consola."""

    def start(self) -> None:
        pass

    async def stop(self) -> None:
        pass


@dataclass
class CommandContext:
    """Contexto compartido por todos los handlers de comandos."""

    session: ConversationalSession
    renderer: Renderer
    console: Console
    callbacks: UseCaseCallbacks
    display_hook: Callable[[Any, str], None] | None = None
    open_project_picker: Callable[[], None] | None = None
    open_node_picker: Callable[[], None] | None = None
    open_model_picker: Callable[[], None] | None = None
    open_chat_picker: Callable[[], None] | None = None

    def spinner_factory(self, _text: str) -> _NoOpSpinner:
        return _NoOpSpinner()

    def post(self, renderable: Any, classes: str = "system-msg") -> None:
        """Muestra un renderable en la UI o en la consola fallback."""
        if self.display_hook is not None:
            self.display_hook(renderable, classes)
        else:
            self.console.print(renderable)

    def post_system(self, text: str) -> None:
        """Muestra un mensaje de sistema en el chat."""
        self.post(self.renderer.render_message("system", text), "system-msg")

    def post_error(self, text: str) -> None:
        """Muestra un mensaje de error en el chat."""
        self.post(self.renderer.render_message("error", text), "system-msg")

    def post_success(self, text: str) -> None:
        """Muestra un mensaje de éxito en el chat."""
        self.post(
            self.renderer.render_message("system", f"[green]{text}[/green]"),
            "system-msg",
        )


CommandHandler = Callable[[CommandContext, str], Any]


def _split_args(args: str) -> list[str]:
    return split_command_args(args)


def _fallback_status() -> tuple[bool, str]:
    """Lee el estado del fallback local desde variables de entorno."""
    import os

    enabled = os.getenv("LLM_LOCAL_FALLBACK_ENABLED", "").lower() in ("true", "1", "yes")
    provider = os.getenv("LLM_FALLBACK_PROVIDER", "none")
    return enabled, provider


def _require_project(ctx: CommandContext) -> str:
    proyecto = ctx.session.project
    if not proyecto:
        raise ValueError("No hay ningún proyecto activo.")
    return proyecto


def _require_leaf(ctx: CommandContext) -> tuple[str, tuple[str, ...]]:
    proyecto = _require_project(ctx)
    slugs = ctx.session.slugs
    if not slugs:
        raise ValueError("Se requiere un nivel hoja activo.")
    return proyecto, slugs


def _parse_create_args(args: str) -> tuple[str, list[str], dict[str, str]]:
    """Parsea argumentos con flags --clave valor para /create.

    Returns:
        (subcomando, argumentos posicionales, diccionario de flags)
    """
    partes = _split_args(args)
    if not partes:
        return "", [], {}
    sub = partes[0]
    pos: list[str] = []
    flags: dict[str, str] = {}
    i = 1
    while i < len(partes):
        p = partes[i]
        if p.startswith("--") and i + 1 < len(partes):
            flags[p[2:]] = partes[i + 1]
            i += 2
        else:
            pos.append(p)
            i += 1
    return sub, pos, flags


def cmd_help(ctx: CommandContext, _args: str) -> None:
    """Muestra la ayuda de comandos disponibles."""
    texto = (
        "[bold]MORGENSTERN — comandos disponibles[/bold]\n\n"
        "[dim]Atajos:[/dim] Ctrl+P proyectos · Ctrl+N nodos · Ctrl+M modelos · "
        "Ctrl+H chats · Ctrl+Shift+N nuevo chat · Ctrl+Shift+P nuevo proyecto\n"
        "[dim]Chat:[/dim] PgUp/PgDn/Home/End navegan el chat al enfocarlo (click) · "
        "Ctrl+U/Ctrl+D página arriba/abajo del chat · Esc cancela la generación\n\n"
        "[bold]Navegación[/bold]\n"
        "[cyan]/project[/cyan] / [cyan]/projects[/cyan]  selector interactivo de proyectos\n"
        "[cyan]/global[/cyan]           vuelve al modo sin proyecto\n"
        "[cyan]/node[/cyan] / [cyan]/nodes[/cyan]      selector interactivo de nodos\n"
        "[cyan]/chat[/cyan] / [cyan]/chats[/cyan]      selector interactivo de chats\n"
        "[cyan]/model[/cyan] / [cyan]/models[/cyan]    selector interactivo de modelos LLM\n"
        "[cyan]/provider[/cyan]         lista proveedores soportados\n"
        "[cyan]/fallback[/cyan]         estado del fallback local\n\n"
        "[bold]Creación[/bold]\n"
        "[cyan]/create project[/cyan]   nuevo proyecto/IP\n"
        "[cyan]/create arc[/cyan]       nuevo arco (novela)\n"
        "[cyan]/create chapter[/cyan]   nuevo capítulo (novela)\n"
        "[cyan]/create level[/cyan]     nuevo nivel según el esquema\n"
        "[cyan]/create character[/cyan] nuevo personaje\n\n"
        "[bold]Acciones de producción[/bold]\n"
        "[cyan]/build[/cyan]            genera un borrador del nivel hoja\n"
        "[cyan]/export [formato][/cyan] exporta el nodo activo o el proyecto\n"
        "[cyan]/autopilot [obj][/cyan]  planifica o ejecuta el piloto automático\n"
        "[cyan]/plan[/cyan]             planifica tareas para el objetivo actual\n"
        "[cyan]/accept[/cyan]           aplica la confirmación o plan pendiente\n"
        "[cyan]/deny[/cyan]             rechaza la confirmación o plan pendiente\n\n"
        "[bold]Información[/bold]\n"
        "[cyan]/status[/cyan]           resumen del proyecto/nodo activo\n"
        "[cyan]/dashboard[/cyan]        métricas de producción\n"
        "[cyan]/costs[/cyan]            costes acumulados del proyecto\n"
        "[cyan]/preview[/cyan]          preview del nivel/nodo activo\n"
        "[cyan]/diffs[/cyan]            diffs pendientes del autopilot\n"
        "[cyan]/context [query][/cyan]  resumen activo o contexto relevante del nodo\n"
        "[cyan]/lore[/cyan]             lore canónico del proyecto\n"
        "[cyan]/history [n|all|search <q>][/cyan] historial de chat\n"
        "[cyan]/tools[/cyan]            herramientas del agente\n\n"
        "[bold]Mantenimiento[/bold]\n"
        "[cyan]/checkpoint [msg][/cyan] crea un checkpoint Git del proyecto\n"
        "[cyan]/restore <hash>[/cyan]   restaura el proyecto desde un checkpoint\n"
        "[cyan]/doctor[/cyan]           diagnóstico del sistema\n\n"
        "[bold]Sesión[/bold]\n"
        "[cyan]/goal [texto][/cyan]     establece/borra el objetivo de sesión\n"
        "[cyan]/auto[/cyan]             alterna el modo automático (AgentLoop + tools)\n"
        "[cyan]/stream <msg>[/cyan]     respuesta en streaming token a token\n"
        "[cyan]/todo[/cyan]             gestiona tareas personales\n"
        "[cyan]/copy[/cyan]             copia el último mensaje del asistente\n"
        "[cyan]/theme[/cyan]            alterna tema claro/oscuro\n"
        "[cyan]/save[/cyan]             guarda el historial de chat\n"
        "[cyan]/clear[/cyan]            limpia el historial visible\n"
        "[cyan]/exit[/cyan]             cierra la sesión"
    )
    ctx.post_system(texto)


def cmd_exit(ctx: CommandContext, _args: str) -> None:
    """Guarda el chat y cierra la aplicación.

    Un fallo al guardar se loguea pero nunca bloquea la salida.
    """
    try:
        ctx.session.save_chat()
    except Exception:
        logger.exception("No se pudo guardar el chat al salir")
    raise SystemExit(0)


def cmd_clear(ctx: CommandContext, _args: str) -> None:
    """Limpia el historial visible."""
    ctx.session.store.clear()
    ctx.session.morgen_session.chat_history.clear()
    ctx.post_system("Historial limpiado.")


def cmd_project(ctx: CommandContext, args: str) -> None:
    """Cambia el proyecto activo o abre el selector de proyectos."""
    partes = _split_args(args)
    if not partes:
        if ctx.open_project_picker is not None:
            ctx.open_project_picker()
            return
        raise ValueError("Uso: /project <slug>")
    if partes[0] == "--":
        ctx.session.clear_project()
        ctx.post_system("Modo global activado (sin proyecto).")
        return
    slug = partes[0]
    disponibles = {p.name for p in ApplicationService.listar_proyectos()}
    if slug not in disponibles:
        ctx.post_error(
            f"No existe el proyecto: {slug}\n"
            f"Disponibles: {', '.join(sorted(disponibles)) or '(ninguno)'}"
        )
        return
    ctx.session.set_active_project(slug)
    ctx.post_system(f"Proyecto activo: {slug}")


def cmd_global(ctx: CommandContext, _args: str) -> None:
    """Vuelve al modo global sin proyecto."""
    ctx.session.clear_project()
    ctx.post_system("Modo global activado (sin proyecto).")


def cmd_node(ctx: CommandContext, args: str) -> None:
    """Abre el selector de nodos o navega a uno concreto."""
    proyecto = _require_project(ctx)
    schema = cargar_esquema_proyecto(proyecto, root_dir=ROOT_DIR)

    partes = _split_args(args)
    if not partes:
        if ctx.open_node_picker is not None:
            ctx.open_node_picker()
            return
        raise ValueError("Uso: /node <slugs>")

    if partes[0] == "..":
        slugs = ctx.session.slugs
        if not slugs:
            ctx.post_system("Ya estás en la raíz del proyecto.")
            return
        ctx.session.set_active_node(slugs[:-1])
        ctx.post_system(f"Nodo activo: {'/'.join(ctx.session.slugs) or '(raíz)'}")
        return

    ruta = partes[0]
    slugs = tuple(p for p in ruta.split("/") if p)
    if len(slugs) > len(schema.niveles):
        raise ValueError(
            f"El esquema '{schema.slug}' solo admite {len(schema.niveles)} niveles."
        )
    destino = schema.ruta_nivel(proyecto, *slugs, root_dir=ROOT_DIR)
    if not destino.exists():
        raise ValueError(f"No existe el nodo: {ruta}")
    ctx.session.set_active_node(slugs)
    ctx.post_system(f"Nodo activo: {'/'.join(slugs) or '(raíz)'}")


def _listar_niveles(ctx: CommandContext, proyecto: str, schema: Any) -> None:
    """Lista los contenedores raíz y los niveles hoja del proyecto."""
    from herramientas.paths import iter_contenedores_raiz, iter_niveles_hoja_con_slugs

    lineas = [f"Esquema: {schema.slug} ({schema.etiqueta})", ""]
    lineas.append(f"## {schema.nivel_raiz().plural.capitalize()}")
    contenedores = list(iter_contenedores_raiz(proyecto, root_dir=ROOT_DIR))
    if contenedores:
        for c in contenedores:
            lineas.append(f"- {c.name}")
    else:
        lineas.append("(vacío)")

    lineas.append("")
    lineas.append(f"## {schema.nivel_hoja().plural.capitalize()}")
    hojas = list(iter_niveles_hoja_con_slugs(proyecto, root_dir=ROOT_DIR))
    if hojas:
        for _ruta, slugs in hojas:
            lineas.append(f"- {'/'.join(slugs)}")
    else:
        lineas.append("(vacío)")

    ctx.post_system("\n".join(lineas))


async def cmd_status(ctx: CommandContext, _args: str) -> None:
    """Muestra el estado del proyecto/nodo activo."""
    proyecto = _require_project(ctx)
    registry = ToolRegistry(
        proyecto=proyecto,
        task_registry=ctx.session.morgen_session.task_registry,
    )
    resultado = await registry.execute("status", {})
    ctx.post_system(str(resultado.get("resultado", resultado)))


async def cmd_checkpoint(ctx: CommandContext, args: str) -> None:
    """Crea un checkpoint Git del proyecto activo."""
    proyecto = _require_project(ctx)
    from herramientas.services.git_checkpoint import GitCheckpointService

    mensaje = args.strip() or "Checkpoint desde TUI"
    service = GitCheckpointService(proyecto)
    try:
        hash_commit = service.checkpoint(mensaje)
        ctx.post_system(f"Checkpoint creado: {hash_commit}")
    except Exception as exc:
        ctx.post_error(f"No se pudo crear el checkpoint: {exc}")


async def cmd_restore(ctx: CommandContext, args: str) -> None:
    """Restaura archivos del proyecto desde un checkpoint Git."""
    proyecto = _require_project(ctx)
    hash_commit = args.strip()
    if not hash_commit:
        raise ValueError("Uso: /restore <hash_checkpoint>")
    from herramientas.services.git_checkpoint import GitCheckpointService

    service = GitCheckpointService(proyecto)
    try:
        service.restore(hash_commit)
        ctx.post_system(f"Proyecto restaurado a: {hash_commit}")
    except Exception as exc:
        ctx.post_error(f"No se pudo restaurar: {exc}")


async def cmd_doctor(ctx: CommandContext, _args: str) -> None:
    """Ejecuta el diagnóstico del sistema y muestra resultados."""
    from herramientas.doctor import ejecutar_diagnostico, render_resultados

    ctx.post_system("Ejecutando diagnóstico...")
    resultados, exito = await ejecutar_diagnostico()
    ctx.post_system(render_resultados(resultados))
    if not exito:
        ctx.post_error("Diagnóstico falló en algunos checks.")


async def cmd_dashboard(ctx: CommandContext, _args: str) -> None:
    """Muestra métricas de producción del proyecto activo."""
    proyecto = _require_project(ctx)
    dashboard = DashboardService(
        proyecto=proyecto,
        task_registry=ctx.session.morgen_session.task_registry,
    )
    estado = dashboard.estado_proyecto()
    lineas = [
        f"Proyecto: {estado['proyecto']}",
        f"Arcos/contenedores: {estado['arcos']}",
        f"Capítulos: {estado['capitulos_con_texto']}/{estado['capitulos_total']} "
        f"({estado['progreso_porcentaje']}%)",
        f"Palabras totales: {estado['palabras_totales']}",
        f"Artefactos en staging: {estado['artefactos_en_staging']}",
        f"Tareas aprobadas pendientes: {estado['tareas_pendientes_aprobadas']}",
    ]
    ctx.post_system("\n".join(lineas))


async def cmd_costs(ctx: CommandContext, _args: str) -> None:
    """Muestra el resumen acumulado de costes del proyecto."""
    proyecto = _require_project(ctx)
    dashboard = DashboardService(proyecto=proyecto)
    costes = dashboard.resumen_costes()
    lineas = [
        f"Tokens entrada: {costes.tokens_entrada}",
        f"Tokens salida: {costes.tokens_salida}",
        f"Tokens razonamiento: {costes.tokens_razonamiento}",
        f"Total tokens: {costes.tokens_total}",
        f"Dinero quemado: ${costes.dinero_quemado_usd:.4f} USD",
    ]
    if costes.presupuesto_usd:
        pct = costes.porcentaje_presupuesto()
        lineas.append(f"Presupuesto: ${costes.presupuesto_usd:.2f} USD ({pct}% usado)")
    ctx.post_system("\n".join(lineas))


async def cmd_build(ctx: CommandContext, _args: str) -> None:
    """Genera un borrador del nivel hoja activo."""
    _require_leaf(ctx)
    await use_cases.redactar_capitulo(
        ctx.session.morgen_session,
        ctx.callbacks,
        ctx.spinner_factory,
    )


async def cmd_export(ctx: CommandContext, args: str) -> None:
    """Exporta el nodo activo o el proyecto completo."""
    partes = _split_args(args)
    if ctx.session.is_leaf:
        formato = partes[0] if partes else "epub"
        await use_cases.exportar_capitulo(
            ctx.session.morgen_session,
            ctx.callbacks,
            ctx.spinner_factory,
            formato,
        )
    else:
        formatos: set[str] | None = None
        if partes:
            formato = partes[0].lower()
            if formato not in {"epub", "audio", "video"}:
                raise ValueError(
                    f"Formato '{formato}' no soportado a nivel proyecto. "
                    "Usa: epub, audio o video."
                )
            formatos = {formato}
        await use_cases.exportar_entregables(
            ctx.session.morgen_session,
            ctx.callbacks,
            ctx.spinner_factory,
            formatos=formatos,
        )


async def cmd_autopilot(ctx: CommandContext, args: str) -> None:
    """Planifica o ejecuta el piloto automático."""
    proyecto = _require_project(ctx)
    objetivo = args.strip()
    if objetivo:
        app = ApplicationService(proyecto, llm_client=ctx.session.llm_client)
        plan = await app.planificar_autopilot(objetivo)
        ctx.session.set_pending_autopilot(plan, objetivo)
        ctx.post_system(
            f"Plan generado ({len(plan)} tareas):\n"
            + _format_plan(plan)
            + "\n\nUsa [bold]/accept[/bold] para ejecutar "
            "o [bold]/deny[/bold] para cancelar."
        )
        return

    if ctx.session.pending_autopilot_plan is not None:
        plan = ctx.session.pending_autopilot_plan
        objetivo = ctx.session.pending_autopilot_objective or ""
        ctx.session.clear_pending_autopilot()
        await use_cases.ejecutar_autopilot_plan(
            ctx.session.morgen_session,
            ctx.callbacks,
            ctx.spinner_factory,
            plan,
            objetivo,
        )
        return

    await use_cases.ejecutar_autopilot(
        ctx.session.morgen_session,
        ctx.callbacks,
        ctx.spinner_factory,
    )


def _format_plan(plan: list[dict[str, Any]]) -> str:
    lineas: list[str] = []
    for i, item in enumerate(plan, start=1):
        slugs = item.get("slugs")
        if slugs is None:
            arco = item.get("arco", "")
            capitulo = item.get("capitulo", "")
            slugs = (arco, capitulo) if arco and capitulo else (arco,)
        desc = item.get("descripcion", "Sin descripción")
        lineas.append(f"  {i}. {'/'.join(slugs)} — {desc}")
    return "\n".join(lineas)


async def cmd_accept(ctx: CommandContext, _args: str) -> None:
    """Aplica la confirmación pendiente o ejecuta un plan de autopilot."""
    confirmation = ctx.session.resolve_pending_confirmation(accepted=True)
    if confirmation is not None:
        if confirmation.tool_name == "init_project":
            await _apply_init_project(ctx, confirmation)
            return
        if confirmation.tool_name in NO_STAGING_TOOLS:
            _apply_structure_creation(ctx, confirmation)
            return
        proyecto = _require_project(ctx)
        ruta = ArtifactService(proyecto).aplicar(confirmation.task_id)
        ctx.post_system(f"Aplicado: {ruta}")
        return

    plan = ctx.session.pending_autopilot_plan
    objetivo = ctx.session.pending_autopilot_objective
    if plan is not None:
        ctx.session.clear_pending_autopilot()
        await use_cases.ejecutar_autopilot_plan(
            ctx.session.morgen_session,
            ctx.callbacks,
            ctx.spinner_factory,
            plan,
            objetivo or "",
        )
        return

    ctx.post_error("No hay ninguna confirmación pendiente.")


async def _apply_init_project(ctx: CommandContext, confirmation: Any) -> None:
    """Aplica la creación de un proyecto desde una confirmación pendiente."""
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
    ctx.session.set_active_project(slug)
    ctx.post_system(f"Proyecto creado y activado: {slug}")


def _apply_structure_creation(ctx: CommandContext, confirmation: Confirmation) -> None:
    """Aplica una creación estructural confirmada por el usuario."""
    proyecto = _require_project(ctx)
    msg = aplicar_confirmacion_estructural(
        proyecto, confirmation.tool_name, confirmation.arguments
    )
    ctx.post_success(msg)


async def cmd_deny(ctx: CommandContext, _args: str) -> None:
    """Rechaza la confirmación pendiente o cancela el plan de autopilot."""
    confirmation = ctx.session.resolve_pending_confirmation(accepted=False)
    if confirmation is not None:
        if confirmation.tool_name == "init_project":
            ctx.post_system(
                f"Creación de proyecto rechazada: {confirmation.task_id}"
            )
            return
        if confirmation.tool_name in NO_STAGING_TOOLS:
            ctx.post_system(f"Creación descartada: {confirmation.task_id}")
            return
        proyecto = _require_project(ctx)
        ArtifactService(proyecto).rechazar(confirmation.task_id)
        ctx.post_system(f"Rechazado: {confirmation.task_id}")
        return

    if ctx.session.pending_autopilot_plan is not None:
        ctx.session.clear_pending_autopilot()
        ctx.post_system("Autopilot cancelado.")
        return

    ctx.post_error("No hay ninguna confirmación pendiente.")


async def cmd_tools(ctx: CommandContext, _args: str) -> None:
    """Lista las herramientas disponibles según el modo actual."""
    registry: ToolRegistryLike
    if ctx.session.project:
        registry = ToolRegistry(
            proyecto=ctx.session.project,
            task_registry=ctx.session.morgen_session.task_registry,
        )
    else:
        registry = GlobalToolRegistry(session=ctx.session)
    ctx.post_system(registry.renderizar_esquema())


def cmd_model(ctx: CommandContext, args: str) -> None:
    """Abre el selector de modelos o cambia directamente."""
    partes = _split_args(args)
    if not partes or partes[0] == "list":
        if ctx.open_model_picker is not None:
            ctx.open_model_picker()
            return
        ctx.post_system(_render_model_list())
        return

    proveedor = partes[0]
    modelo = partes[1] if len(partes) > 1 else None
    ctx.session.change_llm(proveedor, modelo)
    llm = ctx.session.llm_client
    actual = (
        f"{getattr(llm, 'proveedor', proveedor)} / "
        f"{getattr(llm, 'model', modelo or 'default')}"
    )
    ctx.post_system(f"Modelo cambiado a {actual}")


def _render_model_list(proveedor: str | None = None) -> str:
    lineas = []
    if proveedor:
        prov = proveedor.lower()
        modelos = MODELOS_POR_PROVEEDOR.get(prov, [])
        if not modelos:
            return (
                f"No tengo modelos de referencia para `{proveedor}`. "
                "Puedes indicar cualquier modelo soportado."
            )
        lineas.append(f"Modelos conocidos para `{prov}`:")
        lineas.extend(f"- {m}" for m in modelos)
    else:
        lineas.append("Proveedores y modelos de referencia:")
        for prov, modelos in MODELOS_POR_PROVEEDOR.items():
            lineas.append(f"- `{prov}`: {', '.join(modelos)}")
    lineas.append("")
    lineas.append("Uso: `/model <proveedor> [modelo]`")
    return "\n".join(lineas)


def cmd_save(ctx: CommandContext, _args: str) -> None:
    """Persiste el historial de chat."""
    ctx.session.save_chat()
    ctx.post_system("Chat guardado.")


def cmd_chat(ctx: CommandContext, args: str) -> None:
    """Gestiona sesiones de chat del nodo hoja activo.

    Sin argumentos abre el picker de chats de la TUI. Los subcomandos siguen
    disponibles para scripts.
    """
    partes = _split_args(args)
    if not partes:
        if ctx.open_chat_picker is not None:
            ctx.open_chat_picker()
            return
        raise ValueError("Uso: /chat list|new|open|rename|delete|save")

    if partes[0] == "list":
        sesiones = ctx.session.list_chat_sessions()
        if not sesiones:
            ctx.post_system("No hay chats registrados para este nodo.")
            return
        ctx.post_system("Chats disponibles:\n" + "\n".join(f"- {s}" for s in sesiones))
        return
    if partes[0] == "new":
        nombre = partes[1] if len(partes) > 1 else None
        if not ctx.session.is_leaf:
            raise ValueError("Selecciona un nodo hoja antes de crear un chat.")
        nombre_final = ctx.session.new_chat_session(nombre)
        ctx.post_system(f"Nuevo chat creado: {nombre_final}")
        return
    if partes[0] == "open":
        if len(partes) < 2:
            raise ValueError("Uso: /chat open <nombre>")
        ctx.session.switch_chat_session(partes[1])
        ctx.post_system(f"Chat activo: {partes[1]}")
        return
    if partes[0] == "rename":
        if len(partes) < 3:
            raise ValueError("Uso: /chat rename <viejo> <nuevo>")
        ctx.session.rename_chat_session(partes[1], partes[2])
        ctx.post_system(f"Chat renombrado: {partes[1]} → {partes[2]}")
        return
    if partes[0] == "delete":
        if len(partes) < 2:
            raise ValueError("Uso: /chat delete <nombre>")
        ctx.session.delete_chat_session(partes[1])
        ctx.post_system(f"Chat eliminado: {partes[1]}")
        return
    if partes[0] == "save":
        ctx.session.save_chat()
        ctx.post_system("Chat guardado.")
        return
    raise ValueError(f"Subcomando desconocido: {partes[0]}")


async def cmd_create(ctx: CommandContext, args: str) -> None:
    """Crea proyectos, niveles o personajes."""
    sub, pos, flags = _parse_create_args(args)

    if sub == "project":
        await _cmd_create_project(ctx, pos, flags)
        return
    if sub in {"arc", "arco"}:
        await _cmd_create_arc(ctx, pos, flags)
        return
    if sub in {"chapter", "capitulo"}:
        await _cmd_create_chapter(ctx, pos, flags)
        return
    if sub in {"level", "nivel"}:
        await _cmd_create_level(ctx, pos, flags)
        return
    if sub in {"character", "personaje"}:
        await _cmd_create_character(ctx, pos, flags)
        return

    ctx.post_error(
        "Uso: /create project|arc|chapter|level|character ...\n"
        "Ejemplos:\n"
        "  /create project mi_obra --nombre 'Mi Obra' --esquema novela\n"
        "  /create arc genesis --titulo 'Génesis'\n"
        "  /create chapter 001_genesis despertar --titulo 'El Despertar'\n"
        "  /create level 001_parte 001_capitulo intro --titulo 'Intro'\n"
        "  /create character 'Vlad Tepes' --rol protagonista"
    )


async def _cmd_create_project(
    ctx: CommandContext, pos: list[str], flags: dict[str, str]
) -> None:
    if not pos:
        raise ValueError("Falta el slug del proyecto.")
    slug = pos[0]
    structure = StructureService()
    preview = structure.preview_init_project(
        slug=slug,
        nombre=flags.get("nombre"),
        genero=flags.get("genero", "fantasia"),
        subgenero=flags.get("subgenero", ""),
        tono=flags.get("tono", "oscuro"),
        estilo=flags.get("estilo", "tercera_persona_cercana"),
        pov=flags.get("pov", "tercera_persona"),
        voz=flags.get("voz", ""),
        narrador=flags.get("narrador", ""),
        publico=flags.get("publico", "adulto_joven"),
        longitud=flags.get("longitud", "novela_estandar"),
        tipo_obra=flags.get("tipo_obra", "novela"),
        esquema=flags.get("esquema"),
        objetivo=flags.get("objetivo", ""),
    )
    ctx.session.add_pending_confirmation(
        Confirmation(
            tool_name="init_project",
            task_id=slug,
            preview=preview,
            arguments={
                "slug": slug,
                "nombre": flags.get("nombre"),
                "tipo_obra": flags.get("tipo_obra", "novela"),
                "esquema": flags.get("esquema"),
                "genero": flags.get("genero", "fantasia"),
                "subgenero": flags.get("subgenero", ""),
                "tono": flags.get("tono", "oscuro"),
                "estilo": flags.get("estilo", "tercera_persona_cercana"),
                "pov": flags.get("pov", "tercera_persona"),
                "voz": flags.get("voz"),
                "narrador": flags.get("narrador"),
                "publico": flags.get("publico", "adulto_joven"),
                "longitud": flags.get("longitud", "novela_estandar"),
                "objetivo": flags.get("objetivo", ""),
            },
        )
    )
    ctx.post_system(
        preview + "\n\nUsa [bold]/accept[/bold] para crearlo "
        "o [bold]/deny[/bold] para cancelar."
    )


async def _cmd_create_arc(
    ctx: CommandContext, pos: list[str], flags: dict[str, str]
) -> None:
    proyecto = _require_project(ctx)
    if not pos:
        raise ValueError("Falta el slug del arco.")
    slug = pos[0]
    titulo = flags.get("titulo") or slug.replace("_", " ").title()
    structure = StructureService(proyecto)
    preview = structure.preview_create_arc(
        proyecto=proyecto,
        slug=slug,
        titulo=titulo,
        tipo_arco=flags.get("tipo", "desarrollo"),
    )
    ctx.session.add_pending_confirmation(
        Confirmation(
            tool_name="create_arc",
            task_id=f"{proyecto}/{slug}",
            preview=preview,
            arguments={
                "slug": slug,
                "titulo": titulo,
                "tipo_arco": flags.get("tipo", "desarrollo"),
            },
        )
    )
    ctx.post_system(
        preview + "\n\nUsa [bold]/accept[/bold] para crearlo "
        "o [bold]/deny[/bold] para cancelar."
    )


async def _cmd_create_chapter(
    ctx: CommandContext, pos: list[str], flags: dict[str, str]
) -> None:
    proyecto = _require_project(ctx)
    if len(pos) < 2:
        raise ValueError("Uso: /create chapter <arco> <slug> [--titulo ...]")
    arco, slug = pos[0], pos[1]
    titulo = flags.get("titulo") or slug.replace("_", " ").title()
    structure = StructureService(proyecto)
    preview = structure.preview_create_chapter(
        proyecto=proyecto,
        arco=arco,
        slug=slug,
        titulo=titulo,
        beat=flags.get("beat", "desarrollo"),
        tension=int(flags.get("tension", "5")),
        emocion=flags.get("emocion", "inquietud"),
    )
    ctx.session.add_pending_confirmation(
        Confirmation(
            tool_name="create_chapter",
            task_id=f"{proyecto}/{arco}/{slug}",
            preview=preview,
            arguments={
                "arco": arco,
                "slug": slug,
                "titulo": titulo,
                "beat": flags.get("beat", "desarrollo"),
                "tension": int(flags.get("tension", "5")),
                "emocion": flags.get("emocion", "inquietud"),
            },
        )
    )
    ctx.post_system(
        preview + "\n\nUsa [bold]/accept[/bold] para crearlo "
        "o [bold]/deny[/bold] para cancelar."
    )


async def _cmd_create_level(
    ctx: CommandContext, pos: list[str], flags: dict[str, str]
) -> None:
    proyecto = _require_project(ctx)
    if len(pos) < 2:
        raise ValueError(
            "Uso: /create level <slugs_padres...> <slug> [--titulo ...]"
        )
    *padres, slug = pos
    titulo = flags.get("titulo") or slug.replace("_", " ").title()
    structure = StructureService(proyecto)
    preview = structure.preview_create_level(
        proyecto, *padres, slug=slug, titulo=titulo
    )
    ctx.session.add_pending_confirmation(
        Confirmation(
            tool_name="create_level",
            task_id=f"{proyecto}/{'/'.join([*padres, slug])}",
            preview=preview,
            arguments={"padres": list(padres), "slug": slug, "titulo": titulo},
        )
    )
    ctx.post_system(
        preview + "\n\nUsa [bold]/accept[/bold] para crearlo "
        "o [bold]/deny[/bold] para cancelar."
    )


async def _cmd_create_character(
    ctx: CommandContext, pos: list[str], flags: dict[str, str]
) -> None:
    proyecto = _require_project(ctx)
    if not pos:
        raise ValueError("Falta el nombre del personaje.")
    nombre = " ".join(pos)
    structure = StructureService(proyecto)
    preview = structure.preview_create_character(
        proyecto=proyecto,
        nombre=nombre,
        rol=flags.get("rol", "secundario"),
    )
    ctx.session.add_pending_confirmation(
        Confirmation(
            tool_name="create_character",
            task_id=f"{proyecto}/personajes/{nombre}",
            preview=preview,
            arguments={"nombre": nombre, "rol": flags.get("rol", "secundario")},
        )
    )
    ctx.post_system(
        preview + "\n\nUsa [bold]/accept[/bold] para crearlo "
        "o [bold]/deny[/bold] para cancelar."
    )


async def cmd_stream(ctx: CommandContext, args: str) -> None:
    """Genera una respuesta en streaming y la muestra token a token."""
    from herramientas.conversational_cli.renderer import StreamingMessage

    llm = ctx.session.llm_client
    if llm is None:
        ctx.post_error("No hay cliente LLM disponible.")
        return
    user_prompt = args.strip()
    if not user_prompt:
        ctx.post_error("Uso: /stream <mensaje>")
        return

    ctx.session.store.add_user(user_prompt)
    ctx.post(
        ctx.renderer.render_message("user", user_prompt), classes="user-msg"
    )

    system_prompt = (
        "Eres el agente conversacional de MORGENSTERN. "
        "Responde siempre en español y usa Markdown."
    )
    chunks: list[str] = []
    streaming_widget: StreamingMessage | None = None
    if ctx.display_hook is not None:
        streaming_widget = StreamingMessage()
        ctx.post(streaming_widget, classes="assistant-msg")
    try:
        stream = llm.generate_stream(system_prompt, user_prompt)
        async for chunk in stream:
            chunks.append(chunk)
            if streaming_widget is not None:
                streaming_widget.update_text("".join(chunks))
            await asyncio.sleep(0)
    except Exception as exc:
        ctx.post_error(f"Error en streaming: {exc}")
        return

    final_text = "".join(chunks)
    if streaming_widget is not None:
        streaming_widget.finalize(final_text)
    else:
        ctx.post(
            ctx.renderer.render_message("assistant", final_text),
            classes="assistant-msg",
        )
    ctx.session.store.add_assistant(final_text)
    ctx.post_system("Streaming finalizado.")


def cmd_goal(ctx: CommandContext, args: str) -> None:
    """Establece o borra el objetivo de sesión."""
    goal = args.strip()
    ctx.session.set_goal(goal or None)
    if goal:
        ctx.post_system(f"Objetivo de sesión: {goal}")
    else:
        ctx.post_system("Objetivo de sesión borrado.")


def cmd_auto(ctx: CommandContext, _args: str) -> None:
    """Activa o desactiva el modo automático."""
    ctx.session.set_auto_mode(not ctx.session.auto_mode)
    estado = "activado" if ctx.session.auto_mode else "desactivado"
    ctx.post_system(f"Modo automático {estado}.")


async def cmd_plan(ctx: CommandContext, args: str) -> None:
    """Planifica tareas para el objetivo actual o el argumento recibido."""
    proyecto = _require_project(ctx)
    objetivo = args.strip() or ctx.session.goal
    if not objetivo:
        raise ValueError("No hay objetivo. Usa /goal o pasa uno como argumento.")
    app = ApplicationService(proyecto, llm_client=ctx.session.llm_client)
    plan = await app.planificar_autopilot(objetivo)
    ctx.session.set_pending_autopilot(plan, objetivo)
    ctx.post_system(
        f"Plan generado ({len(plan)} tareas):\n"
        + _format_plan(plan)
        + "\n\nUsa [bold]/accept[/bold] para ejecutar "
        "o [bold]/deny[/bold] para cancelar."
    )


def cmd_todo(ctx: CommandContext, args: str) -> None:
    """Gestiona tareas personales del TODO list."""
    from herramientas.conversational_cli.models import TodoItem

    partes = _split_args(args)
    if not partes or partes[0] == "list":
        items = ctx.session.todo_items
        if not items:
            ctx.post_system("No hay tareas pendientes.")
            return
        lineas = []
        for item in items:
            icon = {"active": "▶", "done": "✓", "failed": "✗"}.get(
                item.status.value, "○"
            )
            lineas.append(f"{icon} [{item.status.value}] {item.text}")
        ctx.post_system("\n".join(lineas))
        return

    accion = partes[0]
    if accion == "add" and len(partes) > 1:
        text = " ".join(partes[1:])
        item_id = f"todo-{len(ctx.session.todo_items) + 1}"
        ctx.session.add_todo(TodoItem(id=item_id, text=text))
        ctx.post_system(f"Tarea añadida: {text}")
        return

    if accion in {"done", "fail", "remove"} and len(partes) > 1:
        item_id = partes[1]
        target = ctx.session.find_todo(item_id)
        if target is None:
            ctx.post_error(f"Tarea no encontrada: {item_id}")
            return
        if accion == "done":
            target.mark_done()
            ctx.post_system(f"Tarea completada: {target.text}")
        elif accion == "fail":
            target.mark_failed()
            ctx.post_system(f"Tarea marcada como fallida: {target.text}")
        else:
            ctx.session.todo_items = [i for i in ctx.session.todo_items if i.id != item_id]
            ctx.post_system(f"Tarea eliminada: {target.text}")
        return

    if accion == "clear":
        ctx.session.clear_todos()
        ctx.post_system("Tareas limpiadas.")
        return

    ctx.post_error(
        "Uso: /todo [list|add <texto>|done <id>|fail <id>|remove <id>|clear]"
    )


def cmd_provider(ctx: CommandContext, _args: str) -> None:
    """Lista los proveedores LLM soportados."""
    llm = ctx.session.llm_client
    actual = getattr(llm, "proveedor", "desconocido")
    lineas = ["Proveedores soportados:"]
    for prov in PROVEEDORES_SOPORTADOS:
        marker = " → activo" if prov == actual else ""
        lineas.append(f"- {prov}{marker}")
    lineas.append("")
    lineas.append("Uso: /model <proveedor> [modelo]")
    ctx.post_system("\n".join(lineas))


def cmd_fallback(ctx: CommandContext, args: str) -> None:
    """Muestra el estado del fallback local."""
    enabled, provider = _fallback_status()
    estado = "activado" if enabled else "desactivado"
    ctx.post_system(
        f"Fallback local {estado}"
        + (f" (proveedor: {provider})" if enabled else "")
        + "\nConfigura LLM_LOCAL_FALLBACK_ENABLED y LLM_FALLBACK_PROVIDER para cambiarlo."
    )


def cmd_copy(ctx: CommandContext, _args: str) -> None:
    """Copia el último mensaje del asistente al portapapeles."""
    last = ctx.session.store.last_assistant_message()
    if not last:
        ctx.post_error("No hay mensajes del asistente para copiar.")
        return
    if copy_to_clipboard(last):
        ctx.post_system("Último mensaje copiado al portapapeles.")
    else:
        ctx.post_error("No se pudo copiar al portapapeles.")


def _app_activa() -> Any | None:
    """Devuelve la app Textual activa, si el comando corre dentro de una."""
    try:
        from textual.context import active_app

        return active_app.get()
    except Exception:
        return None


def cmd_theme(ctx: CommandContext, args: str) -> None:
    """Alterna entre tema claro y oscuro."""
    modo = args.strip().lower() or "oscuro"
    if modo not in {"claro", "oscuro"}:
        ctx.post_error("Modos soportados: claro, oscuro")
        return
    theme_mod.set_theme(modo)
    app = getattr(ctx, "app", None) or _app_activa()
    if app is not None:
        refresh_theme = getattr(app, "refresh_theme", None)
        if callable(refresh_theme):
            refresh_theme()
    ctx.post_system(f"Tema cambiado a: {modo}")


async def cmd_preview(ctx: CommandContext, _args: str) -> None:
    """Muestra un preview del nodo o proyecto activo."""
    proyecto = _require_project(ctx)
    slugs = ctx.session.slugs
    schema = cargar_esquema_proyecto(proyecto, root_dir=ROOT_DIR)
    lineas = [f"Proyecto: {proyecto} ({schema.slug})"]
    if slugs:
        ruta = schema.ruta_nivel(proyecto, *slugs, root_dir=ROOT_DIR)
        lineas.append(f"Nodo: {'/'.join(slugs)}")
        lineas.append(f"Ruta: {ruta}")
        if ruta.exists():
            md_files = sorted(ruta.glob("*.md"))
            lineas.append(f"Archivos markdown: {len(md_files)}")
    else:
        lineas.append("Nodo: raíz del proyecto")
    ctx.post_system("\n".join(lineas))


def cmd_diffs(ctx: CommandContext, _args: str) -> None:
    """Lista diffs pendientes del autopilot."""
    proyecto = ctx.session.project
    if not proyecto:
        ctx.post_system("No hay proyecto activo.")
        return
    artefactos = ArtifactService(proyecto).listar_artefactos()
    diffs = [a.task_id for a in artefactos if a.aceptado is None]
    if not diffs:
        ctx.post_system("No hay diffs pendientes.")
        return
    ctx.post_system("Difs pendientes:\n" + "\n".join(f"- {d}" for d in diffs))


async def cmd_context(ctx: CommandContext, args: str) -> None:
    """Muestra el contexto activo o recupera contexto relevante del nodo."""
    query = args.strip()

    if not query:
        # Resumen del contexto activo (a prueba de tontos).
        lineas = ["[bold]Contexto activo[/bold]"]
        proyecto = ctx.session.project
        if proyecto:
            lineas.append(f"Proyecto: {proyecto}")
            node_label = "/".join(ctx.session.slugs) if ctx.session.slugs else "raíz"
            lineas.append(f"Nodo: {node_label}")
            lineas.append(f"Nivel hoja: {'sí' if ctx.session.is_leaf else 'no'}")
        else:
            lineas.append("Proyecto: (modo global)")

        llm = ctx.session.llm_client
        prov = getattr(llm, "proveedor", "?") if llm else "?"
        model = getattr(llm, "model", "?") if llm else "?"
        lineas.append(f"Modelo: {prov}/{model}")

        if ctx.session.goal:
            lineas.append(f"Objetivo: {ctx.session.goal}")
        if ctx.session.auto_mode:
            lineas.append("Modo: AUTO")

        todos = ctx.session.todo_items
        if todos:
            activas = sum(1 for t in todos if t.status.value == "active")
            hechas = sum(1 for t in todos if t.status.value == "done")
            lineas.append(f"Tareas: {len(todos)} ({activas} activas, {hechas} hechas)")

        history = ctx.session.store.to_chat_history()
        lineas.append(f"Mensajes en historial: {len(history)}")

        try:
            from herramientas.services.context_shield import ContextShield

            shield = ContextShield(modelo=model, llm_client=llm)
            tokens = shield.tokens_usados(history)
            lineas.append(f"Tokens estimados: {tokens}")
        except Exception:
            lineas.append("Tokens estimados: (no disponible)")

        ctx.post_system("\n".join(lineas))
        return

    proyecto = _require_project(ctx)
    from herramientas.services import ContextRetriever

    retriever = ContextRetriever(proyecto)
    resultados = await retriever.recuperar(query, top_k=5)
    if not resultados:
        ctx.post_system("No se encontró contexto relevante.")
        return
    lineas = [f"Contexto relevante para '{query}':"]
    for idx, res in enumerate(resultados, start=1):
        source = getattr(res, "source", getattr(res, "fuente", "?"))
        text = getattr(res, "text", getattr(res, "fragmento", str(res)))
        lineas.append(f"{idx}. [{source}] {text[:250]}...")
    ctx.post_system("\n".join(lineas))


async def cmd_lore(ctx: CommandContext, _args: str) -> None:
    """Muestra lore canónico del proyecto activo."""
    proyecto = _require_project(ctx)
    from herramientas.services import CanonIndex

    canon = CanonIndex(proyecto, root_dir=ROOT_DIR)
    lineas = ["Lore canónico:"]
    lineas.append(f"Personajes: {', '.join(canon.personajes) or '(ninguno)'}")
    lineas.append(f"Lugares: {', '.join(canon.lugares) or '(ninguno)'}")
    lineas.append(f"Reglas: {len(canon.reglas)}")
    eventos = sum(len(v) for v in canon.eventos_por_anio.values())
    lineas.append(f"Eventos cronológicos: {eventos}")
    ctx.post_system("\n".join(lineas))


def cmd_history(ctx: CommandContext, args: str) -> None:
    """Muestra el historial de chat con paginación y búsqueda básica."""
    query: str | None = None
    limit: int | None = 20

    tokens = _split_args(args)
    if tokens:
        if tokens[0].lower() == "all":
            limit = None
        elif tokens[0].lower() == "search" and len(tokens) > 1:
            query = " ".join(tokens[1:]).lower()
            limit = None
        else:
            try:
                limit = max(1, int(tokens[0]))
            except ValueError:
                raise ValueError(
                    "Uso: /history [n|all|search <query>]"
                ) from None

    history = ctx.session.store.to_chat_history()
    if not history:
        ctx.post_system("No hay historial.")
        return

    if query:
        filtered = [
            (i, msg)
            for i, msg in enumerate(history)
            if query in str(msg.get("content", "")).lower()
            or query in str(msg.get("role", "")).lower()
        ]
    else:
        filtered = list(enumerate(history))
        if limit is not None:
            filtered = filtered[-limit:]

    if not filtered:
        ctx.post_system("No hay mensajes que coincidan con la búsqueda.")
        return

    lineas = [f"Historial ({len(filtered)} de {len(history)} mensajes):"]
    for idx, msg in filtered:
        role = msg.get("role", "?")
        content = str(msg.get("content", ""))
        # Cortar líneas largas de forma legible.
        snippet = content.replace("\n", " ")[:280]
        if len(content) > 280:
            snippet += "..."
        lineas.append(f"[{idx:3}] {role:10} {snippet}")
    ctx.post_system("\n".join(lineas))


COMMAND_HANDLERS: dict[str, CommandHandler] = {
    # Ayuda y sesión
    "/help": cmd_help,
    "/exit": cmd_exit,
    "/clear": cmd_clear,
    # Navegación (singular + plural)
    "/project": cmd_project,
    "/projects": cmd_project,
    "/global": cmd_global,
    "/node": cmd_node,
    "/nodes": cmd_node,
    "/chat": cmd_chat,
    "/chats": cmd_chat,
    # Modelo
    "/model": cmd_model,
    "/models": cmd_model,
    "/provider": cmd_provider,
    "/fallback": cmd_fallback,
    "/stream": cmd_stream,
    # Creación
    "/create": cmd_create,
    # Acciones de producción
    "/build": cmd_build,
    "/export": cmd_export,
    "/autopilot": cmd_autopilot,
    "/plan": cmd_plan,
    "/accept": cmd_accept,
    "/deny": cmd_deny,
    # Información
    "/status": cmd_status,
    "/dashboard": cmd_dashboard,
    "/costs": cmd_costs,
    "/preview": cmd_preview,
    "/diffs": cmd_diffs,
    "/context": cmd_context,
    "/lore": cmd_lore,
    "/history": cmd_history,
    "/tools": cmd_tools,
    # Mantenimiento
    "/checkpoint": cmd_checkpoint,
    "/restore": cmd_restore,
    "/doctor": cmd_doctor,
    # Configuración de sesión
    "/goal": cmd_goal,
    "/auto": cmd_auto,
    "/todo": cmd_todo,
    "/copy": cmd_copy,
    "/theme": cmd_theme,
    "/save": cmd_save,
}


async def execute_command(ctx: CommandContext, command: str, args: str) -> Any:
    """Ejecuta un comando slash y renderiza el resultado."""
    handler = COMMAND_HANDLERS.get(command)
    if handler is None:
        ctx.post_error(f"Comando desconocido: {command}")
        return None
    try:
        result = handler(ctx, args)
        if hasattr(result, "__await__"):
            return await result
        return result
    except SystemExit:
        raise
    except Exception as exc:
        logger.exception("Error ejecutando el comando %s", command)
        ctx.post_error(str(exc))
        return None
