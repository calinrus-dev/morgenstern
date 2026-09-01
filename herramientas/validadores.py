"""
MORGENSTERN — Escudo Técnico

Valida estructura, formato, presupuesto y EPUB antes de autorizar cualquier
paso del pipeline.
"""

from __future__ import annotations

import argparse
import logging
import os
import re
import zipfile
from pathlib import Path
from typing import Any

from herramientas import config
from herramientas.services import (
    DEFAULT_SCHEMA,
    ValidationResult,
    cargar_esquema_proyecto,
    ultima_version_texto,
)
from herramientas.utils.validation import validar_slug

ROOT_DIR = config.ROOT_DIR
TOKEN_ESTIMADO_POR_CARACTER = 0.30

logger = logging.getLogger("morgenstern.validadores")


def contar_tokens_reales(texto: str, modelo: str = "gpt-4o") -> int:
    """Cuenta tokens reales usando tiktoken cuando está disponible."""
    try:
        import tiktoken
    except ImportError:
        logger.warning("tiktoken no está instalado; usando estimación por caracteres.")
        return int(len(texto) * TOKEN_ESTIMADO_POR_CARACTER)

    try:
        encoding = tiktoken.encoding_for_model(modelo)
    except KeyError:
        encoding = tiktoken.get_encoding("cl100k_base")
    return len(encoding.encode(texto))


class ValidadorMorgenstern:
    # ── Validación estructural ───────────────────────────────
    @staticmethod
    def validar_estructura_ip(ruta_proyecto: str | Path) -> tuple[bool, list[str]]:
        ruta = Path(ruta_proyecto)
        fallos: list[str] = []
        if not ruta.exists():
            fallos.append(f"El proyecto no existe: {ruta}")
            return False, fallos

        schema = cargar_esquema_proyecto(
            ruta.name, root_dir=ruta.parent.parent
        )

        carpetas_criticas: list[str] = [schema.nivel_raiz().plural]
        archivos_criticos: list[str] = ["config_proyecto.md"]

        if schema.tiene_mundo:
            carpetas_criticas.extend([
                "mundo/setting",
                "mundo/sistemas",
                "mundo/geografia/mapa",
                "mundo",
                "personajes",
            ])
            archivos_criticos.extend([
                "mundo/setting/genero.md",
                "mundo/setting/tono.md",
                "mundo/setting/reglas_del_mundo.md",
                "mundo/eventos_pasivos.md",
                "mundo/geografia/facciones.md",
            ])
        if schema.tiene_personajes:
            carpetas_criticas.append("personajes")
        if schema.tiene_tension:
            carpetas_criticas.append("tension")
            archivos_criticos.append("tension/curva_maestra.md")
        if schema.tiene_cronologia:
            carpetas_criticas.append("linea_temporal")
            archivos_criticos.append("linea_temporal/cronologia.md")

        ok = True
        for carpeta in carpetas_criticas:
            if not (ruta / carpeta).exists():
                fallos.append(f"Falta la estructura crítica: {carpeta}")
                ok = False

        for archivo in archivos_criticos:
            if not (ruta / archivo).exists():
                fallos.append(f"Falta el archivo crítico: {archivo}")
                ok = False

        return ok, fallos

    # ── Validación tipográfica y de estilo ───────────────────
    @staticmethod
    def validar_formato_tipografico(ruta_archivo_markdown: str | Path) -> tuple[bool, list[str]]:
        ruta = Path(ruta_archivo_markdown)
        if not ruta.exists():
            return False, [f"No se encuentra el archivo: {ruta}"]
        contenido = ruta.read_text(encoding="utf-8")
        return ValidadorMorgenstern.validar_formato_tipografico_contenido(contenido)

    @staticmethod
    def validar_formato_tipografico_contenido(contenido: str) -> tuple[bool, list[str]]:
        """Valida las reglas tipográficas directamente sobre un texto en memoria."""
        fallos: list[str] = []

        # 1. Guiones cortos en diálogos. Se exige em-dash (—).
        if re.search(r"(?m)^-\w", contenido):
            fallos.append(
                "Diálogos con guión corto al inicio de línea. Usa em-dash '—'."
            )

        # 2. Muletillas y basura de IA.
        fillers = [
            "en conclusión",
            "es importante destacar",
            "aquí tienes el capítulo",
            "resumiendo",
            "como se mencionó anteriormente",
            "en resumen",
            " vale la pena mencionar",
            " cabe destacar",
            "por supuesto",
            "en última instancia",
        ]
        for filler in fillers:
            if filler in contenido.lower():
                fallos.append(f"Detectado texto basura de IA ('{filler}').")

        # 3. Presencia de encabezado principal.
        if not re.search(r"^# ", contenido, re.MULTILINE):
            fallos.append("Falta encabezado H1.")

        # 4. No más de un H1.
        h1_count = len(re.findall(r"^# ", contenido, re.MULTILINE))
        if h1_count > 1:
            fallos.append(f"Múltiples H1 detectados ({h1_count}).")

        # 5. Espacios en blanco al final de línea.
        if re.search(r"[ \t]+$", contenido, re.MULTILINE):
            fallos.append("Espacios en blanco al final de línea.")

        return not fallos, fallos

    # ── Validación de completitud del capítulo generado ───────
    MIN_PALABRAS_CAPITULO = 800

    @classmethod
    def validar_completitud(
        cls,
        texto: str,
        esquema: Any = DEFAULT_SCHEMA,
    ) -> tuple[bool, list[str]]:
        """Detecta capítulos o secciones truncados o incompletos generados por el LLM."""
        fallos: list[str] = []
        texto_limpio = texto.strip()

        if not texto_limpio:
            fallos.append("Capítulo vacío.")
            return False, fallos

        # 1. Debe incluir el bloque de resumen obligatorio según el nivel hoja.
        nivel_hoja = esquema.nivel_hoja().slug
        marcadores = [f"<!-- RESUMEN_{nivel_hoja.upper()} -->"]
        if nivel_hoja != "capitulo":
            marcadores.append("<!-- RESUMEN_CAPITULO -->")
        if not any(m in texto_limpio for m in marcadores):
            fallos.append(
                f"Falta bloque de resumen obligatorio ({' o '.join(marcadores)})."
            )

        # 2. Longitud mínima.
        palabras = len(texto_limpio.split())
        if palabras < cls.MIN_PALABRAS_CAPITULO:
            fallos.append(
                f"Capítulo demasiado corto ({palabras} palabras; "
                f"mínimo {cls.MIN_PALABRAS_CAPITULO})."
            )

        # 3. Final abrupto: termina en suspensivos o sin puntuación de cierre.
        ultima_linea = ""
        for linea in reversed(texto_limpio.splitlines()):
            linea = linea.strip()
            if linea and not linea.startswith("-") and not linea.startswith("#"):
                ultima_linea = linea
                break

        if ultima_linea.endswith("..."):
            fallos.append("Capítulo truncado: termina en suspensivos.")
        elif ultima_linea and ultima_linea[-1] not in {".", "!", "?", "\"", "'", "”", ">"}:
            fallos.append("Capítulo truncado: la última línea no cierra con puntuación final.")

        # 4. Al menos una escena (scene break) solo para ficción.
        if (
            esquema.dominio == "ficcion"
            and palabras >= cls.MIN_PALABRAS_CAPITULO
            and texto_limpio.count("***") < 1
        ):
            fallos.append("Falta al menos un scene break ('***') para separar escenas.")

        return not fallos, fallos

    # ── Preestimación de costes ──────────────────────────────
    @staticmethod
    def preestimar_costes(
        ruta_contexto: str | Path,
        limite_tokens: int = 200_000,
        modelo: str = "gpt-4o",
    ) -> tuple[bool, list[str], int]:
        ruta = Path(ruta_contexto)
        fallos: list[str] = []
        if not ruta.exists():
            fallos.append(f"No se encuentra el contexto: {ruta}")
            return False, fallos, 0

        contenido = ruta.read_text(encoding="utf-8")
        estimacion_tokens = contar_tokens_reales(contenido, modelo=modelo)

        if estimacion_tokens > limite_tokens:
            fallos.append(
                f"Contexto estimado en {estimacion_tokens:,} tokens. Límite: {limite_tokens:,}."
            )

        return not fallos, fallos, estimacion_tokens

    # ── Validación de EPUB ───────────────────────────────────
    @staticmethod
    def validar_epub(ruta_epub: str | Path) -> tuple[bool, list[str]]:
        ruta = Path(ruta_epub)
        fallos: list[str] = []
        if not ruta.exists():
            fallos.append(f"No se encuentra el EPUB: {ruta}")
            return False, fallos

        try:
            with zipfile.ZipFile(ruta, "r") as zf:
                namelist = zf.namelist()
                if "mimetype" not in namelist:
                    fallos.append("Falta el archivo mimetype en el EPUB.")

                try:
                    container = zf.read("META-INF/container.xml").decode("utf-8")
                    if "application/oebps-package+xml" not in container:
                        fallos.append("container.xml no apunta al OPF.")
                except KeyError:
                    fallos.append("Falta META-INF/container.xml en el EPUB.")

                opfs = [n for n in namelist if n.endswith(".opf")]
                if not opfs:
                    fallos.append("No se encontró el OPF del EPUB.")
        except zipfile.BadZipFile as exc:
            fallos.append(f"El archivo no es un ZIP válido: {exc}")
            return False, fallos

        try:
            from ebooklib import epub

            libro = epub.read_epub(str(ruta))
            items = list(libro.get_items())
            if not items:
                fallos.append("El EPUB no contiene items.")
        except ImportError:
            logger.warning("EbookLib no disponible; validación EPUB básica completada.")
        except Exception as exc:
            fallos.append(f"EbookLib no pudo leer el EPUB: {exc}")

        return not fallos, fallos

    # ── Validación de ficha de personaje ─────────────────────
    @staticmethod
    def validar_ficha_personaje(ruta_ficha: str | Path) -> tuple[bool, list[str]]:
        ruta = Path(ruta_ficha)
        fallos: list[str] = []
        if not ruta.exists():
            fallos.append(f"No se encuentra la ficha: {ruta}")
            return False, fallos

        contenido = ruta.read_text(encoding="utf-8")
        secciones_requeridas = [
            "## IDENTIDAD",
            "## APARIENCIA FISICA",
            "## PSIQUE Y PERSONALIDAD",
            "## INTERACCIONES",
        ]
        faltantes = [s for s in secciones_requeridas if s not in contenido]
        if faltantes:
            fallos.append(f"Faltan secciones requeridas: {', '.join(faltantes)}")

        return not fallos, fallos

    # ── Validación completa de un nivel hoja ─────────────────
    def validar_nivel(
        self,
        proyecto: str,
        *slugs: str,
        limite_tokens: int = 200_000,
        contenido: str | None = None,
        incluir_estructura: bool = True,
    ) -> ValidationResult:
        """Valida un nivel hoja según el esquema activo del proyecto.

        Args:
            proyecto: slug del proyecto.
            *slugs: slugs de los niveles estructurales desde la raíz hasta la hoja.
            limite_tokens: límite de tokens estimados para el contexto.
            contenido: texto del borrador en staging. Si se indica, se valida
                ese texto (formato y completitud) en lugar del estado previo en
                disco (``borrador.md``/``texto_v*.md``/``resumen_*.md``).
            incluir_estructura: si es False, no se revalida la estructura
                global del proyecto (útil al auditar una tarea concreta).
        """
        ruta_proyecto = ROOT_DIR / "proyectos" / proyecto
        schema = cargar_esquema_proyecto(proyecto, root_dir=ruta_proyecto.parent.parent)
        if len(slugs) != len(schema.niveles):
            raise ValueError(
                f"El esquema '{schema.slug}' requiere {len(schema.niveles)} niveles, "
                f"se recibieron {len(slugs)}"
            )
        ruta_capitulo = schema.ruta_nivel(
            proyecto, *slugs, root_dir=ruta_proyecto.parent.parent
        )
        ruta_borrador = ruta_capitulo / "borrador.md"
        nivel_hoja = schema.nivel_hoja()
        ruta_resumen = ruta_capitulo / f"resumen_{nivel_hoja.slug}.md"
        ruta_contexto = ruta_capitulo / "contexto_enviado.md"
        capitulo_id = "_".join(slugs)

        fallos: list[str] = []
        estado: dict[str, Any] = {"capitulo_id": capitulo_id, "slugs": slugs}

        if incluir_estructura:
            ok_estructura, fallos_estructura = self.validar_estructura_ip(ruta_proyecto)
            fallos.extend(fallos_estructura)

        # Con contenido de staging, el resumen en disco pertenece al estado
        # previo: su bloque se valida sobre el propio texto (validar_completitud).
        if contenido is None and not ruta_resumen.exists():
            fallos.append(f"Falta resumen_{nivel_hoja.slug}.md para {capitulo_id}.")

        if contenido is not None:
            ok_formato, fallos_formato = self.validar_formato_tipografico_contenido(contenido)
            fallos.extend(fallos_formato)
            ok_completo, fallos_completitud = self.validar_completitud(
                contenido, esquema=schema
            )
            fallos.extend(fallos_completitud)
        else:
            # El borrador puede vivir en borrador.md o como versión generada texto_vNNN.md.
            ruta_borrador_a_validar = ruta_borrador
            if ruta_borrador.exists() and ruta_borrador.read_text(encoding="utf-8").strip():
                ruta_borrador_a_validar = ruta_borrador
            else:
                ultima = ultima_version_texto(ruta_capitulo)
                if ultima is not None:
                    ruta_borrador_a_validar = ultima
                elif ruta_borrador.exists():
                    ruta_borrador_a_validar = ruta_borrador
                else:
                    estado["borrador_ausente"] = True

            if ruta_borrador_a_validar.exists():
                ok_formato, fallos_formato = self.validar_formato_tipografico(
                    ruta_borrador_a_validar
                )
                fallos.extend(fallos_formato)

        if ruta_contexto.parent.exists():
            contextos = sorted(ruta_contexto.parent.glob("contexto_enviado_v*.md"), reverse=True)
            if contextos:
                ok_costes, fallos_costes, tokens = self.preestimar_costes(
                    contextos[0], limite_tokens
                )
                fallos.extend(fallos_costes)
                estado["tokens_estimados"] = tokens

        return ValidationResult(ok=not fallos, fallos=fallos, estado=estado)

    def validar_capitulo(
        self,
        proyecto: str,
        arco: str,
        capitulo: str,
        limite_tokens: int = 200_000,
    ) -> ValidationResult:
        """Wrapper legacy para validar un capítulo de novela (arco + capítulo)."""
        return self.validar_nivel(
            proyecto, arco, capitulo, limite_tokens=limite_tokens
        )


# ─────────────────────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────────────────────
def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Escudo Técnico MORGENSTERN")
    parser.add_argument(
        "--proyecto",
        type=validar_slug,
        default=None,
        help=(
            "Slug del proyecto a validar "
            "(obligatorio salvo con --archivo/--ficha/--contexto/--epub)."
        ),
    )
    parser.add_argument(
        "--arco",
        type=validar_slug,
        default="001_genesis",
        help="Slug del arco narrativo.",
    )
    parser.add_argument(
        "--capitulo",
        type=validar_slug,
        default="001_despertar",
        help="Identificador del capítulo.",
    )
    parser.add_argument(
        "--archivo",
        type=str,
        help="Validar directamente un archivo Markdown de salida.",
    )
    parser.add_argument(
        "--ficha",
        type=str,
        help="Validar una ficha de personaje modular.",
    )
    parser.add_argument(
        "--contexto",
        type=str,
        help="Preestimar costes de un archivo de contexto.",
    )
    parser.add_argument(
        "--epub",
        type=str,
        help="Validar un EPUB generado.",
    )
    parser.add_argument(
        "--limite-tokens",
        type=int,
        default=int(os.getenv("CONTEXT_TOKEN_BUDGET", "200000")),
        help="Límite de tokens permitido.",
    )
    return parser


def parse_args(args: list[str] | None = None) -> argparse.Namespace:
    return _build_parser().parse_args(args)


def _print_result(ok: bool, fallos: list[str], label: str) -> None:
    print(f"\n=== {label} ===")
    if ok and not fallos:
        print(" [OK] Validación aprobada.")
        return
    for fallo in fallos:
        print(f" [FALLO] {fallo}")
    if ok:
        print(" [OK] Validación aprobada con advertencias.")
    else:
        print(" [RECHAZADO] Validación fallida.")


def main(args: list[str] | None = None) -> None:
    parser = _build_parser()
    parsed = parser.parse_args(args)
    validador = ValidadorMorgenstern()

    if parsed.archivo:
        ok, fallos = validador.validar_formato_tipografico(parsed.archivo)
        _print_result(ok, fallos, f"Formato tipográfico: {parsed.archivo}")
        return

    if parsed.ficha:
        ok, fallos = validador.validar_ficha_personaje(parsed.ficha)
        _print_result(ok, fallos, f"Ficha de personaje: {parsed.ficha}")
        return

    if parsed.contexto:
        ok, fallos, tokens = validador.preestimar_costes(parsed.contexto, parsed.limite_tokens)
        print(f"\n=== Preestimación de costes: {parsed.contexto} ===")
        print(f" Tokens estimados: {tokens:,}")
        for fallo in fallos:
            print(f" [FALLO] {fallo}")
        if not fallos:
            print(" [OK] Presupuesto aceptado.")
        return

    if parsed.epub:
        ok, fallos = validador.validar_epub(parsed.epub)
        _print_result(ok, fallos, f"EPUB: {parsed.epub}")
        return

    if parsed.proyecto is None:
        parser.error("the following arguments are required: --proyecto")

    resultado = validador.validar_capitulo(
        parsed.proyecto, parsed.arco, parsed.capitulo, parsed.limite_tokens
    )
    _print_result(
        resultado.ok,
        resultado.fallos,
        f"Validando {parsed.proyecto} :: {parsed.arco}_{parsed.capitulo}",
    )


if __name__ == "__main__":
    main()
