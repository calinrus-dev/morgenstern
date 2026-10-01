"""Esquemas estructurales universales para obras MORGENSTERN.

Un WorkSchema define la jerarquía de niveles de una obra (arcos, capítulos,
partes, secciones, tomos...) y qué capas de contexto necesita el motor
(personajes, mundo, tensión, cronología).

Esto permite que MORGENSTERN produzca novelas, sagas, manuales técnicos,
ensayos, divulgación y cualquier libro con estructura jerárquica.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from herramientas import config


@dataclass(frozen=True)
class NivelEstructural:
    """Un nivel en la jerarquía de una obra."""

    slug: str
    etiqueta: str
    plural: str
    plantilla_dir: str
    # Nombre de la subcarpeta donde viven los hijos de este nivel.
    # None indica que es hoja (por ejemplo, capítulo sin escenas).
    carpeta_hijos: str | None = None


@dataclass(frozen=True)
class WorkSchema:
    """Esquema completo de una obra."""

    slug: str
    etiqueta: str
    descripcion: str
    dominio: str  # "ficcion", "no_ficcion", "tecnico", "academico"...
    niveles: list[NivelEstructural]
    tiene_personajes: bool = False
    tiene_mundo: bool = False
    tiene_tension: bool = False
    tiene_cronologia: bool = False
    # Sufijo para prompts especializados (redactor_<suffix>.md).
    prompt_suffix: str = ""

    def nivel_hoja(self) -> NivelEstructural:
        """Devuelve el último nivel (hoja) del esquema."""
        return self.niveles[-1]

    def nivel_raiz(self) -> NivelEstructural:
        """Devuelve el primer nivel bajo el proyecto."""
        return self.niveles[0]

    def ruta_nivel(
        self,
        proyecto: str,
        *slugs: str,
        root_dir: Path | None = None,
    ) -> Path:
        """Construye la ruta de un nivel concreto según el esquema."""
        if len(slugs) > len(self.niveles):
            raise ValueError("Demasiados slugs para la profundidad del esquema")
        ruta = (root_dir or config.ROOT_DIR) / "proyectos" / proyecto
        for i, (nivel, slug) in enumerate(zip(self.niveles, slugs, strict=False)):
            if i == 0:
                ruta = ruta / nivel.plural
            else:
                carpeta_hijos_padre = self.niveles[i - 1].carpeta_hijos
                if carpeta_hijos_padre:
                    ruta = ruta / carpeta_hijos_padre
            ruta = ruta / slug
        return ruta


# ── Esquemas built-in ───────────────────────────────────────────────────────

WORK_SCHEMAS: dict[str, WorkSchema] = {
    "novela": WorkSchema(
        slug="novela",
        etiqueta="Novela / Fanfic",
        descripcion="Obra de ficción narrativa dividida en arcos y capítulos.",
        dominio="ficcion",
        niveles=[
            NivelEstructural(
                slug="arco",
                etiqueta="Arco",
                plural="arcos",
                plantilla_dir="niveles/arco",
                carpeta_hijos="capitulos",
            ),
            NivelEstructural(
                slug="capitulo",
                etiqueta="Capítulo",
                plural="capitulos",
                plantilla_dir="niveles/capitulo",
                carpeta_hijos=None,
            ),
        ],
        tiene_personajes=True,
        tiene_mundo=True,
        tiene_tension=True,
        tiene_cronologia=True,
        prompt_suffix="novela",
    ),
    "saga": WorkSchema(
        slug="saga",
        etiqueta="Saga / Serial",
        descripcion="Obra de ficción larga dividida en tomos, arcos y capítulos.",
        dominio="ficcion",
        niveles=[
            NivelEstructural(
                slug="tomo",
                etiqueta="Tomo",
                plural="tomos",
                plantilla_dir="niveles/tomo",
                carpeta_hijos="arcos",
            ),
            NivelEstructural(
                slug="arco",
                etiqueta="Arco",
                plural="arcos",
                plantilla_dir="niveles/arco",
                carpeta_hijos="capitulos",
            ),
            NivelEstructural(
                slug="capitulo",
                etiqueta="Capítulo",
                plural="capitulos",
                plantilla_dir="niveles/capitulo",
                carpeta_hijos=None,
            ),
        ],
        tiene_personajes=True,
        tiene_mundo=True,
        tiene_tension=True,
        tiene_cronologia=True,
        prompt_suffix="novela",
    ),
    "manual_tecnico": WorkSchema(
        slug="manual_tecnico",
        etiqueta="Manual técnico",
        descripcion="Libro técnico dividido en partes, capítulos y secciones.",
        dominio="tecnico",
        niveles=[
            NivelEstructural(
                slug="parte",
                etiqueta="Parte",
                plural="partes",
                plantilla_dir="niveles/parte",
                carpeta_hijos="capitulos",
            ),
            NivelEstructural(
                slug="capitulo",
                etiqueta="Capítulo",
                plural="capitulos",
                plantilla_dir="niveles/capitulo_tecnico",
                carpeta_hijos="secciones",
            ),
            NivelEstructural(
                slug="seccion",
                etiqueta="Sección",
                plural="secciones",
                plantilla_dir="niveles/seccion",
                carpeta_hijos=None,
            ),
        ],
        tiene_personajes=False,
        tiene_mundo=False,
        tiene_tension=False,
        tiene_cronologia=False,
        prompt_suffix="manual_tecnico",
    ),
    "ensayo": WorkSchema(
        slug="ensayo",
        etiqueta="Ensayo",
        descripcion="Obra argumentativa dividida en partes y capítulos.",
        dominio="academico",
        niveles=[
            NivelEstructural(
                slug="parte",
                etiqueta="Parte",
                plural="partes",
                plantilla_dir="niveles/parte",
                carpeta_hijos="capitulos",
            ),
            NivelEstructural(
                slug="capitulo",
                etiqueta="Capítulo",
                plural="capitulos",
                plantilla_dir="niveles/capitulo_ensayo",
                carpeta_hijos=None,
            ),
        ],
        tiene_personajes=False,
        tiene_mundo=False,
        tiene_tension=False,
        tiene_cronologia=False,
        prompt_suffix="ensayo",
    ),
    "divulgacion": WorkSchema(
        slug="divulgacion",
        etiqueta="Divulgación científica",
        descripcion="Libro de divulgación dividido en partes y capítulos.",
        dominio="no_ficcion",
        niveles=[
            NivelEstructural(
                slug="parte",
                etiqueta="Parte",
                plural="partes",
                plantilla_dir="niveles/parte",
                carpeta_hijos="capitulos",
            ),
            NivelEstructural(
                slug="capitulo",
                etiqueta="Capítulo",
                plural="capitulos",
                plantilla_dir="niveles/capitulo_divulgacion",
                carpeta_hijos=None,
            ),
        ],
        tiene_personajes=False,
        tiene_mundo=False,
        tiene_tension=False,
        tiene_cronologia=False,
        prompt_suffix="divulgacion",
    ),
    "libro_psicologia": WorkSchema(
        slug="libro_psicologia",
        etiqueta="Libro de psicología",
        descripcion="Obra de psicología práctica o teórica dividida en partes y capítulos.",
        dominio="no_ficcion",
        niveles=[
            NivelEstructural(
                slug="parte",
                etiqueta="Parte",
                plural="partes",
                plantilla_dir="niveles/parte",
                carpeta_hijos="capitulos",
            ),
            NivelEstructural(
                slug="capitulo",
                etiqueta="Capítulo",
                plural="capitulos",
                plantilla_dir="niveles/capitulo_divulgacion",
                carpeta_hijos=None,
            ),
        ],
        tiene_personajes=False,
        tiene_mundo=False,
        tiene_tension=False,
        tiene_cronologia=False,
        prompt_suffix="divulgacion",
    ),
    "libro_economia": WorkSchema(
        slug="libro_economia",
        etiqueta="Libro de economía",
        descripcion="Obra de economía o finanzas dividida en partes y capítulos.",
        dominio="no_ficcion",
        niveles=[
            NivelEstructural(
                slug="parte",
                etiqueta="Parte",
                plural="partes",
                plantilla_dir="niveles/parte",
                carpeta_hijos="capitulos",
            ),
            NivelEstructural(
                slug="capitulo",
                etiqueta="Capítulo",
                plural="capitulos",
                plantilla_dir="niveles/capitulo_divulgacion",
                carpeta_hijos=None,
            ),
        ],
        tiene_personajes=False,
        tiene_mundo=False,
        tiene_tension=False,
        tiene_cronologia=False,
        prompt_suffix="divulgacion",
    ),
}

DEFAULT_SCHEMA: WorkSchema = WORK_SCHEMAS["novela"]

# Caché de esquemas por proyecto: (root, proyecto) -> (mtime_config, esquema).
_cache_esquemas: dict[tuple[str, str], tuple[float, WorkSchema]] = {}


def _extraer_campo(texto: str, campo: str) -> str | None:
    """Extrae un campo de tipo '- **Campo:** valor' en Markdown."""
    patron = rf"^-\s*\*\*{re.escape(campo)}:\*\*\s*(.+)$"
    for linea in texto.splitlines():
        match = re.search(patron, linea, re.IGNORECASE)
        if match:
            return match.group(1).strip()
    return None


def cargar_esquema_proyecto(proyecto: str, root_dir: Path | None = None) -> WorkSchema:
    """Carga el esquema de un proyecto desde su config_proyecto.md.

    Si no se encuentra o no existe el proyecto, devuelve el esquema por defecto.

    El resultado se cachea por ``(root_dir, proyecto)`` y se invalida cuando
    cambia el mtime de ``config_proyecto.md``, para no releer el archivo en
    cada resolución de ruta.
    """
    root = root_dir or config.ROOT_DIR
    ruta_config = root / "proyectos" / proyecto / "config_proyecto.md"
    clave = (str(root), proyecto)
    try:
        mtime = ruta_config.stat().st_mtime
    except OSError:
        mtime = -1.0
    entrada = _cache_esquemas.get(clave)
    if entrada is not None and entrada[0] == mtime:
        return entrada[1]

    esquema = DEFAULT_SCHEMA
    if ruta_config.exists():
        contenido = ruta_config.read_text(encoding="utf-8")
        campo = _extraer_campo(contenido, "Esquema estructural") or ""
        if campo and campo in WORK_SCHEMAS:
            esquema = WORK_SCHEMAS[campo]
        else:
            tipo_obra = _extraer_campo(contenido, "Tipo de obra") or ""
            if tipo_obra and tipo_obra in WORK_SCHEMAS:
                esquema = WORK_SCHEMAS[tipo_obra]
    _cache_esquemas[clave] = (mtime, esquema)
    return esquema


def prompt_key_para_esquema(base: str, esquema: WorkSchema) -> str:
    """Devuelve la clave de prompt a usar, con sufijo especializado si aplica.

    El esquema por defecto (novela) usa el prompt base sin sufijo.
    """
    if esquema.prompt_suffix and esquema.prompt_suffix not in (base, "novela"):
        return f"{base}_{esquema.prompt_suffix}"
    return base


def listar_esquemas() -> list[str]:
    """Devuelve los slugs de esquemas disponibles para UI o CLI."""
    return list(WORK_SCHEMAS)
