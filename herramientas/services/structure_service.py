"""Servicio de creación de estructura para proyectos, arcos, capítulos y personajes.

Envuelve ``herramientas.bricks`` y genera previews seguros antes de tocar el
sistema de archivos. Las operaciones destructivas requieren confirmación humana
mediante ``HumanConfirmationRequiredError``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from herramientas import bricks
from herramientas.services.models import HumanConfirmationRequiredError
from herramientas.services.work_schema import (
    DEFAULT_SCHEMA,
    WORK_SCHEMAS,
    cargar_esquema_proyecto,
)


class StructureServiceError(Exception):
    """Error controlado del servicio de estructura."""


class StructureService:
    """Crea entidades de estructura del proyecto de forma controlada."""

    def __init__(self, proyecto: str | None = None) -> None:
        self.proyecto = proyecto

    # ── Proyecto ─────────────────────────────────────────────────────────────

    def preview_init_project(
        self,
        slug: str,
        nombre: str | None = None,
        genero: str = "fantasia",
        tono: str = "oscuro",
        estilo: str = "tercera_persona_cercana",
        pov: str = "tercera_persona",
        publico: str = "adulto_joven",
        longitud: str = "novela_estandar",
        subgenero: str = "",
        tipo_obra: str = "novela",
        esquema: str | None = None,
        objetivo: str = "",
        voz: str = "",
        narrador: str = "",
    ) -> str:
        """Genera un preview textual de la estructura de proyecto a crear."""
        nombre = nombre or slug.replace("_", " ").title()
        esquema = esquema or tipo_obra
        schema = WORK_SCHEMAS.get(esquema, DEFAULT_SCHEMA)
        lineas = [
            "Se va a crear el proyecto:",
            f"  Slug: {slug}",
            f"  Nombre: {nombre}",
            f"  Tipo de obra: {tipo_obra}",
            f"  Esquema: {schema.etiqueta} ({schema.slug})",
            f"  Dominio: {schema.dominio}",
        ]
        if schema.dominio == "ficcion":
            lineas.extend([
                f"  Género: {genero}",
                f"  Subgénero: {subgenero or '(ninguno)'}",
            ])
        lineas.extend([
            f"  Tono: {tono}",
            f"  Estilo: {estilo}",
            f"  Voz: {voz or estilo}",
            f"  Narrador / POV: {narrador or pov}",
            f"  Público: {publico}",
            f"  Longitud: {longitud}",
            f"  Objetivo: {objetivo or '(no especificado)'}",
            f"  Ruta: proyectos/{slug}/",
            "",
            "Se generarán la configuración base, carpetas de niveles y",
            "directorios de distribución (epub/audio/video).",
        ])
        return "\n".join(lineas)

    def init_project(
        self,
        slug: str,
        nombre: str | None = None,
        genero: str = "fantasia",
        tono: str = "oscuro",
        estilo: str = "tercera_persona_cercana",
        pov: str = "tercera_persona",
        publico: str = "adulto_joven",
        longitud: str = "novela_estandar",
        subgenero: str = "",
        tipo_obra: str = "novela",
        esquema: str | None = None,
        objetivo: str = "",
        voz: str = "",
        narrador: str = "",
    ) -> Path:
        """Crea un nuevo proyecto usando Bricks."""
        return bricks.init_proyecto(
            slug=slug,
            nombre=nombre,
            genero=genero,
            subgenero=subgenero,
            tono=tono,
            estilo=estilo,
            pov=pov,
            publico=publico,
            longitud=longitud,
            tipo_obra=tipo_obra,
            esquema=esquema,
            objetivo=objetivo,
            voz=voz,
            narrador=narrador,
        )

    # ── Nivel genérico ───────────────────────────────────────────────────────

    def preview_create_level(
        self,
        proyecto: str,
        *slugs_padres: str,
        slug: str,
        titulo: str | None = None,
        **datos: Any,
    ) -> str:
        """Genera un preview de un nivel estructural genérico a crear."""
        ruta = bricks.preview_crear_nivel(
            proyecto, *slugs_padres, slug=slug, titulo=titulo
        )
        return (
            f"Se va a crear un nivel estructural:\n"
            f"  Proyecto: {proyecto}\n"
            f"  Slug: {slug}\n"
            f"  Título: {titulo or slug}\n"
            f"  Ruta: {ruta}\n"
        )

    def create_level(
        self,
        proyecto: str,
        *slugs_padres: str,
        slug: str,
        titulo: str | None = None,
        **datos: Any,
    ) -> Path:
        """Crea un nivel estructural genérico usando Bricks."""
        return bricks.crear_nivel(
            proyecto, *slugs_padres, slug=slug, titulo=titulo, **datos
        )

    # ── Arco (nivel raíz según el esquema) ───────────────────────────────────

    @staticmethod
    def _ruta_relativa(ruta: Path) -> str:
        """Devuelve la ruta relativa al ROOT_DIR de bricks si es posible."""
        try:
            return ruta.relative_to(bricks.ROOT_DIR).as_posix()
        except ValueError:
            return ruta.as_posix()

    def preview_create_arc(
        self,
        proyecto: str,
        slug: str,
        titulo: str | None = None,
        tipo_arco: str = "desarrollo",
    ) -> str:
        """Genera un preview del nivel raíz a crear según el esquema activo.

        En novelas el nivel raíz es el arco (``arcos/``); en manuales u otros
        esquemas puede ser la parte (``partes/``), el tomo (``tomos/``), etc.
        """
        schema = cargar_esquema_proyecto(proyecto, root_dir=bricks.ROOT_DIR)
        nivel = schema.nivel_raiz()
        ruta = bricks.preview_crear_nivel(proyecto, slug=slug, titulo=titulo)
        nombre_carpeta = ruta.name
        lineas = [
            f"Se va a crear un nivel de tipo '{nivel.etiqueta}':",
            f"  Proyecto: {proyecto}",
            f"  Carpeta: {nombre_carpeta}",
            f"  Título: {titulo or nombre_carpeta}",
            f"  Tipo: {tipo_arco}",
            f"  Ruta: {self._ruta_relativa(ruta)}/",
            "",
            "Archivos base:",
            f"  - resumen_{nivel.slug}.md",
        ]
        if nivel.slug == "arco":
            lineas.append("  - curva_tension.md")
        lineas.append("  - objetivos.md")
        if nivel.carpeta_hijos:
            lineas.append(f"  - {nivel.carpeta_hijos}/ (vacío)")
        return "\n".join(lineas)

    def create_arc(
        self,
        proyecto: str,
        slug: str,
        titulo: str | None = None,
        tipo_arco: str = "desarrollo",
    ) -> Path:
        """Crea un arco usando Bricks."""
        return bricks.crear_arco(
            proyecto=proyecto,
            slug=slug,
            titulo=titulo,
            tipo_arco=tipo_arco,
        )

    # ── Capítulo (segundo nivel según el esquema) ────────────────────────────

    def preview_create_chapter(
        self,
        proyecto: str,
        arco: str,
        slug: str,
        titulo: str | None = None,
        beat: str = "desarrollo",
        tension: int = 5,
        emocion: str = "inquietud",
    ) -> str:
        """Genera un preview del segundo nivel a crear según el esquema activo.

        ``arco`` es el slug del nivel padre (arco en novelas, parte en
        manuales, tomo en sagas). La ruta se resuelve con el ``WorkSchema``
        del proyecto, no con rutas hardcodeadas.
        """
        schema = cargar_esquema_proyecto(proyecto, root_dir=bricks.ROOT_DIR)
        if len(schema.niveles) < 2:
            raise StructureServiceError(
                f"El esquema '{schema.slug}' no admite un segundo nivel estructural."
            )
        nivel_padre = schema.niveles[0]
        nivel = schema.niveles[1]
        ruta = bricks.preview_crear_nivel(proyecto, arco, slug=slug, titulo=titulo)
        nombre_carpeta = ruta.name
        lineas = [
            f"Se va a crear un nivel de tipo '{nivel.etiqueta}':",
            f"  Proyecto: {proyecto}",
            f"  {nivel_padre.etiqueta}: {arco}",
            f"  Carpeta: {nombre_carpeta}",
            f"  Título: {titulo or nombre_carpeta}",
        ]
        if schema.tiene_tension:
            lineas.extend([
                f"  Beat: {beat}",
                f"  Tensión: {tension}",
                f"  Emoción: {emocion}",
            ])
        lineas.extend([
            f"  Ruta: {self._ruta_relativa(ruta)}/",
            "",
            "Archivos base:",
            "  - borrador.md",
            f"  - resumen_{nivel.slug}.md",
            "  - cambios_cliente.txt",
        ])
        if schema.tiene_tension:
            lineas.append("  - metrica_tension.json")
        if nivel.carpeta_hijos:
            lineas.append(f"  - {nivel.carpeta_hijos}/ (vacío)")
        return "\n".join(lineas)

    def create_chapter(
        self,
        proyecto: str,
        arco: str,
        slug: str,
        titulo: str | None = None,
        beat: str = "desarrollo",
        tension: int = 5,
        emocion: str = "inquietud",
    ) -> Path:
        """Crea un capítulo usando Bricks."""
        return bricks.crear_capitulo(
            proyecto=proyecto,
            arco=arco,
            slug=slug,
            titulo=titulo,
            beat=beat,
            tension=tension,
            emocion=emocion,
        )

    # ── Personaje ────────────────────────────────────────────────────────────

    def preview_create_character(
        self,
        proyecto: str,
        nombre: str,
        rol: str = "secundario",
        **datos: Any,
    ) -> str:
        """Genera un preview del personaje a crear."""
        slug_limpio = bricks.slugify(nombre)
        nombre_carpeta = bricks.prefixed_name(
            bricks.ROOT_DIR / "proyectos" / proyecto / "personajes", slug_limpio
        )
        lineas = [
            "Se va a crear un personaje:",
            f"  Proyecto: {proyecto}",
            f"  Nombre: {nombre}",
            f"  Rol: {rol}",
            f"  Carpeta: {nombre_carpeta}",
            f"  Ruta: proyectos/{proyecto}/personajes/{nombre_carpeta}/",
            "",
            "Archivos base:",
            "  - ficha.md",
            "  - relaciones.md",
            "  - evolucion.md",
            "  - apariencia.md",
        ]
        if datos:
            lineas.extend(["", "Datos adicionales:"])
            for clave, valor in datos.items():
                if valor:
                    lineas.append(f"  - {clave}: {valor}")
        return "\n".join(lineas)

    def create_character(
        self,
        proyecto: str,
        nombre: str,
        rol: str = "secundario",
        **datos: Any,
    ) -> Path:
        """Crea un personaje usando Bricks."""
        return bricks.crear_personaje(
            proyecto=proyecto,
            nombre=nombre,
            rol=rol,
            **datos,
        )

    # ── Helpers de confirmación ──────────────────────────────────────────────

    def raise_confirmation(
        self,
        tool_name: str,
        task_id: str,
        preview: str,
        **extra: Any,
    ) -> None:
        """Lanza una excepción de confirmación homogénea."""
        raise HumanConfirmationRequiredError(
            tool_name=tool_name,
            task_id=task_id,
            preview=preview,
        )
