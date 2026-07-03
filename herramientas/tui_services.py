"""
Capa de servicios para la TUI de MORGENSTERN.

Desacopla la interfaz de Textual de los módulos de negocio (bricks,
orquestador, validadores, compilador, pipelines, injector) para que la UI
solo se preocupe de presentación y las tareas pesadas corran de forma
controlada y testeable.
"""

from __future__ import annotations

import asyncio
import json
import logging
import shutil
import sys
from pathlib import Path
from typing import Any, overload

from herramientas import config
from herramientas.utils.validation import validar_slug

logger = logging.getLogger("morgenstern.tui_services")

ROOT_DIR = config.ROOT_DIR
PROYECTOS_DIR = config.PROYECTOS_DIR


@overload
def _validar_scope(
    proyecto: str,
    arco: str,
    capitulo: str,
) -> tuple[str, str, str]: ...


@overload
def _validar_scope(
    proyecto: str,
    arco: str,
) -> tuple[str, str, None]: ...


@overload
def _validar_scope(
    proyecto: str,
    arco: str | None = None,
    capitulo: str | None = None,
) -> tuple[str, str | None, str | None]: ...


def _validar_scope(
    proyecto: str,
    arco: str | None = None,
    capitulo: str | None = None,
) -> tuple[str, str | None, str | None]:
    """Valida slugs de proyecto/arco/capítulo y los devuelve limpios."""
    proyecto = validar_slug(proyecto, "proyecto")
    if arco is not None:
        arco = validar_slug(arco, "arco")
    if capitulo is not None:
        capitulo = validar_slug(capitulo, "capítulo")
    return proyecto, arco, capitulo


class TUIPipelineError(Exception):
    """Error controlado originado en un servicio invocado desde la TUI."""


# ── Utilidades internas ──────────────────────────────────


def _exe_entry_point(nombre: str) -> Path:
    """Devuelve la ruta de un entry point CLI del entorno virtual actual."""
    exe = Path(sys.executable)
    candidatos = [
        exe.with_name(f"{nombre}.exe"),
        exe.with_name(nombre),
        exe.parent / f"{nombre}.exe",
        exe.parent / nombre,
    ]
    for c in candidatos:
        if c.exists():
            return c
    # Fallback a PATH
    ruta_path = shutil.which(nombre)
    if ruta_path:
        return Path(ruta_path)
    raise TUIPipelineError(f"No se encontró el comando {nombre}. Reinstala el paquete.")


async def _lanzar_subproceso_cli(
    nombre: str,
    args: list[str],
    timeout: float | None = None,
) -> tuple[str, str, int]:
    """Ejecuta un entry point CLI de forma asíncrona y devuelve salida/estado."""
    exe = _exe_entry_point(nombre)
    proc = await asyncio.create_subprocess_exec(
        str(exe),
        *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await asyncio.wait_for(
            proc.communicate(),
            timeout=timeout,
        )
    except TimeoutError:
        proc.kill()
        raise TUIPipelineError(f"{nombre} excedió el tiempo de espera.") from None
    return (
        stdout.decode(errors="replace"),
        stderr.decode(errors="replace"),
        proc.returncode or 0,
    )


# ── Bricks ───────────────────────────────────────────────


def servicio_init_proyecto(
    slug: str,
    nombre: str | None = None,
    genero: str = "fantasia",
    tono: str = "oscuro",
    **kwargs: Any,
) -> Path:
    """Crea un nuevo proyecto."""
    from herramientas.bricks import init_proyecto

    return init_proyecto(
        slug=slug,
        nombre=nombre,
        genero=genero,
        tono=tono,
        **kwargs,
    )


def servicio_crear_arco(
    proyecto: str,
    slug: str,
    titulo: str,
    **kwargs: Any,
) -> Path:
    """Crea un arco dentro de un proyecto."""
    from herramientas.bricks import crear_arco

    proyecto, _, _ = _validar_scope(proyecto)
    return crear_arco(proyecto=proyecto, slug=slug, titulo=titulo, **kwargs)


def servicio_crear_capitulo(
    proyecto: str,
    arco: str,
    slug: str,
    titulo: str,
    **kwargs: Any,
) -> Path:
    """Crea un capítulo dentro de un arco."""
    from herramientas.bricks import crear_capitulo

    proyecto, arco, _ = _validar_scope(proyecto, arco)
    return crear_capitulo(
        proyecto=proyecto,
        arco=arco,
        slug=slug,
        titulo=titulo,
        **kwargs,
    )


def servicio_crear_personaje(
    proyecto: str,
    nombre: str,
    rol: str = "secundario",
    **kwargs: Any,
) -> Path:
    """Crea un personaje dentro de un proyecto."""
    from herramientas.bricks import crear_personaje

    proyecto, _, _ = _validar_scope(proyecto)
    return crear_personaje(proyecto=proyecto, nombre=nombre, rol=rol, **kwargs)


# ── Orquestación y generación ────────────────────────────


async def servicio_generar_borrador(
    proyecto: str,
    arco: str,
    capitulo: str,
    proveedor_llm: str | None = None,
    *,
    negative_constraints: list[str] | None = None,
    temperatura: float | None = None,
) -> Any:
    """Genera un borrador de capítulo y devuelve la respuesta del LLM."""
    from herramientas.orquestador import MotorMorgenstern

    proyecto, arco, capitulo = _validar_scope(proyecto, arco, capitulo)
    motor = MotorMorgenstern(num_workers=1, proveedor_llm=proveedor_llm)
    contexto = motor.cargar_contexto_capas(proyecto, arco, capitulo)

    extras: list[str] = []
    if negative_constraints:
        extras.append(
            "[RESTRICCIONES_NEGATIVAS]\nNo incluyas, repitas ni contradigas lo siguiente:\n"
            + "\n".join(f"- {c}" for c in negative_constraints)
        )
    if temperatura is not None:
        extras.append(
            f"[CONTROL_DE_CREATIVIDAD]\nAjusta la generación a baja creatividad "
            f"(temperatura objetivo {temperatura}). Prioriza coherencia, fidelidad al lore "
            "y corrección de los fallos señalados sobre originalidad."
        )
    if extras:
        contexto += "\n\n" + "\n\n".join(extras)

    return await motor.llamar_api_llm(contexto, "redactor")


async def servicio_redactar_capitulo(
    proyecto: str,
    arco: str,
    capitulo: str,
    proveedor_llm: str | None = None,
) -> None:
    """Orquesta la escritura de un capítulo (escritura directa, legacy)."""
    from herramientas.orquestador import MotorMorgenstern

    proyecto, arco, capitulo = _validar_scope(proyecto, arco, capitulo)
    motor = MotorMorgenstern(num_workers=1, proveedor_llm=proveedor_llm)
    await motor._procesar_capitulo(
        proyecto,
        arco,
        capitulo,
        "escritura",
        skip_auditoria=True,
    )


async def servicio_auditar_capitulo(
    proyecto: str,
    arco: str,
    capitulo: str,
    proveedor_llm: str | None = None,
) -> str:
    """Devuelve el análisis del auditor narrativo para un capítulo."""
    from herramientas.orquestador import MotorMorgenstern

    proyecto, arco, capitulo = _validar_scope(proyecto, arco, capitulo)
    motor = MotorMorgenstern(num_workers=1, proveedor_llm=proveedor_llm)
    contexto = motor.cargar_contexto_capas(proyecto, arco, capitulo)
    respuesta = await motor.llamar_api_llm(contexto, "auditor_narrativo")
    return respuesta.texto


async def servicio_reescribir_capitulo(
    proyecto: str,
    arco: str,
    capitulo: str,
    proveedor_llm: str | None = None,
) -> Path:
    """Aplica los cambios del cliente sobre el último texto del capítulo."""
    from herramientas.client_injector import ClientInjector

    proyecto, arco, capitulo = _validar_scope(proyecto, arco, capitulo)
    injector = ClientInjector(
        proyecto=proyecto,
        arco=arco,
        capitulo=capitulo,
        proveedor_llm=proveedor_llm,
    )
    return await injector.inyectar()


# ── Validación ───────────────────────────────────────────


def servicio_validar_capitulo(
    proyecto: str,
    arco: str,
    capitulo: str,
    limite_tokens: int = 200_000,
) -> bool:
    """Valida un capítulo según las reglas del motor."""
    from herramientas.validadores import ValidadorMorgenstern

    proyecto, arco, capitulo = _validar_scope(proyecto, arco, capitulo)
    validador = ValidadorMorgenstern()
    return validador.validar_capitulo(
        proyecto,
        arco,
        capitulo,
        limite_tokens=limite_tokens,
    )


def servicio_validar_proyecto(ruta_proyecto: str | Path) -> bool:
    """Valida la estructura de un proyecto."""
    from herramientas.validadores import ValidadorMorgenstern

    return ValidadorMorgenstern.validar_estructura_ip(ruta_proyecto)


# ── Compilación ──────────────────────────────────────────


def _ruta_epub(
    proyecto: str,
    arco: str | None = None,
    capitulo: str | None = None,
) -> Path:
    """Devuelve la ruta de salida del EPUB según el alcance."""
    sufijo = ""
    if capitulo:
        sufijo = f"_{capitulo}"
    elif arco:
        sufijo = f"_{arco}"
    return ROOT_DIR / "proyectos" / proyecto / "distribucion" / "epub" / f"{proyecto}{sufijo}.epub"


def _ruta_md(
    proyecto: str,
    arco: str | None = None,
    capitulo: str | None = None,
) -> Path:
    """Devuelve la ruta de salida del Markdown según el alcance."""
    sufijo = ""
    if capitulo:
        sufijo = f"_{capitulo}"
    elif arco:
        sufijo = f"_{arco}"
    return ROOT_DIR / "proyectos" / proyecto / "distribucion" / "md" / f"{proyecto}{sufijo}.md"


def servicio_compilar_proyecto(
    proyecto: str,
    titulo: str | None = None,
    autor: str = "MORGENSTERN",
    ruta_salida: Path | None = None,
) -> Path:
    """Compila la obra completa en un EPUB."""
    from herramientas.compilador import CompiladorEPUB

    proyecto, _, _ = _validar_scope(proyecto)
    ruta_salida = ruta_salida or _ruta_epub(proyecto)
    ruta_salida.parent.mkdir(parents=True, exist_ok=True)
    compilador = CompiladorEPUB(
        proyecto=proyecto,
        titulo=titulo or proyecto,
        autor=autor,
    )
    return compilador.compilar(ruta_salida)


def servicio_compilar_arco(
    proyecto: str,
    arco: str,
    titulo: str | None = None,
    autor: str = "MORGENSTERN",
) -> Path:
    """Compila un arco narrativo en un EPUB."""
    from herramientas.compilador import CompiladorEPUB

    proyecto, arco, _ = _validar_scope(proyecto, arco)
    ruta_salida = _ruta_epub(proyecto, arco=arco)
    ruta_salida.parent.mkdir(parents=True, exist_ok=True)
    compilador = CompiladorEPUB(
        proyecto=proyecto,
        titulo=f"{titulo or proyecto} — {arco}",
        autor=autor,
        arco=arco,
    )
    return compilador.compilar(ruta_salida)


def servicio_compilar_capitulo(
    proyecto: str,
    arco: str,
    capitulo: str,
    titulo: str | None = None,
    autor: str = "MORGENSTERN",
) -> Path:
    """Compila un capítulo en un EPUB."""
    from herramientas.compilador import CompiladorEPUB

    proyecto, arco, capitulo = _validar_scope(proyecto, arco, capitulo)
    ruta_salida = _ruta_epub(proyecto, arco=arco, capitulo=capitulo)
    ruta_salida.parent.mkdir(parents=True, exist_ok=True)
    compilador = CompiladorEPUB(
        proyecto=proyecto,
        titulo=f"{titulo or proyecto} — {capitulo}",
        autor=autor,
        arco=arco,
        capitulo=capitulo,
    )
    return compilador.compilar(ruta_salida)


def _listar_capitulos_scope(
    proyecto: str,
    arco: str | None = None,
    capitulo: str | None = None,
) -> list[Path]:
    """Lista rutas de capítulos filtradas por alcance."""
    from herramientas.compilador import CompiladorEPUB

    compilador = CompiladorEPUB(
        proyecto=proyecto,
        titulo="",
        autor="",
        arco=arco,
        capitulo=capitulo,
    )
    return compilador._listar_capitulos()


def servicio_exportar_markdown(
    proyecto: str,
    arco: str | None = None,
    capitulo: str | None = None,
    titulo: str | None = None,
    autor: str = "MORGENSTERN",
) -> Path:
    """Concatena capítulos en un único archivo Markdown."""
    proyecto, arco, capitulo = _validar_scope(proyecto, arco, capitulo)
    capitulos = _listar_capitulos_scope(proyecto, arco=arco, capitulo=capitulo)
    if not capitulos:
        raise TUIPipelineError("No hay capítulos procesados para exportar.")

    ruta_salida = _ruta_md(proyecto, arco=arco, capitulo=capitulo)
    ruta_salida.parent.mkdir(parents=True, exist_ok=True)

    lineas: list[str] = [f"# {titulo or proyecto}", ""]
    if autor:
        lineas.extend([f"**Autor:** {autor}", ""])

    for idx, ruta in enumerate(capitulos, start=1):
        texto = ruta.read_text(encoding="utf-8")
        lineas.append(texto)
        if idx < len(capitulos):
            lineas.extend(["", "---", ""])

    ruta_salida.write_text("\n".join(lineas), encoding="utf-8")
    return ruta_salida


# ── Audio / Video ────────────────────────────────────────


async def servicio_renderizar_audio(
    proyecto: str,
    timeout: float | None = 3600,
) -> str:
    """Renderiza el audiolibro ejecutando el CLI morgen-audio en segundo plano."""
    proyecto, _, _ = _validar_scope(proyecto)
    stdout, stderr, rc = await _lanzar_subproceso_cli(
        "morgen-audio",
        ["--proyecto", proyecto],
        timeout=timeout,
    )
    if rc != 0:
        raise TUIPipelineError(f"Audio falló:\n{stderr or stdout}")
    return stdout or "Audio renderizado correctamente."


async def servicio_renderizar_video(
    proyecto: str,
    timeout: float | None = 3600,
) -> str:
    """Renderiza el trailer ejecutando el CLI morgen-video en segundo plano."""
    proyecto, _, _ = _validar_scope(proyecto)
    stdout, stderr, rc = await _lanzar_subproceso_cli(
        "morgen-video",
        ["--proyecto", proyecto],
        timeout=timeout,
    )
    if rc != 0:
        raise TUIPipelineError(f"Video falló:\n{stderr or stdout}")
    return stdout or "Video renderizado correctamente."


async def servicio_exportar_entregables(
    proyecto: str,
    titulo: str | None = None,
    autor: str = "MORGENSTERN",
) -> dict[str, Any]:
    """Exporta EPUB, audio y vídeo del proyecto mediante DeliveryPipeline."""
    from herramientas.services.delivery_pipeline import DeliveryPipeline

    proyecto, _, _ = _validar_scope(proyecto)
    pipeline = DeliveryPipeline(proyecto=proyecto, titulo=titulo, autor=autor)
    return await pipeline.exportar()


# ── Consultas para el explorador y el agente ─────────────


def servicio_listar_proyectos() -> list[Path]:
    """Devuelve los directorios de proyecto ordenados."""
    if not PROYECTOS_DIR.exists():
        return []
    return sorted(p for p in PROYECTOS_DIR.iterdir() if p.is_dir())


def servicio_estado_capitulo(proyecto: str, arco: str, capitulo: str) -> dict[str, Any]:
    """Devuelve metadatos del último checkpoint y versiones de un capítulo."""
    proyecto, arco, capitulo = _validar_scope(proyecto, arco, capitulo)
    ruta_cap = ROOT_DIR / "proyectos" / proyecto / "arcos" / arco / "capitulos" / capitulo
    ruta_checkpoints = ROOT_DIR / "proyectos" / proyecto / ".agentes" / "checkpoints"
    checkpoint = ruta_checkpoints / f"{arco}_{capitulo}.json"
    estado: dict[str, Any] = {
        "existe": ruta_cap.exists(),
        "versiones": [],
        "checkpoint": None,
    }
    if ruta_cap.exists():
        versiones = sorted(ruta_cap.glob("texto_v*.md"), reverse=True)
        estado["versiones"] = [v.name for v in versiones]
    if checkpoint.exists():
        try:
            estado["checkpoint"] = json.loads(checkpoint.read_text(encoding="utf-8"))
        except Exception as exc:
            estado["checkpoint_error"] = str(exc)
    return estado


def servicio_resumen_texto(ruta: Path, max_chars: int = 2000) -> str:
    """Lee un archivo Markdown y devuelve un fragmento seguro."""
    if not ruta.exists():
        return ""
    texto = ruta.read_text(encoding="utf-8")
    return texto if len(texto) <= max_chars else texto[:max_chars] + "\n\n..."
