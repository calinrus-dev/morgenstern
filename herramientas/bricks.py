"""
MORGENSTERN — Bricks

Sistema de plantillas generativas para crear proyectos, arcos, capítulos y
personajes de forma automatizada y tipológicamente flexible.

Usa Jinja2 para renderizar Markdown a partir de templates modulares.
"""

from __future__ import annotations

import argparse
import re
import unicodedata
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader

from herramientas import config, setup_assistant
from herramientas.services.git_checkpoint import GitCheckpointService
from herramientas.utils.validation import validar_slug

ROOT_DIR = config.ROOT_DIR
TEMPLATES_DIR = Path(__file__).resolve().parent / "bricks_templates"


def _slugify(texto: str) -> str:
    """Normaliza un texto a un slug seguro para nombres de carpeta."""
    texto = unicodedata.normalize("NFKD", texto)
    texto = texto.encode("ascii", "ignore").decode("ascii")
    texto = re.sub(r"[^\w\s-]", "", texto).strip().lower()
    return re.sub(r"[-\s]+", "_", texto)


def _next_prefix(directorio: Path, width: int = 3) -> str:
    """Devuelve el siguiente prefijo numérico disponible en un directorio."""
    if not directorio.exists():
        return "1".zfill(width)
    max_num = 0
    for item in directorio.iterdir():
        if not item.is_dir():
            continue
        match = re.match(rf"^(\d{{{width}}})_", item.name)
        if match:
            max_num = max(max_num, int(match.group(1)))
    return str(max_num + 1).zfill(width)


def _prefixed_name(directorio: Path, slug: str | None, width: int = 3) -> str:
    """Genera un nombre de carpeta con prefijo numérico (ej: 001_mi_arco)."""
    prefix = _next_prefix(directorio, width)
    if not slug:
        slug = "nuevo"
    return f"{prefix}_{slug}"


def _render_template(src: Path, dst: Path, context: dict[str, Any]) -> None:
    """Renderiza un archivo Jinja2 a su destino."""
    env = Environment(
        loader=FileSystemLoader(str(src.parent)),
        keep_trailing_newline=True,
    )
    template = env.get_template(src.name)
    rendered = template.render(**context)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(rendered, encoding="utf-8")


def _render_tree(
    template_dir: Path,
    target_dir: Path,
    context: dict[str, Any],
) -> None:
    """Copia recursivamente un árbol de templates renderizándolos con Jinja2."""
    for src in sorted(template_dir.rglob("*")):
        if src.is_dir():
            continue
        relative = src.relative_to(template_dir)
        dst = target_dir / relative
        dst.parent.mkdir(parents=True, exist_ok=True)
        _render_template(src, dst, context)


def _default_context(**overrides: Any) -> dict[str, Any]:
    """Contexto base para todos los templates."""
    context: dict[str, Any] = {
        "nombre_proyecto": "Nuevo Proyecto",
        "slug": "nuevo_proyecto",
        "genero": "fantasia",
        "subgenero": "",
        "tono": "oscuro",
        "estilo": "tercera_persona_cercana",
        "pov": "tercera_persona",
        "publico": "adulto_joven",
        "longitud": "novela_estandar",
    }
    context.update(overrides)
    return context


def init_proyecto(
    slug: str,
    nombre: str | None = None,
    genero: str = "fantasia",
    tono: str = "oscuro",
    estilo: str = "tercera_persona_cercana",
    pov: str = "tercera_persona",
    publico: str = "adulto_joven",
    longitud: str = "novela_estandar",
    subgenero: str = "",
) -> Path:
    """Crea un nuevo proyecto a partir de la plantilla base."""
    slug = validar_slug(slug, "slug de proyecto")
    ruta_proyecto = ROOT_DIR / "proyectos" / slug
    if ruta_proyecto.exists():
        raise FileExistsError(f"El proyecto ya existe: {ruta_proyecto}")

    context = _default_context(
        nombre_proyecto=nombre or slug.replace("_", " ").title(),
        slug=slug,
        genero=genero,
        subgenero=subgenero,
        tono=tono,
        estilo=estilo,
        pov=pov,
        publico=publico,
        longitud=longitud,
    )

    template_dir = TEMPLATES_DIR / "proyecto"
    _render_tree(template_dir, ruta_proyecto, context)

    # Crear carpetas vacías adicionales que no vienen en templates.
    (ruta_proyecto / "arcos").mkdir(parents=True, exist_ok=True)
    (ruta_proyecto / "personajes").mkdir(parents=True, exist_ok=True)
    (ruta_proyecto / "distribucion" / "epub").mkdir(parents=True, exist_ok=True)
    (ruta_proyecto / "distribucion" / "audio").mkdir(parents=True, exist_ok=True)
    (ruta_proyecto / "distribucion" / "video").mkdir(parents=True, exist_ok=True)

    # Git ignore del proyecto: rastrea lore/capítulos/personajes, ignora generados.
    gitignore = ruta_proyecto / ".gitignore"
    if not gitignore.exists():
        gitignore.write_text(
            "# Ignorar datos de runtime y salidas de distribución\n"
            ".agentes/\n"
            "distribucion/\n"
            "*.log\n",
            encoding="utf-8",
        )

    # Inicializar repositorio Git para checkpoints automáticos.
    GitCheckpointService(slug, ruta_base=ROOT_DIR).asegurar_repo()

    print(f"[Bricks] Proyecto creado: {ruta_proyecto}")
    return ruta_proyecto


def crear_arco(
    proyecto: str,
    slug: str | None = None,
    titulo: str | None = None,
    tipo_arco: str = "desarrollo",
    posicion: int | None = None,
) -> Path:
    """Crea un nuevo arco narrativo dentro de un proyecto."""
    proyecto = validar_slug(proyecto, "proyecto")
    ruta_proyecto = ROOT_DIR / "proyectos" / proyecto
    if not ruta_proyecto.exists():
        raise FileNotFoundError(f"No existe el proyecto: {ruta_proyecto}")

    ruta_arcos = ruta_proyecto / "arcos"
    ruta_arcos.mkdir(parents=True, exist_ok=True)

    slug_limpio = _slugify(slug or titulo or "nuevo_arco")
    nombre_carpeta = _prefixed_name(ruta_arcos, slug_limpio)
    ruta_arco = ruta_arcos / nombre_carpeta
    ruta_arco.mkdir(parents=True, exist_ok=True)

    context = {
        "nombre_arco": titulo or nombre_carpeta,
        "slug_arco": nombre_carpeta,
        "tipo_arco": tipo_arco,
        "posicion": posicion or _next_prefix(ruta_arcos),
    }

    for template_name in ("resumen_arco.md", "curva_tension.md", "objetivos.md"):
        src = TEMPLATES_DIR / "arco" / template_name
        dst = ruta_arco / template_name
        _render_template(src, dst, context)

    (ruta_arco / "capitulos").mkdir(parents=True, exist_ok=True)

    print(f"[Bricks] Arco creado: {ruta_arco}")
    return ruta_arco


def crear_capitulo(
    proyecto: str,
    arco: str,
    slug: str | None = None,
    titulo: str | None = None,
    beat: str = "desarrollo",
    tension: int = 5,
    emocion: str = "inquietud",
) -> Path:
    """Crea un nuevo capítulo dentro de un arco."""
    proyecto = validar_slug(proyecto, "proyecto")
    arco = validar_slug(arco, "arco")
    ruta_proyecto = ROOT_DIR / "proyectos" / proyecto
    ruta_arco = ruta_proyecto / "arcos" / arco
    if not ruta_arco.exists():
        raise FileNotFoundError(f"No existe el arco: {ruta_arco}")

    ruta_capitulos = ruta_arco / "capitulos"
    ruta_capitulos.mkdir(parents=True, exist_ok=True)

    slug_limpio = _slugify(slug or titulo or "nuevo_capitulo")
    nombre_carpeta = _prefixed_name(ruta_capitulos, slug_limpio)
    ruta_capitulo = ruta_capitulos / nombre_carpeta
    ruta_capitulo.mkdir(parents=True, exist_ok=True)

    posicion = nombre_carpeta.split("_", 1)[0]
    context = {
        "titulo_capitulo": titulo or nombre_carpeta,
        "slug_capitulo": nombre_carpeta,
        "beat": beat,
        "tension": tension,
        "emocion": emocion,
        "posicion": posicion,
    }

    for template_name in ("borrador.md", "resumen_capitulo.md", "cambios_cliente.txt"):
        src = TEMPLATES_DIR / "capitulo" / template_name
        dst = ruta_capitulo / template_name
        _render_template(src, dst, context)

    # Métrica de tensión aislada por capítulo (evita condiciones de carrera).
    metrica = {
        "slug": nombre_carpeta,
        "beat": beat,
        "tension": tension,
        "emocion": emocion,
    }
    import json

    (ruta_capitulo / "metrica_tension.json").write_text(
        json.dumps(metrica, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print(f"[Bricks] Capítulo creado: {ruta_capitulo}")
    return ruta_capitulo


def crear_personaje(
    proyecto: str,
    nombre: str,
    slug: str | None = None,
    rol: str = "secundario",
    **datos: Any,
) -> Path:
    """Crea una ficha de personaje modular dentro de un proyecto."""
    proyecto = validar_slug(proyecto, "proyecto")
    ruta_proyecto = ROOT_DIR / "proyectos" / proyecto
    if not ruta_proyecto.exists():
        raise FileNotFoundError(f"No existe el proyecto: {ruta_proyecto}")

    ruta_personajes = ruta_proyecto / "personajes"
    ruta_personajes.mkdir(parents=True, exist_ok=True)

    slug_limpio = _slugify(slug or nombre)
    nombre_carpeta = _prefixed_name(ruta_personajes, slug_limpio)
    ruta_personaje = ruta_personajes / nombre_carpeta
    ruta_personaje.mkdir(parents=True, exist_ok=True)

    context = {
        "nombre": nombre,
        "slug": nombre_carpeta,
        "rol": rol,
        "edad": datos.get("edad", ""),
        "esencia": datos.get("esencia", ""),
        "otras_esencias": datos.get("otras_esencias", ""),
        "nivel": datos.get("nivel", ""),
        "variaciones": datos.get("variaciones", ""),
        "especialidad": datos.get("especialidad", ""),
        "campo": datos.get("campo", ""),
        "aliases": datos.get("aliases", ""),
        "apariencia": datos.get("apariencia", {}),
        "indumentaria": datos.get("indumentaria", {}),
        "presencia": datos.get("presencia", {}),
        "comunicacion": datos.get("comunicacion", {}),
        "psique": datos.get("psique", {}),
        "relaciones": datos.get("relaciones", {}),
        "evolucion": datos.get("evolucion", {}),
    }

    src = TEMPLATES_DIR / "personaje" / "ficha.md"
    dst = ruta_personaje / "ficha.md"
    _render_template(src, dst, context)

    for extra in ("relaciones.md", "evolucion.md", "apariencia.md"):
        titulo = extra[:-3].title()
        (ruta_personaje / extra).write_text(f"# {titulo} — {nombre}\n\n", encoding="utf-8")

    print(f"[Bricks] Personaje creado: {ruta_personaje}")
    return ruta_personaje


# ─────────────────────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────────────────────
GENEROS = [
    ("Fantasía", "fantasia"),
    ("Ciencia Ficción", "ciencia_ficcion"),
    ("Thriller", "thriller"),
    ("Romance", "romance"),
    ("Horror", "horror"),
    ("Histórica", "historica"),
]

ESTILOS = [
    ("Tercera persona cercana", "tercera_persona_cercana"),
    ("Primera persona (POV)", "primera_persona"),
    ("Tercera persona omnisciente", "tercera_persona_omnisciente"),
]

TONOS = [
    ("Oscuro", "oscuro"),
    ("Épico", "epico"),
    ("Íntimo", "intimo"),
    ("Sátiro", "satiro"),
    ("Lírico", "lirico"),
]

POVS = [
    ("Tercera persona", "tercera_persona"),
    ("Primera persona", "primera_persona"),
]

PUBLICOS = [
    ("Adulto joven", "adulto_joven"),
    ("Adulto", "adulto"),
    ("Juvenil", "juvenil"),
]

LONGITUDES = [
    ("Novela estándar", "novela_estandar"),
    ("Novela corta", "novela_corta"),
    ("Serial / Saga", "serial"),
]


def _init_interactivo() -> dict[str, str]:
    """Asistente interactivo para crear un nuevo proyecto."""
    print("[INFO] Iniciando asistente para nueva Propiedad Intelectual (IP)")

    slug = input("Introduce el slug identificador (ej. mi_novela): ").strip()
    try:
        slug = validar_slug(slug, "slug de proyecto")
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc

    nombre = input("Título de la obra: ").strip() or slug.replace("_", " ").title()

    genero = setup_assistant.prompt_opciones("Género literario:", GENEROS)
    estilo = setup_assistant.prompt_opciones("Estilo narrativo:", ESTILOS)
    tono = setup_assistant.prompt_opciones("Tono:", TONOS)
    pov = setup_assistant.prompt_opciones("Punto de vista:", POVS)
    publico = setup_assistant.prompt_opciones("Público objetivo:", PUBLICOS)
    longitud = setup_assistant.prompt_opciones("Longitud:", LONGITUDES)
    subgenero = input("Subgénero (opcional): ").strip()

    return {
        "slug": slug,
        "nombre": nombre,
        "genero": genero[1],
        "subgenero": subgenero,
        "tono": tono[1],
        "estilo": estilo[1],
        "pov": pov[1],
        "publico": publico[1],
        "longitud": longitud[1],
    }


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Bricks — Generador de estructura MORGENSTERN")
    sub = parser.add_subparsers(dest="comando", required=True)

    init = sub.add_parser("init", help="Crear un nuevo proyecto.")
    init.add_argument("slug", type=str, nargs="?", help="Slug del proyecto.")
    init.add_argument("--nombre", type=str, help="Título del proyecto.")
    init.add_argument("--genero", type=str, default="fantasia")
    init.add_argument("--subgenero", type=str, default="")
    init.add_argument("--tono", type=str, default="oscuro")
    init.add_argument("--estilo", type=str, default="tercera_persona_cercana")
    init.add_argument("--pov", type=str, default="tercera_persona")
    init.add_argument("--publico", type=str, default="adulto_joven")
    init.add_argument("--longitud", type=str, default="novela_estandar")

    arco = sub.add_parser("arco", help="Crear un nuevo arco en un proyecto.")
    arco.add_argument("proyecto", type=str)
    arco.add_argument("--slug", type=str)
    arco.add_argument("--titulo", type=str)
    arco.add_argument("--tipo", type=str, default="desarrollo")
    arco.add_argument("--posicion", type=int)

    cap = sub.add_parser("capitulo", help="Crear un nuevo capítulo en un arco.")
    cap.add_argument("proyecto", type=str)
    cap.add_argument("arco", type=str)
    cap.add_argument("--slug", type=str)
    cap.add_argument("--titulo", type=str)
    cap.add_argument("--beat", type=str, default="desarrollo")
    cap.add_argument("--tension", type=int, default=5)
    cap.add_argument("--emocion", type=str, default="inquietud")

    pj = sub.add_parser("personaje", help="Crear una ficha de personaje.")
    pj.add_argument("proyecto", type=str)
    pj.add_argument("nombre", type=str)
    pj.add_argument("--slug", type=str)
    pj.add_argument("--rol", type=str, default="secundario")
    pj.add_argument("--edad", type=str, default="")
    pj.add_argument("--esencia", type=str, default="")
    pj.add_argument("--otras-esencias", type=str, default="")
    pj.add_argument("--nivel", type=str, default="")
    pj.add_argument("--variaciones", type=str, default="")
    pj.add_argument("--especialidad", type=str, default="")
    pj.add_argument("--campo", type=str, default="")
    pj.add_argument("--aliases", type=str, default="")

    return parser.parse_args()


def main() -> None:
    args = _parse_args()

    if args.comando == "init":
        if args.slug:
            init_proyecto(
                slug=args.slug,
                nombre=args.nombre,
                genero=args.genero,
                subgenero=args.subgenero,
                tono=args.tono,
                estilo=args.estilo,
                pov=args.pov,
                publico=args.publico,
                longitud=args.longitud,
            )
        else:
            valores = _init_interactivo()
            init_proyecto(**valores)
    elif args.comando == "arco":
        crear_arco(
            proyecto=args.proyecto,
            slug=args.slug,
            titulo=args.titulo,
            tipo_arco=args.tipo,
            posicion=args.posicion,
        )
    elif args.comando == "capitulo":
        crear_capitulo(
            proyecto=args.proyecto,
            arco=args.arco,
            slug=args.slug,
            titulo=args.titulo,
            beat=args.beat,
            tension=args.tension,
            emocion=args.emocion,
        )
    elif args.comando == "personaje":
        crear_personaje(
            proyecto=args.proyecto,
            nombre=args.nombre,
            slug=args.slug,
            rol=args.rol,
            edad=args.edad,
            esencia=args.esencia,
            otras_esencias=args.otras_esencias,
            nivel=args.nivel,
            variaciones=args.variaciones,
            especialidad=args.especialidad,
            campo=args.campo,
            aliases=args.aliases,
        )


if __name__ == "__main__":
    main()
