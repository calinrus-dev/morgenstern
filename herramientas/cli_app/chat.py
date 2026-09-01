"""Lógica de chat streaming para el CLI de MORGENSTERN.

Soporta:
- Streaming de tokens con parseo en tiempo real de <think>.
- Renderizado de respuesta con rich.Markdown vía Live.
- Adjuntos de archivos.
- Recuperación híbrida de contexto (TF-IDF + embeddings).
- Modo agente con AgentLoop + ToolRegistry cuando hay proyecto activo.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from rich.markup import escape
from rich.text import Text

from herramientas import paths as paths_mod
from herramientas.cli_app.session import MorgenSession
from herramientas.cli_app.theme import theme
from herramientas.cli_app.view import CLIView, _InlineSpinner, _rich_to_ansi
from herramientas.services import (
    AgentLoop,
    BudgetExceededError,
    ContextRetriever,
    FlightMode,
    MemoryCompactor,
    ToolRegistry,
)
from herramientas.services.models import CostSnapshot


def _ruta_chat_persistente(session: MorgenSession, sesion: str | None = None) -> Path | None:
    """Devuelve la ruta de persistencia del chat activo o None.

    Delega en ``MorgenSession._ruta_chat_persistente``, que soporta esquemas
    multinivel vía ``slugs``. El fallback solo cubre dobles de sesión
    simplificados (tests) sin ese método.
    """
    metodo = getattr(session, "_ruta_chat_persistente", None)
    if callable(metodo):
        ruta = metodo(sesion)
        return Path(ruta) if ruta else None
    nodo = session.active_node
    if not nodo:
        return None
    nombre = sesion or session.chat_session
    ruta_nodo = getattr(nodo, "ruta", None)
    if ruta_nodo:
        base = Path(ruta_nodo) / ".agentes"
        if nombre == "default":
            return base / "sesion_chat.json"
        return base / "chats" / f"{nombre}.json"
    proyecto = getattr(nodo, "proyecto", None)
    arco = getattr(nodo, "arco", None)
    capitulo = getattr(nodo, "capitulo", None)
    if not proyecto or not arco or not capitulo:
        return None
    return paths_mod.ruta_chat(proyecto, arco, capitulo, nombre)


def _registrar_mensaje(
    session: MorgenSession,
    view: CLIView,
    rol: str,
    mensaje: str,
    *,
    pensamiento: str | None = None,
    guardar: bool = True,
) -> None:
    """Registra un mensaje en el historial y lo muestra."""
    ts = time.strftime("%H:%M")
    entrada: dict[str, Any] = {"rol": rol, "mensaje": mensaje, "timestamp": ts}
    if pensamiento:
        entrada["pensamiento"] = pensamiento
    session.chat_history.append(entrada)

    if rol == "user":
        view.print_rich(Text.assemble(
            ("❯ ", f"bold {theme('accent_blue')}"),
            (f"({ts})", f"dim {theme('fg_secondary')}"),
        ))
        view.print_rich(Text(mensaje, style=f"fg:{theme('fg_primary')}"))
        view.print_rich(Text("─" * 60, style=f"fg:{theme('fg_dim')}"))
        view.print_rich("")
    elif rol == "agente":
        view.print_rich(Text.assemble(
            ("Morgenstern ", f"bold {theme('accent_purple')}"),
            (f"({ts})", f"dim {theme('fg_secondary')}"),
        ))
        if pensamiento:
            view.print_rich(
                Text(" ⠂ Thinking Process...", style=f"dim {theme('fg_secondary')}")
            )
            for linea in pensamiento.splitlines():
                view.print_rich(
                    Text(f"    │ {linea}", style=f"fg:{theme('fg_dim')} italic")
                )
            view.print_rich("")
        view.print_markdown(mensaje)
        view.print_rich(Text("─" * 60, style=f"fg:{theme('fg_dim')}"))
        view.print_rich("")
    else:
        view.print_rich(Text.assemble(
            (f"⚙️ {rol.capitalize()} ", f"bold {theme('fg_primary')}"),
            (f"({ts})", f"dim {theme('fg_secondary')}"),
        ))
        view.print_text(mensaje)
        view.print_rich(Text("─" * 60, style=f"fg:{theme('fg_dim')}"))
        view.print_rich("")

    if guardar:
        _guardar_chat(session)


def _guardar_chat(session: MorgenSession) -> None:
    """Persiste el historial de chat actual."""
    ruta = _ruta_chat_persistente(session)
    if ruta is None:
        return
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_suffix(".tmp")
    tmp.write_text(json.dumps(session.chat_history, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(ruta)


async def _construir_contexto_chat(
    session: MorgenSession, view: CLIView, mensaje: str
) -> list[str]:
    """Construye líneas de contexto para el prompt."""
    lineas: list[str] = []
    if session.active_project:
        lineas.append(f"Proyecto activo: {session.active_project}")
    if session.active_node:
        lineas.append(f"Nodo activo: {session.active_node.tipo}")
        if getattr(session.active_node, "arco", None):
            lineas.append(f"Arco: {session.active_node.arco}")
        if getattr(session.active_node, "capitulo", None):
            lineas.append(f"Capítulo: {session.active_node.capitulo}")
    lineas.append(f"Modo de vuelo: {session.state_machine.modo.name}")

    try:
        recuperador = ContextRetriever(proyecto=session.active_project or "")
        recuperados = await recuperador.recuperar(mensaje, top_k=3)
        if recuperados:
            lineas.append("Documentos relevantes del proyecto:")
            for doc in recuperados:
                lineas.append(f"- {doc.ruta} (score {doc.score})")
                lineas.append(f"  {doc.fragmento[:300].replace(chr(10), ' ')}")
    except Exception as exc:
        view.log(f"Recuperación de contexto falló: {exc}", style="warning")

    return lineas


async def _compactar_memoria_si_necesario(session: MorgenSession, view: CLIView) -> None:
    """Compacta el historial si el compactor lo considera necesario."""
    nodo = session.active_node
    if not nodo or not getattr(nodo, "arco", None) or not getattr(nodo, "capitulo", None):
        return
    compactor = MemoryCompactor(llm_client=session.llm_client)
    if not compactor.necesita_compactar(session.chat_history):
        return
    try:
        resultado = await compactor.compactar(
            session.chat_history,
            proyecto=nodo.proyecto or session.active_project or "",
            arco=nodo.arco,
            capitulo=nodo.capitulo,
            sesion=session.chat_session,
        )
        _registrar_mensaje(
            session,
            view,
            "system",
            f"Memoria compactada ({resultado.mensajes_resumidos} mensajes).",
            guardar=True,
        )
    except Exception as exc:
        view.log(f"No se pudo compactar memoria: {exc}", style="warning")


# ── Gestión de sesiones ──────────────────────────────────────────────────


def _cambiar_sesion_chat(session: MorgenSession, view: CLIView, nombre: str) -> bool:
    """Cambia la sesión activa validando el nombre. Devuelve True si tuvo éxito."""
    setter = getattr(session, "set_chat_session", None)
    try:
        if callable(setter):
            setter(nombre)
        else:
            if not nombre or "/" in nombre or "\\" in nombre:
                raise ValueError("El nombre de sesión no puede contener separadores de ruta.")
            session.chat_session = nombre
    except ValueError as exc:
        view.notify(f"Sesión inválida: {exc}", severity="warning")
        return False
    return True


def _listar_sesiones_chat(session: MorgenSession) -> list[str]:
    """Lista las sesiones de chat disponibles delegando en la sesión."""
    listar = getattr(session, "list_chat_sessions", None)
    if callable(listar):
        return list(listar())
    ruta_default = _ruta_chat_persistente(session, "default")
    if ruta_default is None:
        return []
    sesiones: list[str] = []
    if ruta_default.exists():
        sesiones.append("default")
    ruta_dir = ruta_default.parent / "chats"
    if ruta_dir.exists():
        sesiones.extend(sorted(p.stem for p in ruta_dir.glob("*.json")))
    return sesiones


def _cargar_historial_chat(session: MorgenSession, view: CLIView) -> list[dict[str, Any]]:
    """Carga el historial persistido de la sesión activa."""
    cargar = getattr(session, "load_chat", None)
    if callable(cargar):
        return list(cargar())
    ruta = _ruta_chat_persistente(session)
    if ruta and ruta.exists():
        try:
            data = json.loads(ruta.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return data
        except Exception as exc:
            view.log(f"No se pudo cargar el chat: {exc}", style="warning")
    return []


async def gestionar_chat(
    session: MorgenSession, view: CLIView, accion: str, args: list[str]
) -> None:
    """Ejecuta acciones de gestión de sesiones de chat."""
    nodo = session.active_node
    if not nodo or not getattr(nodo, "capitulo", None):
        view.notify("Selecciona un capítulo para gestionar sesiones de chat.", severity="warning")
        return

    if accion == "nuevo":
        if not args:
            view.notify("Uso: /chat nuevo <nombre>", severity="warning")
            return
        if not _cambiar_sesion_chat(session, view, args[0]):
            return
        session.chat_history.clear()
        _registrar_mensaje(session, view, "system", f"Sesión '{args[0]}' iniciada.")
    elif accion == "listar":
        sesiones = _listar_sesiones_chat(session)
        if not sesiones:
            view.log("No hay sesiones de chat guardadas.", style="warning")
            return
        view.print_text("Sesiones de chat: " + ", ".join(sesiones))
    elif accion == "cargar":
        if not args:
            view.notify("Uso: /chat cargar <nombre>", severity="warning")
            return
        if not _cambiar_sesion_chat(session, view, args[0]):
            return
        session.chat_history.clear()
        session.chat_history.extend(_cargar_historial_chat(session, view))
        view.notify(f"Sesión '{session.chat_session}' cargada")
    elif accion == "borrar":
        if not args:
            view.notify("Uso: /chat borrar <nombre>", severity="warning")
            return
        ruta = _ruta_chat_persistente(session, args[0])
        if ruta and ruta.exists():
            ruta.unlink()
            view.notify(f"Sesión '{args[0]}' eliminada")
            if session.chat_session == args[0]:
                _cambiar_sesion_chat(session, view, "default")
                session.chat_history.clear()
        else:
            view.notify(f"No existe la sesión '{args[0]}'", severity="warning")
    elif accion == "renombrar":
        if len(args) < 2:
            view.notify("Uso: /chat renombrar <viejo> <nuevo>", severity="warning")
            return
        viejo, nuevo = args[0], args[1]
        ruta_vieja = _ruta_chat_persistente(session, viejo)
        ruta_nueva = _ruta_chat_persistente(session, nuevo)
        if not ruta_vieja or not ruta_vieja.exists() or not ruta_nueva:
            view.notify(f"No existe la sesión '{viejo}'", severity="warning")
            return
        ruta_nueva.parent.mkdir(parents=True, exist_ok=True)
        ruta_vieja.rename(ruta_nueva)
        if session.chat_session == viejo:
            _cambiar_sesion_chat(session, view, nuevo)
        view.notify(f"Sesión renombrada a '{nuevo}'")


# ── Chat streaming ───────────────────────────────────────────────────────


class _ThinkStreamParser:
    """Máquina de estados para separar prosa y bloques ``<think>`` en streaming.

    Mantiene un buffer persistente y retiene los prefijos parciales de
    ``<think>``/``</think>`` partidos entre tokens, de modo que ningún
    fragmento de tag se emite como texto visible y ningún token de
    pensamiento se vuelca en la respuesta.
    """

    _TAG_APERTURA = "<think>"
    _TAG_CIERRE = "</think>"

    def __init__(self) -> None:
        self.en_pensamiento = False
        self._buffer = ""

    def feed(self, token: str) -> list[tuple[str, str]]:
        """Procesa un token y devuelve eventos ``(kind, texto)`` emitibles.

        ``kind`` es ``"prosa"`` o ``"think"``. El texto retenido por ser
        prefijo parcial de un tag no se emite hasta confirmarse.
        """
        self._buffer += token
        eventos: list[tuple[str, str]] = []
        while self._buffer:
            tag = self._TAG_CIERRE if self.en_pensamiento else self._TAG_APERTURA
            idx = self._buffer.find(tag)
            if idx >= 0:
                if idx > 0:
                    eventos.append((self._kind(), self._buffer[:idx]))
                self._buffer = self._buffer[idx + len(tag):]
                self.en_pensamiento = not self.en_pensamiento
                continue
            retenido = self._longitud_prefijo_parcial(self._buffer, tag)
            emitible = self._buffer[: len(self._buffer) - retenido]
            if emitible:
                eventos.append((self._kind(), emitible))
            self._buffer = self._buffer[len(emitible):]
            break
        return eventos

    def flush(self) -> list[tuple[str, str]]:
        """Vacía el buffer restante al cerrar el stream."""
        if not self._buffer:
            return []
        eventos = [(self._kind(), self._buffer)]
        self._buffer = ""
        return eventos

    def _kind(self) -> str:
        return "think" if self.en_pensamiento else "prosa"

    @staticmethod
    def _longitud_prefijo_parcial(texto: str, tag: str) -> int:
        """Longitud del sufijo de `texto` que es prefijo propio de `tag`."""
        for i in range(min(len(texto), len(tag) - 1), 0, -1):
            if texto.endswith(tag[:i]):
                return i
        return 0


async def _stream_directo(
    session: MorgenSession,
    view: CLIView,
    system: str,
    prompt: str,
) -> None:
    """Stream directo del LLM con parseo robusto de <think> entre tokens."""
    respuesta_completa = ""
    pensamiento = ""
    parser = _ThinkStreamParser()

    def _emitir(eventos: list[tuple[str, str]]) -> None:
        nonlocal respuesta_completa, pensamiento
        for kind, texto in eventos:
            if not texto:
                continue
            if kind == "think":
                pensamiento += texto
                view.render_thinking(texto)
            else:
                respuesta_completa += texto
                view._append(_rich_to_ansi(escape(texto)))

    spinner: _InlineSpinner | None = view.spinner("Pensando...")
    assert spinner is not None
    spinner.start()
    try:
        assert session.llm_client is not None
        stream = session.llm_client.generate_stream(system, prompt)
        async for token in stream:
            if spinner is not None:
                await spinner.stop()
                spinner = None
                ts = time.strftime("%H:%M")
                view.print_rich(Text.assemble(
                    ("Morgenstern ", f"bold {theme('accent_purple')}"),
                    (f"({ts})", f"dim {theme('fg_secondary')}"),
                ))

            estaba_en_pensamiento = parser.en_pensamiento
            _emitir(parser.feed(token))
            if estaba_en_pensamiento and not parser.en_pensamiento:
                view.print_rich("")

        # Al cerrar el stream, vaciar cualquier resto pendiente.
        _emitir(parser.flush())

        if spinner is not None:
            await spinner.stop()
        view._append("\n")

        texto_limpio = respuesta_completa.strip()
        pensamiento_limpio = pensamiento.strip() or None
        if texto_limpio:
            view.print_markdown(texto_limpio)
        session.chat_history.append(
            {
                "rol": "agente",
                "mensaje": texto_limpio,
                "pensamiento": pensamiento_limpio,
                "timestamp": time.strftime("%H:%M"),
            }
        )
        _guardar_chat(session)
    except BudgetExceededError as exc:
        if spinner is not None:
            await spinner.stop()
        _registrar_mensaje(session, view, "system", f"🚨 Freno de emergencia: {exc}")
    except Exception as exc:
        if spinner is not None:
            await spinner.stop()
        _registrar_mensaje(session, view, "agente", f"Error en streaming: {exc}")


def _cliente_proveedor_modelo(session: MorgenSession) -> tuple[str, str]:
    """Devuelve proveedor/modelo del cliente LLM activo."""
    cliente = session.llm_client
    proveedor = getattr(cliente, "proveedor", "mock")
    modelo = getattr(cliente, "model", "mock")
    if proveedor == "composite":
        primario = getattr(cliente, "primario", None)
        if primario is not None:
            proveedor = getattr(primario, "proveedor", proveedor)
            modelo = getattr(primario, "model", modelo)
    return proveedor, modelo


def _formatear_coste(cost: CostSnapshot) -> str:
    """Devuelve una cadena legible de tokens y coste estimado."""
    tokens_in = getattr(cost, "tokens_entrada", 0)
    tokens_out = getattr(cost, "tokens_salida", 0)
    return f"{tokens_in:,} in / {tokens_out:,} out ({tokens_in + tokens_out:,} total)"


def _resumen_herramientas(historial: list[dict[str, Any]]) -> list[str]:
    """Extrae un resumen de las herramientas ejecutadas en el historial."""
    resumen: list[str] = []
    for mensaje in historial:
        if mensaje.get("role") == "assistant":
            for tc in mensaje.get("tool_calls", []):
                nombre = tc.get("function", {}).get("name", "tool")
                args = tc.get("function", {}).get("arguments", "{}")
                resumen.append(f"- `{nombre}` {args}")
    return resumen


def _mostrar_tareas(session: MorgenSession, view: CLIView) -> None:
    """Muestra el todo-list de tareas del proyecto si hay alguna."""
    try:
        tareas = session.task_registry.listar()
    except Exception as exc:
        view.log(f"No se pudieron listar tareas: {exc}", style="warning")
        return
    if not tareas:
        return
    lineas = ["**Tareas:**"]
    for t in tareas:
        lineas.append(f"- {t.id} [{t.status.value}] {t.arco}/{t.capitulo}")
    view.print_markdown("\n".join(lineas))


async def _chat_agente(session: MorgenSession, view: CLIView, mensaje: str) -> None:
    """Chat con AgentLoop + ToolRegistry cuando hay proyecto activo.

    El agente puede leer, planificar y crear artefactos en staging. Antes de
    aplicar cualquier cambio, pide confirmación explícita al usuario.
    """
    proyecto = session.active_project
    if not proyecto:
        return
    assert session.llm_client is not None
    system = _cargar_system_prompt(session)
    tool_registry = ToolRegistry(
        proyecto=proyecto,
        task_registry=session.task_registry,
    )
    agente = AgentLoop(
        llm_client=session.llm_client,
        system_prompt=system,
        tool_registry=tool_registry,
        max_steps=5,
    )
    contexto = await _construir_contexto_chat(session, view, mensaje)
    spinner: _InlineSpinner | None = view.spinner("Agente pensando...")
    assert spinner is not None
    spinner.start()
    try:
        resultado = await agente.run(mensaje, context_lines=contexto)
        await spinner.stop()

        if resultado.pensamientos:
            view.print_rich(
                Text(" ⠂ Thinking Process...", style=f"dim {theme('fg_secondary')}")
            )
            pensamiento_completo = "\n".join(resultado.pensamientos)
            for linea in pensamiento_completo.splitlines():
                view.print_rich(
                    Text(f"    │ {linea}", style=f"fg:{theme('fg_dim')} italic")
                )
            view.print_rich("")

        resumen_tools = _resumen_herramientas(resultado.historial)
        if resumen_tools:
            for tool in resumen_tools:
                tool_clean = tool.replace("- ", "").replace("`", "").strip()
                view.print_rich(Text.assemble(
                    (" ⠂ Calling tool: ", f"dim {theme('fg_secondary')}"),
                    (tool_clean, f"fg:{theme('accent_purple')}"),
                ))
            view.print_rich("")

        view.print_markdown(resultado.texto)
        _mostrar_tareas(session, view)
        view.log(f"Coste agente: {_formatear_coste(resultado.cost)}", style="dim")
        view.print_rich(Text("─" * 60, style=f"fg:{theme('fg_dim')}"))
        view.print_rich("")

        if resultado.pending_confirmation:
            session.pending_confirmation = resultado.pending_confirmation
            session.state_machine.transicionar(FlightMode.WAITING_HUMAN)
            task_id = resultado.pending_confirmation.get("task_id", "desconocido")
            preview = resultado.pending_confirmation.get("preview", "")
            tool_name = resultado.pending_confirmation.get("tool_name", "")
            view.print_text("")
            view.print_text(f"📝 Confirmación pendiente: {task_id}")
            if preview:
                if tool_name == "create_artifact":
                    view.render_diff(preview, title="Diff propuesto")
                else:
                    view.print_text("Preview:")
                    view.print_text(preview)
            view.print_text(
                "Usa /aceptar, /denegar o /modificar <feedback> para continuar."
            )

        session.chat_history.append(
            {
                "rol": "agente",
                "mensaje": resultado.texto,
                "pensamiento": (
                    "\n".join(resultado.pensamientos) if resultado.pensamientos else None
                ),
                "timestamp": time.strftime("%H:%M"),
            }
        )
        _guardar_chat(session)
    except BudgetExceededError as exc:
        await spinner.stop()
        _registrar_mensaje(session, view, "system", f"🚨 Freno de emergencia: {exc}")
    except Exception as exc:
        await spinner.stop()
        _registrar_mensaje(session, view, "agente", f"Error del agente: {exc}")


def _cargar_system_prompt(session: MorgenSession) -> str:
    """Carga el system prompt del proyecto o el global."""
    if session.active_project:
        ruta_proyecto: Path = (
            paths_mod.ROOT_DIR
            / "proyectos"
            / session.active_project
            / ".agentes"
            / "prompts"
            / "agente_tui_v2.md"
        )
        if ruta_proyecto.exists():
            return ruta_proyecto.read_text(encoding="utf-8")
        ruta_legacy: Path = ruta_proyecto.with_name("agente_tui.md")
        if ruta_legacy.exists():
            return ruta_legacy.read_text(encoding="utf-8")
    ruta_global: Path = paths_mod.ROOT_DIR / "herramientas" / "prompts" / "agente_tui_v2.md"
    if ruta_global.exists():
        return ruta_global.read_text(encoding="utf-8")
    ruta_legacy_global: Path = ruta_global.with_name("agente_tui.md")
    if ruta_legacy_global.exists():
        return ruta_legacy_global.read_text(encoding="utf-8")
    return (
        "Eres un asistente experto en la factoría MORGENSTERN. "
        "Responde en español, de forma concisa y útil."
    )


async def enviar_chat_stream(session: MorgenSession, mensaje: str, view: CLIView) -> None:
    """Envía un mensaje de chat al agente con streaming.

    El agente está siempre disponible. Si hay un proyecto activo se usa
    AgentLoop + ToolRegistry; si no, se responde directamente con el system
    prompt global.
    """
    if not mensaje:
        return
    if not session.llm_client:
        _registrar_mensaje(
            session,
            view,
            "agente",
            "El cliente LLM no está disponible. Configura LLM_PROVIDER=mock o una API key.",
        )
        return

    adjunto = getattr(session, "archivo_adjunto", None)
    if adjunto:
        ruta, contenido = adjunto
        mensaje = f"[Adjunto: {ruta}]\n{contenido}\n\n{mensaje}"
        session.archivo_adjunto = None

    _registrar_mensaje(session, view, "user", mensaje, guardar=False)
    await _compactar_memoria_si_necesario(session, view)

    if session.active_project:
        await _chat_agente(session, view, mensaje)
    else:
        system = _cargar_system_prompt(session)
        contexto = await _construir_contexto_chat(session, view, mensaje)
        prompt = "\n\n".join([*contexto, f"Usuario: {mensaje}"])
        if session.context_shield:
            prompt = session.context_shield.proteger_texto(prompt)
        await _stream_directo(session, view, system, prompt)
