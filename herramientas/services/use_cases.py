"""Casos de uso del CLI de MORGENSTERN.

Wrappers async testeables que orquestan ApplicationService y reportan progreso
exclusivamente a través de callbacks. No tocan la consola directamente.

Ubicación neutra compartida por las distintas interfaces de usuario
(``conversational_cli`` y la legacy ``cli_app``), que los importan desde aquí.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, Protocol, TypeVar, cast

from herramientas.services.application_service import ApplicationService
from herramientas.services.artifact_service import ArtifactService
from herramientas.services.autopilot_worker import AutopilotHaltedError, AutopilotWorker
from herramientas.services.models import Artifact, Task, ValidationResult
from herramientas.services.session_state import MorgenSession
from herramientas.services.tooling import ToolRegistry

LogCallback = Callable[[str], None]
PhaseCallback = Callable[[int, int, str], None]
ResultCallback = Callable[[str], None]


class UseCaseCallbacks:
    """Conjunto de callbacks de UI para un caso de uso."""

    def __init__(
        self,
        log: LogCallback,
        phase: PhaseCallback,
        ok: ResultCallback,
        fail: ResultCallback,
    ) -> None:
        self.log = log
        self.phase = phase
        self.ok = ok
        self.fail = fail



class Spinner(Protocol):
    """Objeto spinner con start/stop asíncrono."""

    def start(self) -> None: ...
    async def stop(self) -> None: ...


SpinnerFactory = Callable[[str], Spinner]
T = TypeVar("T")

async def _tarea_con_progreso(
    coro: Awaitable[T],
    callbacks: UseCaseCallbacks,
    spinner_factory: SpinnerFactory,
) -> T:
    """Envuelve una corutina con un spinner y reporta fallos por callback."""
    spinner = spinner_factory("Ejecutando...")
    spinner.start()
    try:
        return await coro
    except Exception as exc:
        callbacks.fail(str(exc))
        raise
    finally:
        await spinner.stop()


def _extraer_slugs(session: MorgenSession) -> tuple[str, tuple[str, ...]]:
    """Devuelve (proyecto, slugs) del nodo activo."""
    nodo = session.active_node
    proyecto = getattr(nodo, "proyecto", None)
    slugs = getattr(nodo, "slugs", None)
    arco = getattr(nodo, "arco", None)
    capitulo = getattr(nodo, "capitulo", None)
    if not proyecto:
        raise ValueError("Se requiere un proyecto activo.")
    if slugs:
        return cast(str, proyecto), tuple(slugs)
    if arco and capitulo:
        return cast(str, proyecto), (cast(str, arco), cast(str, capitulo))
    raise ValueError("Se requiere un nivel hoja activo.")


def _extraer_scope(session: MorgenSession) -> tuple[str, str, str]:
    """Devuelve (proyecto, arco, capítulo) del nodo activo (legacy/novela)."""
    nodo = session.active_node
    proyecto = getattr(nodo, "proyecto", None)
    arco = getattr(nodo, "arco", None)
    capitulo = getattr(nodo, "capitulo", None)
    if not all([proyecto, arco, capitulo]):
        raise ValueError("Se requiere un capítulo activo.")
    return cast(str, proyecto), cast(str, arco), cast(str, capitulo)


async def redactar_capitulo(
    session: MorgenSession,
    callbacks: UseCaseCallbacks,
    spinner_factory: SpinnerFactory,
) -> None:
    """Genera un borrador del nivel hoja activo y lo deja en staging."""
    proyecto, slugs = _extraer_slugs(session)
    app = ApplicationService(proyecto, llm_client=session.llm_client)
    display_id = "/".join(slugs)

    callbacks.phase(1, 3, f"Construyendo contexto para {proyecto}/{display_id}")
    callbacks.phase(2, 3, "Generando borrador con LLM...")
    artifact = await _tarea_con_progreso(
        app.generar_borrador(*slugs),
        callbacks,
        spinner_factory,
    )
    callbacks.phase(3, 3, "Registrando artefacto en staging")
    callbacks.ok(f"Borrador generado: {artifact.task_id}")


async def auditar_capitulo(
    session: MorgenSession,
    callbacks: UseCaseCallbacks,
    spinner_factory: SpinnerFactory,
) -> str:
    """Audita el nivel hoja activo y devuelve el análisis."""
    proyecto, slugs = _extraer_slugs(session)
    app = ApplicationService(proyecto, llm_client=session.llm_client)

    callbacks.phase(1, 2, "Auditando capítulo con LLM...")
    texto = cast(
        str,
        await _tarea_con_progreso(
            app.auditar_capitulo(*slugs),
            callbacks,
            spinner_factory,
        ),
    )
    callbacks.ok("Auditoría completada")
    return texto


async def validar_capitulo(
    session: MorgenSession,
    callbacks: UseCaseCallbacks,
    spinner_factory: SpinnerFactory,
) -> bool:
    """Valida el nivel hoja activo según las reglas del motor."""
    proyecto, slugs = _extraer_slugs(session)
    app = ApplicationService(proyecto)

    callbacks.phase(1, 1, "Validando capítulo...")
    resultado = cast(
        ValidationResult,
        await _tarea_con_progreso(
            asyncio.to_thread(app.validar_capitulo, *slugs),
            callbacks,
            spinner_factory,
        ),
    )
    if resultado.ok:
        callbacks.ok("Validación APROBADA")
    else:
        callbacks.fail("Validación RECHAZADA")
        for fallo in resultado.fallos:
            callbacks.fail(f"  - {fallo}")
    return resultado.ok


async def compilar_proyecto(
    session: MorgenSession,
    callbacks: UseCaseCallbacks,
    spinner_factory: SpinnerFactory,
) -> Path:
    """Compila el proyecto activo a EPUB."""
    proyecto = session.active_project
    if not proyecto:
        raise ValueError("Se requiere un proyecto activo.")

    app = ApplicationService(proyecto)
    callbacks.phase(1, 2, "Compilando capítulos a EPUB...")
    ruta_salida = cast(
        Path,
        await _tarea_con_progreso(
            asyncio.to_thread(app.compilar),
            callbacks,
            spinner_factory,
        ),
    )
    callbacks.ok(f"EPUB generado: {ruta_salida}")
    return ruta_salida


async def renderizar_audio(
    session: MorgenSession,
    callbacks: UseCaseCallbacks,
    spinner_factory: SpinnerFactory,
) -> str:
    """Renderiza el audiolibro del proyecto activo."""
    proyecto = session.active_project
    if not proyecto:
        raise ValueError("Se requiere un proyecto activo.")

    app = ApplicationService(proyecto)
    callbacks.phase(1, 2, "Renderizando audiolibro...")
    rutas = cast(
        list[Path],
        await _tarea_con_progreso(
            app.renderizar_audio(),
            callbacks,
            spinner_factory,
        ),
    )
    callbacks.ok(f"Audio generado: {len(rutas)} archivo(s)")
    return str(rutas[0]) if rutas else "Audio renderizado correctamente."


async def renderizar_video(
    session: MorgenSession,
    callbacks: UseCaseCallbacks,
    spinner_factory: SpinnerFactory,
) -> str:
    """Renderiza el vídeo del proyecto activo."""
    proyecto = session.active_project
    if not proyecto:
        raise ValueError("Se requiere un proyecto activo.")

    app = ApplicationService(proyecto)
    callbacks.phase(1, 2, "Renderizando vídeo...")
    ruta = cast(
        Path,
        await _tarea_con_progreso(
            app.renderizar_video(),
            callbacks,
            spinner_factory,
        ),
    )
    callbacks.ok(f"Vídeo generado: {ruta}")
    return str(ruta)


async def exportar_entregables(
    session: MorgenSession,
    callbacks: UseCaseCallbacks,
    spinner_factory: SpinnerFactory,
    formatos: set[str] | None = None,
) -> dict[str, Any]:
    """Exporta EPUB, audio y/o vídeo del proyecto activo.

    Si ``formatos`` es None se exportan los tres entregables.
    """
    proyecto = session.active_project
    if not proyecto:
        raise ValueError("Se requiere un proyecto activo.")

    app = ApplicationService(proyecto)
    callbacks.phase(1, 3, "Exportando entregables...")
    resultado = cast(
        dict[str, Any],
        await _tarea_con_progreso(
            app.exportar_entregables(formatos),
            callbacks,
            spinner_factory,
        ),
    )
    pasos = ["epub", "audio", "video"] if formatos is None else sorted(formatos)
    for paso in pasos:
        info = resultado.get(paso, {})
        if info.get("ok"):
            if paso == "audio":
                rutas = info.get("rutas", [])
                callbacks.ok(f"{paso.upper()} generado: {len(rutas)} archivo(s)")
            else:
                callbacks.ok(f"{paso.upper()} generado: {info.get('ruta')}")
        else:
            error = info.get("error", "error desconocido")
            callbacks.fail(f"{paso.upper()} falló: {error}")
    return resultado


async def exportar_capitulo(
    session: MorgenSession,
    callbacks: UseCaseCallbacks,
    spinner_factory: SpinnerFactory,
    formato: str,
) -> Path:
    """Exporta el nivel hoja activo a Markdown o EPUB."""
    proyecto, slugs = _extraer_slugs(session)
    app = ApplicationService(proyecto)

    if formato in {"md", "markdown"}:
        ruta = cast(
            Path,
            await _tarea_con_progreso(
                asyncio.to_thread(app.exportar_markdown, *slugs),
                callbacks,
                spinner_factory,
            ),
        )
        callbacks.ok(f"Markdown exportado: {ruta}")
    else:
        ruta = cast(
            Path,
            await _tarea_con_progreso(
                asyncio.to_thread(app.compilar, *slugs),
                callbacks,
                spinner_factory,
            ),
        )
        callbacks.ok(f"EPUB exportado: {ruta}")
    return ruta


async def exportar_arco(
    session: MorgenSession,
    callbacks: UseCaseCallbacks,
    spinner_factory: SpinnerFactory,
    formato: str,
) -> Path:
    """Exporta el contenedor activo a Markdown o EPUB."""
    nodo = session.active_node
    proyecto = getattr(nodo, "proyecto", None)
    arco = getattr(nodo, "arco", None)
    capitulo = getattr(nodo, "capitulo", None)
    if not proyecto or not arco:
        raise ValueError("Se requiere un arco activo.")
    slugs = tuple(
        getattr(nodo, "slugs", None) or (
            (arco, capitulo) if capitulo else (arco,)
        )
    )
    tipo = getattr(nodo, "tipo", "capitulo")
    # Si estamos en un nodo hoja, el contenedor padre es slugs[:-1].
    slugs_contenedor = slugs if tipo in {"obra", "arco", "parte", "tomo"} else slugs[:-1]
    if not slugs_contenedor:
        raise ValueError("Se requiere un arco activo.")
    app = ApplicationService(proyecto)

    if formato in {"md", "markdown"}:
        ruta = cast(
            Path,
            await _tarea_con_progreso(
                asyncio.to_thread(app.exportar_markdown, *slugs_contenedor),
                callbacks,
                spinner_factory,
            ),
        )
        callbacks.ok(f"Markdown exportado: {ruta}")
    else:
        ruta = cast(
            Path,
            await _tarea_con_progreso(
                asyncio.to_thread(app.compilar, *slugs_contenedor),
                callbacks,
                spinner_factory,
            ),
        )
        callbacks.ok(f"EPUB exportado: {ruta}")
    return ruta


async def exportar_obra(
    session: MorgenSession,
    callbacks: UseCaseCallbacks,
    spinner_factory: SpinnerFactory,
    formato: str,
) -> Path:
    """Exporta la obra completa a Markdown o EPUB."""
    proyecto = session.active_project
    if not proyecto:
        raise ValueError("Se requiere un proyecto activo.")
    app = ApplicationService(proyecto)

    if formato in {"md", "markdown"}:
        ruta = cast(
            Path,
            await _tarea_con_progreso(
                asyncio.to_thread(app.exportar_markdown),
                callbacks,
                spinner_factory,
            ),
        )
        callbacks.ok(f"Markdown exportado: {ruta}")
    else:
        ruta = cast(
            Path,
            await _tarea_con_progreso(
                asyncio.to_thread(app.compilar),
                callbacks,
                spinner_factory,
            ),
        )
        callbacks.ok(f"EPUB exportado: {ruta}")
    return ruta


async def inyectar_cambios(
    session: MorgenSession,
    callbacks: UseCaseCallbacks,
    spinner_factory: SpinnerFactory,
    feedback: str = "",
) -> Path:
    """Aplica cambios del cliente sobre el nivel hoja activo."""
    proyecto, slugs = _extraer_slugs(session)
    app = ApplicationService(proyecto, llm_client=session.llm_client)

    callbacks.phase(1, 2, "Aplicando cambios del cliente...")
    ruta = cast(
        Path,
        await _tarea_con_progreso(
            app.reescribir_capitulo(*slugs, instrucciones=feedback),
            callbacks,
            spinner_factory,
        ),
    )
    callbacks.ok(f"Cambios aplicados: {ruta}")
    return ruta


async def ejecutar_autopilot(
    session: MorgenSession,
    callbacks: UseCaseCallbacks,
    spinner_factory: SpinnerFactory,
) -> None:
    """Ejecuta el piloto automático sobre las tareas aprobadas."""
    await _ejecutar_autopilot_interno(session, callbacks, spinner_factory)


async def ejecutar_autopilot_plan(
    session: MorgenSession,
    callbacks: UseCaseCallbacks,
    spinner_factory: SpinnerFactory,
    plan: list[dict[str, Any]],
    objetivo: str = "",
) -> None:
    """Registra un plan de tareas y ejecuta el piloto automático."""
    proyecto = session.active_project
    if not proyecto:
        raise ValueError("Se requiere un proyecto activo.")

    session.task_registry.limpiar()
    for item in plan:
        slugs = item.get("slugs")
        if not slugs:
            arco = item.get("arco")
            capitulo = item.get("capitulo")
            if not arco or not capitulo:
                continue
            slugs = (arco, capitulo)
        descripcion = item.get("descripcion") or objetivo or "Producir nivel"
        tarea = session.task_registry.agregar(
            proyecto,
            *slugs,
            modo="escritura",
            descripcion=descripcion,
        )
        session.task_registry.aprobar(tarea.id)

    callbacks.log(f"Autopilot: {len(plan)} tareas aprobadas para '{objetivo}'")
    await _ejecutar_autopilot_interno(session, callbacks, spinner_factory)


async def _ejecutar_autopilot_interno(
    session: MorgenSession,
    callbacks: UseCaseCallbacks,
    spinner_factory: SpinnerFactory,
) -> None:
    """Crea el worker de autopilot y ejecuta las tareas aprobadas."""
    proyecto = session.active_project
    if not proyecto:
        raise ValueError("Se requiere un proyecto activo.")

    app = ApplicationService(proyecto, llm_client=session.llm_client)

    async def _generar(tarea: Task) -> Artifact:
        return await app.generar_borrador(
            *tarea.slugs,
            negative_constraints=tarea.negative_constraints,
            temperatura=tarea.temperatura,
        )

    def _on_progress(current: int, total: int) -> None:
        callbacks.phase(current, total, f"Procesando tarea {current}/{total}")

    worker = AutopilotWorker(
        state_machine=session.state_machine,
        task_registry=session.task_registry,
        artifact_service=ArtifactService(proyecto),
        tool_registry=ToolRegistry(
            proyecto=proyecto,
            task_registry=session.task_registry,
        ),
        generar_borrador=_generar,
        max_intentos=3,
        on_log=callbacks.log,
        on_progress=_on_progress,
    )

    spinner = spinner_factory("Autopilot en ejecución...")
    spinner.start()
    try:
        await worker.run()
    except AutopilotHaltedError as exc:
        callbacks.fail(f"Piloto automático abortado: {exc}")
        raise
    except Exception as exc:
        session.state_machine.mutar_a_auto_halted(str(exc))
        callbacks.fail(f"CRITICAL: Piloto automático abortado. {exc}")
        raise
    finally:
        await spinner.stop()
