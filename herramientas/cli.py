"""CLI headless de MORGENSTERN para CI/CD y automatización."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any, NamedTuple

from herramientas import config, setup_assistant
from herramientas import doctor as doctor_mod
from herramientas import paths as paths_mod
from herramientas.services import (
    WORK_SCHEMAS,
    ApplicationService,
    ArtifactService,
    AutopilotHaltedError,
    AutopilotWorker,
    DeliveryPipeline,
    DeliveryPipelineError,
    FlightMode,
    GitCheckpointError,
    GitCheckpointService,
    NotificationService,
    StateMachine,
    StructureService,
    Task,
    TaskRegistry,
    ToolRegistry,
    cargar_esquema_proyecto,
    listar_esquemas,
    versiones_texto,
)
from herramientas.services.autopilot_planner import niveles_hoja_sin_texto
from herramientas.utils.validation import validar_slug


def _proyecto_valido(proyecto: str) -> Path:
    try:
        slug = validar_slug(proyecto, "proyecto")
    except ValueError as exc:
        raise SystemExit(f"Slug de proyecto inválido: {exc}") from exc
    ruta = paths_mod.ruta_proyecto(slug)
    if not ruta.exists():
        raise SystemExit(f"Proyecto '{slug}' no encontrado en {ruta}")
    return ruta


class BuildTask(NamedTuple):
    """Tarea de generación de borrador para un nivel hoja."""

    proyecto: str
    slugs: tuple[str, ...]
    negative_constraints: list[str] | None = None
    temperatura: float | None = None


async def _generar_borrador(task: BuildTask) -> Any:
    app = ApplicationService(task.proyecto)
    return await app.generar_borrador(
        *task.slugs,
        negative_constraints=task.negative_constraints,
        temperatura=task.temperatura,
    )


async def _generar_borrador_desde_task(tarea: Task) -> Any:
    """Adaptador que convierte una tarea del registro en BuildTask."""
    return await _generar_borrador(
        BuildTask(
            proyecto=tarea.proyecto,
            slugs=tarea.slugs,
            negative_constraints=tarea.negative_constraints,
            temperatura=tarea.temperatura,
        )
    )


async def cmd_build(args: argparse.Namespace) -> int:
    """Genera un borrador para un nivel hoja y lo guarda como versión."""
    _proyecto_valido(args.proyecto)
    slugs: tuple[str, ...]
    raw_slugs = getattr(args, "slugs", None)
    if raw_slugs:
        slugs = tuple(raw_slugs)
    elif args.arco and args.capitulo:
        slugs = (args.arco, args.capitulo)
    else:
        raise SystemExit("--slugs o (--arco y --capitulo) son obligatorios.")

    artifact = await _generar_borrador(
        BuildTask(
            proyecto=args.proyecto,
            slugs=slugs,
            negative_constraints=args.negative_constraint or None,
            temperatura=args.temperatura,
        )
    )
    artifact_service = ArtifactService(args.proyecto)
    ruta = artifact_service.aplicar(artifact.task_id)
    print(f"Borrador generado: {ruta}")
    return 0


async def cmd_export(args: argparse.Namespace) -> int:
    """Exporta entregables EPUB/audio/vídeo."""
    _proyecto_valido(args.proyecto)
    formatos_permitidos = {"epub", "audio", "video"}
    formatos = set(args.formato.split(",")) if args.formato else formatos_permitidos
    invalidos = formatos - formatos_permitidos
    if invalidos:
        raise SystemExit(
            f"Formatos invalidos: {sorted(invalidos)}. Permitidos: epub,audio,video"
        )
    slugs = tuple(getattr(args, "slugs", []) or ())
    pipeline = DeliveryPipeline(
        proyecto=args.proyecto,
        titulo=args.titulo,
        autor=args.autor,
        descripcion=args.descripcion,
        serie=args.serie,
        numero_tomo=args.numero_tomo,
        editorial=args.editorial,
        isbn=args.isbn,
        derechos=args.derechos,
        fecha_publicacion=args.fecha_publicacion,
        skip_validacion=args.skip_validacion,
        force=args.force,
        slugs=slugs or None,
    )
    try:
        resultado = await pipeline.exportar(formatos=formatos)
    except DeliveryPipelineError as exc:
        raise SystemExit(str(exc)) from exc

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


async def _run_autopilot_for_project(
    proyecto: str, args: argparse.Namespace
) -> int:
    """Arranca el piloto automático para un proyecto concreto."""
    modo_inicial = FlightMode.AUTO_RESUMING if args.resume else FlightMode.AUTO_RUNNING
    state_machine = StateMachine(modo_inicial, proyecto=proyecto)
    task_registry = TaskRegistry(proyecto=proyecto)
    task_registry.cargar()

    if args.resume:
        reencoladas = task_registry.reencolar_fallidas_por_interrupcion()
        if reencoladas:
            print(f"[Auto] Reencoladas {reencoladas} tarea(s) interrumpidas en '{proyecto}'.")
    else:
        if args.plan and Path(args.plan).exists():
            descripcion = Path(args.plan).read_text(encoding="utf-8")
        else:
            descripcion = "Producir capítulos pendientes"

        task_registry.limpiar()
        force = bool(getattr(args, "force", False))
        if force:
            niveles = [
                (ruta, slugs)
                for ruta, slugs in paths_mod.iter_niveles_hoja_con_slugs(proyecto)
                if slugs
            ]
            omitidos = 0
        else:
            niveles = niveles_hoja_sin_texto(proyecto)
            total = sum(
                1 for _r, s in paths_mod.iter_niveles_hoja_con_slugs(proyecto) if s
            )
            omitidos = total - len(niveles)
        if omitidos:
            print(
                f"[Auto] {omitidos} nivel(es) omitidos en '{proyecto}' por tener "
                "texto ya producido (usa --force para regenerarlos)."
            )
        for _ruta_cap, slugs in niveles:
            task_registry.agregar(
                proyecto,
                *slugs,
                modo="escritura",
                descripcion=descripcion,
            )

        for tarea in task_registry.listar():
            task_registry.aprobar(tarea.id)

    if not task_registry.pendientes_aprobadas():
        print(f"[Auto] No hay tareas pendientes en '{proyecto}'.")
        return 0

    worker = AutopilotWorker(
        state_machine=state_machine,
        task_registry=task_registry,
        artifact_service=ArtifactService(proyecto),
        tool_registry=ToolRegistry(
            proyecto=proyecto,
            task_registry=task_registry,
        ),
        generar_borrador=_generar_borrador_desde_task,
        max_intentos=args.max_intentos,
        max_concurrency=args.max_concurrency,
        on_log=lambda msg: print(f"[{proyecto}] {msg}"),
        notification_service=NotificationService(),
    )

    try:
        await worker.run()
    except AutopilotHaltedError as exc:
        print(f"Autopilot detenido en '{proyecto}': {exc}", file=sys.stderr)
        return 1
    return 0


async def cmd_autopilot(args: argparse.Namespace) -> int:
    """Ejecuta el piloto automático para un proyecto o para todos."""
    if not args.proyecto and not args.all:
        raise SystemExit("--proyecto es obligatorio salvo con --all")
    if args.all:
        return await _cmd_autopilot_all(args)
    _proyecto_valido(args.proyecto)
    return await _run_autopilot_for_project(args.proyecto, args)


async def _cmd_autopilot_all(args: argparse.Namespace) -> int:
    """Descubre proyectos con trabajo pendiente y los procesa."""
    proyectos_dir = paths_mod.PROYECTOS_DIR
    if not proyectos_dir.exists():
        raise SystemExit(f"Directorio de proyectos no encontrado: {proyectos_dir}")

    proyectos_con_trabajo: list[str] = []
    for ruta in sorted(proyectos_dir.iterdir()):
        if not ruta.is_dir() or ruta.name.startswith("_"):
            continue
        registry = TaskRegistry(proyecto=ruta.name)
        registry.cargar()
        tiene_trabajo = bool(registry.pendientes_aprobadas())
        if args.resume:
            # Solo reanudar proyectos con tareas interrumpidas, sin importar si ya hay aprobadas.
            tiene_trabajo = tiene_trabajo or bool(
                [
                    t
                    for t in registry.listar()
                    if t.status.value == "failed"
                    and t.metadata.get("razon_fallo") == "sesion_interrumpida"
                ]
            )
        if tiene_trabajo:
            proyectos_con_trabajo.append(ruta.name)

    if not proyectos_con_trabajo:
        print("No hay proyectos con tareas pendientes.")
        return 0

    max_global = max(
        1,
        args.max_global_concurrency
        or int(os.getenv("AUTOPILOT_MAX_GLOBAL_CONCURRENCY", "2")),
    )
    sem = asyncio.Semaphore(max_global)
    resultados: list[int] = []

    async def _run(proyecto: str) -> None:
        async with sem:
            try:
                resultados.append(await _run_autopilot_for_project(proyecto, args))
            except Exception as exc:
                print(f"[Auto] Error procesando '{proyecto}': {exc}", file=sys.stderr)
                resultados.append(1)

    await asyncio.gather(*(_run(p) for p in proyectos_con_trabajo))
    return 1 if any(resultados) else 0


async def cmd_doctor(args: argparse.Namespace) -> int:
    """Ejecuta el diagnostico de dependencias y credenciales."""
    resultados, exito = await doctor_mod.ejecutar_diagnostico(
        comprobar_red=not getattr(args, "offline", False)
    )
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
    doctor_mod.imprimir_resultados(resultados, exito)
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


async def cmd_gc(args: argparse.Namespace) -> int:
    """Limpia checkpoints antiguos del proyecto."""
    _proyecto_valido(args.proyecto)
    servicio = GitCheckpointService(args.proyecto)
    try:
        preview = servicio.gc(
            retencion_dias=args.dias,
            max_checkpoints=args.max,
            dry_run=True,
            force=args.force,
        )
    except GitCheckpointError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    eliminados = preview.get("eliminados", [])
    print(f"Proyecto: {args.proyecto}")
    print(f"Política: últimos {args.max or os.getenv('MORGENSTERN_GC_RETENCION_MAX', 20)} "
          f"checkpoint(s) / {args.dias or os.getenv('MORGENSTERN_GC_RETENCION_DIAS', 30)} días")
    print(f"Checkpoints a eliminar: {len(eliminados)}")
    for cp in eliminados:
        print(f"  - {cp['hash_corto']} {cp['mensaje']}")

    if not eliminados:
        print("No hay checkpoints que eliminar.")
        return 0

    if not args.yes:
        confirmacion = input("Escribe 'GC' para eliminar los checkpoints listados: ")
        if confirmacion.strip().upper() != "GC":
            print("Cancelado.")
            return 0

    try:
        resultado = servicio.gc(
            retencion_dias=args.dias,
            max_checkpoints=args.max,
            dry_run=False,
            force=args.force,
        )
    except GitCheckpointError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    print(f"[OK] {len(resultado['eliminados'])} checkpoint(s) eliminado(s).")
    print(f"Commit de corte: {resultado['commit_corte']}")
    return 0


async def cmd_init(args: argparse.Namespace) -> int:
    """Crea un nuevo proyecto/IP desde la línea de comandos."""
    esquema_efectivo = args.esquema or args.tipo_obra
    if esquema_efectivo not in WORK_SCHEMAS:
        validos = ", ".join(listar_esquemas())
        raise SystemExit(
            f"Tipo de obra '{esquema_efectivo}' no válido. "
            f"Esquemas disponibles: {validos}"
        )
    svc = StructureService()
    svc.init_project(
        slug=args.slug,
        nombre=args.nombre,
        tipo_obra=args.tipo_obra,
        esquema=args.esquema,
        genero=args.genero,
        subgenero=args.subgenero,
        tono=args.tono,
        estilo=args.estilo,
        pov=args.pov,
        voz=args.voz,
        narrador=args.narrador,
        publico=args.publico,
        longitud=args.longitud,
        objetivo=args.objetivo,
    )
    print(f"Proyecto '{args.slug}' creado en proyectos/{args.slug}/")
    return 0


async def cmd_create(args: argparse.Namespace) -> int:
    """Crea un contenedor estructural o personaje en un proyecto."""
    from herramientas import bricks

    _proyecto_valido(args.proyecto)
    tipo = args.tipo
    if tipo == "personaje":
        bricks.crear_personaje(
            proyecto=args.proyecto,
            nombre=args.titulo,
            slug=args.slug,
            rol=args.rol or "secundario",
        )
    else:
        padres = args.padre or []
        bricks.crear_nivel(
            args.proyecto,
            *padres,
            slug=args.slug,
            titulo=args.titulo,
        )
    padres_str = "/".join(args.padre or [])
    print(f"{tipo} '{args.slug}' creado en {args.proyecto}/{padres_str}")
    return 0


async def cmd_status(args: argparse.Namespace) -> int:
    """Muestra un resumen del estado del proyecto o de un nivel concreto."""
    ruta = _proyecto_valido(args.proyecto)
    schema = cargar_esquema_proyecto(
        args.proyecto, root_dir=ruta.parent.parent
    )

    slugs = tuple(getattr(args, "slugs", []) or ())
    if slugs:
        return _cmd_status_nivel(args.proyecto, slugs)

    ruta_raiz = ruta / schema.nivel_raiz().plural
    contenedores = sorted(ruta_raiz.iterdir()) if ruta_raiz.exists() else []
    print(f"Proyecto: {args.proyecto}")
    print(f"Esquema: {schema.etiqueta} ({schema.slug})")
    print(f"Dominio: {schema.dominio}")
    print(f"Niveles: {' > '.join(n.slug for n in schema.niveles)}")
    print(f"{schema.nivel_raiz().plural.capitalize()}: {len(contenedores)}")
    for c in contenedores:
        print(f"  - {c.name}")
    return 0


def _cmd_status_nivel(proyecto: str, slugs: tuple[str, ...]) -> int:
    """Muestra metadatos de un nivel hoja concreto."""
    ruta_nivel = paths_mod.ruta_nivel_hoja(proyecto, *slugs)
    if not ruta_nivel.exists():
        print(f"[ERROR] Nivel no encontrado: {ruta_nivel}", file=sys.stderr)
        return 1

    # Orden descendente por número de versión (tolerante a legacy ns).
    versiones = list(reversed(versiones_texto(ruta_nivel)))
    ruta_checkpoints = paths_mod.ruta_checkpoints(proyecto)
    checkpoint = ruta_checkpoints / f"{'_'.join(slugs)}.json"
    checkpoint_data: dict[str, Any] | None = None
    if checkpoint.exists():
        try:
            checkpoint_data = json.loads(checkpoint.read_text(encoding="utf-8"))
        except Exception as exc:
            checkpoint_data = {"error": str(exc)}

    print(f"Proyecto: {proyecto}")
    print(f"Nivel: {' > '.join(slugs)}")
    print(f"Ruta: {ruta_nivel}")
    print(f"Versiones: {len(versiones)}")
    for v in versiones[:10]:
        print(f"  - {v.name}")
    if len(versiones) > 10:
        print(f"  ... y {len(versiones) - 10} más")
    print(f"Checkpoint: {checkpoint.name if checkpoint_data else 'ninguno'}")
    if checkpoint_data:
        print(json.dumps(checkpoint_data, ensure_ascii=False, indent=2))
    return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="morgen",
        description="CLI headless de MORGENSTERN.",
    )
    subparsers = parser.add_subparsers(dest="comando", required=True)

    build_parser = subparsers.add_parser("build", help="Genera borrador de nivel hoja.")
    build_parser.add_argument("--proyecto", required=True)
    build_parser.add_argument(
        "--slugs",
        nargs="+",
        help="Slugs de niveles estructurales (ej: --slugs 001_parte 001_cap 001_sec).",
    )
    build_parser.add_argument("--arco", help="Slug de arco (legacy/novela).")
    build_parser.add_argument("--capitulo", help="Slug de capítulo (legacy/novela).")
    build_parser.add_argument(
        "--negative-constraint",
        action="append",
        default=[],
        help="Restricción negativa (puede repetirse).",
    )
    build_parser.add_argument(
        "--temperatura",
        type=float,
        default=None,
        help="Temperatura objetivo para la generación.",
    )
    build_parser.set_defaults(func=cmd_build)

    export_parser = subparsers.add_parser("export", help="Exporta EPUB/audio/vídeo.")
    export_parser.add_argument("--proyecto", required=True)
    export_parser.add_argument(
        "--slugs",
        nargs="+",
        default=[],
        help="Slugs de un subárbol a exportar (solo EPUB).",
    )
    export_parser.add_argument("--titulo", default=None)
    export_parser.add_argument("--autor", default="MORGENSTERN")
    export_parser.add_argument(
        "--formato",
        default="epub,audio,video",
        help="Formatos separados por coma: epub,audio,video",
    )
    export_parser.add_argument("--descripcion", default=None)
    export_parser.add_argument("--serie", default=None)
    export_parser.add_argument("--numero-tomo", default=None)
    export_parser.add_argument("--editorial", default=None)
    export_parser.add_argument("--isbn", default=None)
    export_parser.add_argument("--derechos", default=None)
    export_parser.add_argument("--fecha-publicacion", default=None)
    export_parser.add_argument(
        "--skip-validacion",
        action="store_true",
        help="Fuerza la exportación sin validación previa.",
    )
    export_parser.add_argument(
        "--force",
        action="store_true",
        help="Invalida la caché incremental y fuerza la regeneración.",
    )
    export_parser.set_defaults(func=cmd_export)

    auto_parser = subparsers.add_parser("autopilot", help="Ejecuta piloto automático.")
    auto_parser.add_argument("--proyecto", help="Slug del proyecto (obligatorio salvo --all).")
    auto_parser.add_argument("--plan", help="Ruta a un archivo de plan.")
    auto_parser.add_argument("--max-intentos", type=int, default=3)
    auto_parser.add_argument(
        "--max-concurrency",
        type=int,
        default=None,
        help="Tareas en paralelo por proyecto (default: AUTOPILOT_MAX_CONCURRENCY=1).",
    )
    auto_parser.add_argument(
        "--max-global-concurrency",
        type=int,
        default=None,
        help="Proyectos en paralelo con --all (default: AUTOPILOT_MAX_GLOBAL_CONCURRENCY=2).",
    )
    auto_parser.add_argument(
        "--resume",
        action="store_true",
        help="Reencola tareas fallidas por interrupción y reanuda el piloto automático.",
    )
    auto_parser.add_argument(
        "--force",
        action="store_true",
        help=(
            "Reencola TODOS los niveles hoja aunque ya tengan texto producido. "
            "Por defecto se omiten los niveles con texto_v*.md existente."
        ),
    )
    auto_parser.add_argument(
        "--all",
        action="store_true",
        help="Procesa todos los proyectos con tareas pendientes.",
    )
    auto_parser.set_defaults(func=cmd_autopilot)

    doctor_parser = subparsers.add_parser("doctor", help="Diagnostico de dependencias y APIs.")
    doctor_parser.add_argument("--json", action="store_true", help="Imprime resultados en JSON.")
    doctor_parser.add_argument(
        "--offline",
        action="store_true",
        help="Omite llamadas a proveedores externos (recomendado para healthchecks).",
    )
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

    gc_parser = subparsers.add_parser(
        "gc", help="Limpia checkpoints Git antiguos según política de retención."
    )
    gc_parser.add_argument("--proyecto", required=True, help="Slug del proyecto.")
    gc_parser.add_argument(
        "--dias",
        type=int,
        default=None,
        help="Conservar commits de los últimos N días (0 para deshabilitar).",
    )
    gc_parser.add_argument(
        "--max",
        type=int,
        default=None,
        help="Conservar los N checkpoints más recientes (0 para deshabilitar).",
    )
    gc_parser.add_argument(
        "--yes",
        action="store_true",
        help="No pedir confirmación interactiva.",
    )
    gc_parser.add_argument(
        "--force",
        action="store_true",
        help="Permite ejecutar con cambios no commiteados (peligroso).",
    )
    gc_parser.set_defaults(func=cmd_gc)

    init_parser = subparsers.add_parser("init", help="Crea un nuevo proyecto/IP.")
    init_parser.add_argument("--slug", required=True, help="Slug del proyecto.")
    init_parser.add_argument("--nombre", required=True, help="Nombre visible.")
    init_parser.add_argument(
        "--tipo-obra",
        required=True,
        choices=listar_esquemas(),
        help="Tipo de obra (determina el esquema estructural por defecto).",
    )
    init_parser.add_argument(
        "--esquema",
        default=None,
        choices=listar_esquemas(),
        help="Esquema estructural (default por tipo_obra).",
    )
    init_parser.add_argument("--genero", default=None)
    init_parser.add_argument("--subgenero", default=None)
    init_parser.add_argument("--tono", default=None)
    init_parser.add_argument("--estilo", default=None)
    init_parser.add_argument("--pov", default=None)
    init_parser.add_argument("--voz", default=None)
    init_parser.add_argument("--narrador", default=None)
    init_parser.add_argument("--publico", default=None)
    init_parser.add_argument("--longitud", default=None)
    init_parser.add_argument("--objetivo", default=None)
    init_parser.set_defaults(func=cmd_init)

    create_parser = subparsers.add_parser(
        "create", help="Crea arco, parte, sección, capítulo o personaje."
    )
    create_parser.add_argument("--proyecto", required=True)
    create_parser.add_argument(
        "--tipo",
        required=True,
        choices=["tomo", "parte", "arco", "capitulo", "seccion", "personaje"],
    )
    create_parser.add_argument("--slug", required=True)
    create_parser.add_argument("--titulo", required=True)
    create_parser.add_argument(
        "--padre",
        action="append",
        default=[],
        help="Slug(s) de nivel padre en orden jerárquico (repetible).",
    )
    create_parser.add_argument("--rol", default=None, help="Rol del personaje.")
    create_parser.set_defaults(func=cmd_create)

    status_parser = subparsers.add_parser("status", help="Resumen del proyecto.")
    status_parser.add_argument("--proyecto", required=True)
    status_parser.add_argument(
        "--slugs",
        nargs="+",
        default=[],
        help="Slugs de un nivel concreto (ej: --slugs 001_arco 001_cap).",
    )
    status_parser.set_defaults(func=cmd_status)

    return parser.parse_args(argv)


async def main_async(argv: list[str] | None = None) -> int:
    config.configurar_logging()
    args = parse_args(argv)
    func: Callable[[argparse.Namespace], Any] = args.func
    return int(await func(args))


def main() -> int:
    return asyncio.run(main_async())


if __name__ == "__main__":
    sys.exit(main())
