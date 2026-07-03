"""CLI headless de MORGENSTERN para CI/CD y automatización."""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from herramientas import config, setup_assistant
from herramientas import doctor as doctor_mod
from herramientas import paths as paths_mod
from herramientas.services import (
    ArtifactService,
    AutopilotHaltedError,
    AutopilotWorker,
    FlightMode,
    NotificationService,
    StateMachine,
    TaskRegistry,
    ToolRegistry,
)
from herramientas.services.delivery_pipeline import DeliveryPipeline
from herramientas.services.git_checkpoint import GitCheckpointError, GitCheckpointService


def _proyecto_valido(proyecto: str) -> Path:
    ruta = paths_mod.ruta_proyecto(proyecto)
    if not ruta.exists():
        raise SystemExit(f"Proyecto '{proyecto}' no encontrado en {ruta}")
    return ruta


async def _generar_borrador(task: Any) -> Any:
    from herramientas import tui_services

    proveedor = os.getenv("LLM_PROVIDER", "mock")
    return await tui_services.servicio_generar_borrador(
        task.proyecto,
        task.arco,
        task.capitulo,
        proveedor_llm=proveedor,
        negative_constraints=getattr(task, "negative_constraints", None),
        temperatura=getattr(task, "temperatura", None),
    )


async def cmd_build(args: argparse.Namespace) -> int:
    """Genera un borrador para un capítulo y lo guarda como versión."""
    _proyecto_valido(args.proyecto)
    arco = args.arco
    capitulo = args.capitulo
    if not arco or not capitulo:
        raise SystemExit("--arco y --capitulo son obligatorios.")

    respuesta = await _generar_borrador(
        type("Task", (), {"proyecto": args.proyecto, "arco": arco, "capitulo": capitulo})()
    )
    contenido = respuesta.texto if hasattr(respuesta, "texto") else str(respuesta)

    artifact_service = ArtifactService(args.proyecto)
    artifact = artifact_service.crear_artefacto(
        arco=arco,
        capitulo=capitulo,
        tipo="redaccion",
        contenido=contenido,
    )
    ruta = artifact_service.aplicar(artifact.task_id)
    print(f"Borrador generado: {ruta}")
    return 0


async def cmd_export(args: argparse.Namespace) -> int:
    """Exporta entregables EPUB/audio/vídeo."""
    _proyecto_valido(args.proyecto)
    pipeline = DeliveryPipeline(
        proyecto=args.proyecto,
        titulo=args.titulo,
        autor=args.autor,
    )
    resultado = await pipeline.exportar()

    formatos = args.formato.split(",") if args.formato else ["epub", "audio", "video"]
    codigo = 0
    for fmt in formatos:
        paso = resultado.get(fmt)
        if not paso or not paso.get("ok"):
            print(f"[FAIL] {fmt}: {paso.get('error') if paso else 'no ejecutado'}")
            codigo = 1
        else:
            extra = " (cached)" if paso.get("skipped") else ""
            print(f"[OK] {fmt}{extra}: {paso.get('ruta', paso.get('rutas'))}")
    return codigo


async def cmd_autopilot(args: argparse.Namespace) -> int:
    """Ejecuta el piloto automático para un proyecto."""
    _proyecto_valido(args.proyecto)
    state_machine = StateMachine(FlightMode.AUTO_RUNNING, proyecto=args.proyecto)
    task_registry = TaskRegistry(proyecto=args.proyecto)
    task_registry.cargar()

    if args.plan and Path(args.plan).exists():
        descripcion = Path(args.plan).read_text(encoding="utf-8")
    else:
        descripcion = "Producir capítulos pendientes"

    task_registry.limpiar()
    ruta_arcos = paths_mod.ruta_proyecto(args.proyecto) / "arcos"
    if ruta_arcos.exists():
        for ruta_arco in sorted(ruta_arcos.iterdir()):
            if not ruta_arco.is_dir():
                continue
            ruta_capitulos = ruta_arco / "capitulos"
            if not ruta_capitulos.exists():
                continue
            for ruta_cap in sorted(ruta_capitulos.iterdir()):
                if not ruta_cap.is_dir():
                    continue
                task_registry.agregar(
                    proyecto=args.proyecto,
                    arco=ruta_arco.name,
                    capitulo=ruta_cap.name,
                    modo="escritura",
                    descripcion=descripcion,
                )

    for tarea in task_registry.listar():
        task_registry.aprobar(tarea.id)

    worker = AutopilotWorker(
        state_machine=state_machine,
        task_registry=task_registry,
        artifact_service=ArtifactService(args.proyecto),
        tool_registry=ToolRegistry(
            proyecto=args.proyecto,
            task_registry=task_registry,
        ),
        generar_borrador=_generar_borrador,
        max_intentos=args.max_intentos,
        on_log=lambda msg: print(msg),
        notification_service=NotificationService(),
    )

    try:
        await worker.run()
    except AutopilotHaltedError as exc:
        print(f"Autopilot detenido: {exc}", file=sys.stderr)
        return 1
    return 0


async def cmd_doctor(args: argparse.Namespace) -> int:
    """Ejecuta el diagnostico de dependencias y credenciales."""
    resultados, exito = await doctor_mod.ejecutar_diagnostico()
    doctor_mod.imprimir_resultados(resultados, exito)
    if getattr(args, "json", False):
        import json

        print(
            json.dumps(
                [
                    {"componente": r.componente, "estado": r.estado, "mensaje": r.mensaje}
                    for r in resultados
                ],
                ensure_ascii=False,
                indent=2,
            )
        )
    return 0 if exito else 1


async def cmd_prueba(args: argparse.Namespace) -> int:
    """Ejecuta la demo de validación de Kimi y el pipeline completo."""
    from herramientas.services.demo_tester import ejecutar_demo_completo
    exito, mensaje = await ejecutar_demo_completo(on_log_fn=print)
    return 0 if exito else 1


async def cmd_config(args: argparse.Namespace) -> int:
    """Asistente interactivo de configuracion de entorno."""
    env_path = Path(args.env) if args.env else Path(".env")
    valores = setup_assistant.configuracion_interactiva(
        env_path=env_path,
        root_dir=Path(args.root) if args.root else None,
    )
    setup_assistant.aplicar_a_entorno(valores)
    print(f"[OK] Configuracion guardada en {env_path}")
    return 0


async def cmd_restore(args: argparse.Namespace) -> int:
    """Restaura un proyecto a un checkpoint Git previo."""
    _proyecto_valido(args.proyecto)
    try:
        servicio = GitCheckpointService(args.proyecto)
        servicio.restaurar(args.checkpoint)
        print(f"Proyecto '{args.proyecto}' restaurado a {args.checkpoint}")
    except GitCheckpointError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    return 0


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="morgen",
        description="CLI headless de MORGENSTERN.",
    )
    subparsers = parser.add_subparsers(dest="comando", required=True)

    build_parser = subparsers.add_parser("build", help="Genera borrador de capítulo.")
    build_parser.add_argument("--proyecto", required=True)
    build_parser.add_argument("--arco", required=True)
    build_parser.add_argument("--capitulo", required=True)
    build_parser.set_defaults(func=cmd_build)

    export_parser = subparsers.add_parser("export", help="Exporta EPUB/audio/vídeo.")
    export_parser.add_argument("--proyecto", required=True)
    export_parser.add_argument("--titulo", default=None)
    export_parser.add_argument("--autor", default="MORGENSTERN")
    export_parser.add_argument(
        "--formato",
        default="epub,audio,video",
        help="Formatos separados por coma: epub,audio,video",
    )
    export_parser.set_defaults(func=cmd_export)

    auto_parser = subparsers.add_parser("autopilot", help="Ejecuta piloto automático.")
    auto_parser.add_argument("--proyecto", required=True)
    auto_parser.add_argument("--plan", help="Ruta a un archivo de plan.")
    auto_parser.add_argument("--max-intentos", type=int, default=3)
    auto_parser.set_defaults(func=cmd_autopilot)

    doctor_parser = subparsers.add_parser("doctor", help="Diagnostico de dependencias y APIs.")
    doctor_parser.add_argument("--json", action="store_true", help="Imprime resultados en JSON.")
    doctor_parser.set_defaults(func=cmd_doctor)

    prueba_parser = subparsers.add_parser(
        "prueba", help="Ejecuta la demo de validación de Kimi y el pipeline completo."
    )
    prueba_parser.set_defaults(func=cmd_prueba)

    config_parser = subparsers.add_parser("config", help="Asistente interactivo de configuracion.")
    config_parser.add_argument("--env", default=".env", help="Ruta al archivo .env a generar.")
    config_parser.add_argument("--root", default=None, help="Raiz del monorepo.")
    config_parser.set_defaults(func=cmd_config)

    restore_parser = subparsers.add_parser("restore", help="Restaura un proyecto a un checkpoint.")
    restore_parser.add_argument("--proyecto", required=True, help="Slug del proyecto.")
    restore_parser.add_argument("--checkpoint", required=True, help="Hash del commit a restaurar.")
    restore_parser.set_defaults(func=cmd_restore)

    return parser.parse_args(argv)


async def main_async(argv: list[str] | None = None) -> int:
    config.configurar_logging()
    args = _parse_args(argv)
    func: Callable[[argparse.Namespace], Any] = args.func
    return int(await func(args))


def main() -> int:
    return asyncio.run(main_async())


if __name__ == "__main__":
    sys.exit(main())
