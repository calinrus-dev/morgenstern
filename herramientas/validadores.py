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

from herramientas import config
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
    def validar_estructura_ip(ruta_proyecto: str | Path) -> bool:
        ruta = Path(ruta_proyecto)
        if not ruta.exists():
            print(f" [RECHAZADO] El proyecto no existe: {ruta}")
            return False

        carpetas_criticas = [
            "mundo/setting",
            "mundo/sistemas",
            "mundo/geografia/mapa",
            "mundo",
            "personajes",
            "tension",
            "linea_temporal",
            "arcos",
        ]
        archivos_criticos = [
            "config_proyecto.md",
            "mundo/setting/genero.md",
            "mundo/setting/tono.md",
            "mundo/setting/reglas_del_mundo.md",
            "mundo/eventos_pasivos.md",
            "mundo/geografia/facciones.md",
            "tension/curva_maestra.md",
            "linea_temporal/cronologia.md",
        ]

        ok = True
        for carpeta in carpetas_criticas:
            if not (ruta / carpeta).exists():
                print(f" [RECHAZADO] Falta la estructura crítica: {carpeta}")
                ok = False

        for archivo in archivos_criticos:
            if not (ruta / archivo).exists():
                print(f" [RECHAZADO] Falta el archivo crítico: {archivo}")
                ok = False

        if ok:
            print(" [OK] Validación estructural de IP aprobada.")
        return ok

    # ── Validación tipográfica y de estilo ───────────────────
    @staticmethod
    def validar_formato_tipografico(ruta_archivo_markdown: str | Path) -> bool:
        ruta = Path(ruta_archivo_markdown)
        if not ruta.exists():
            print(f" [RECHAZADO] No se encuentra el archivo: {ruta}")
            return False

        contenido = ruta.read_text(encoding="utf-8")
        errores = 0

        # 1. Guiones cortos en diálogos. Se exige em-dash (—).
        # Se detecta '-' pegado directamente a texto (p. ej. '-Hola') para no
        # confundir con listas Markdown válidas ('- Elemento').
        if re.search(r"(?m)^-\w", contenido):
            print(
                " [FALLO TIPOGRÁFICO]: Diálogos con guión corto al inicio de línea. "
                "Usa em-dash '—'."
            )
            errores += 1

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
                print(f" [FALLO DE ESTILO]: Detectado texto basura de IA ('{filler}').")
                errores += 1

        # 3. Presencia de encabezado principal.
        if not re.search(r"^# ", contenido, re.MULTILINE):
            print(" [FALLO ESTRUCTURAL]: Falta encabezado H1.")
            errores += 1

        # 4. No más de un H1.
        h1_count = len(re.findall(r"^# ", contenido, re.MULTILINE))
        if h1_count > 1:
            print(f" [FALLO ESTRUCTURAL]: Múltiples H1 detectados ({h1_count}).")
            errores += 1

        # 5. Espacios en blanco al final de línea.
        if re.search(r"[ \t]+$", contenido, re.MULTILINE):
            print(" [FALLO DE LIMPIEZA]: Espacios en blanco al final de línea.")
            errores += 1

        if errores == 0:
            print(" [OK] Validación tipográfica aprobada.")
        return errores == 0

    # ── Preestimación de costes ──────────────────────────────
    @staticmethod
    def preestimar_costes(
        ruta_contexto: str | Path,
        limite_tokens: int = 200_000,
        modelo: str = "gpt-4o",
    ) -> bool:
        ruta = Path(ruta_contexto)
        if not ruta.exists():
            print(f" [RECHAZADO] No se encuentra el contexto: {ruta}")
            return False

        contenido = ruta.read_text(encoding="utf-8")
        estimacion_tokens = contar_tokens_reales(contenido, modelo=modelo)

        if estimacion_tokens > limite_tokens:
            print(
                f" [BLOQUEO DE PRESUPUESTO]: "
                f"Contexto estimado en {estimacion_tokens:,} tokens. Límite: {limite_tokens:,}."
            )
            return False

        print(
            f" [OK] Presupuesto aceptado: {estimacion_tokens:,} tokens estimados "
            f"(límite {limite_tokens:,})."
        )
        return True

    # ── Validación de EPUB ───────────────────────────────────
    @staticmethod
    def validar_epub(ruta_epub: str | Path) -> bool:
        ruta = Path(ruta_epub)
        if not ruta.exists():
            print(f" [RECHAZADO] No se encuentra el EPUB: {ruta}")
            return False

        try:
            with zipfile.ZipFile(ruta, "r") as zf:
                namelist = zf.namelist()
                if "mimetype" not in namelist:
                    print(" [RECHAZADO] Falta el archivo mimetype en el EPUB.")
                    return False

                container = zf.read("META-INF/container.xml").decode("utf-8")
                if "application/oebps-package+xml" not in container:
                    print(" [RECHAZADO] container.xml no apunta al OPF.")
                    return False

                # Verificar que exista al menos un fichero OPF.
                opfs = [n for n in namelist if n.endswith(".opf")]
                if not opfs:
                    print(" [RECHAZADO] No se encontró el OPF del EPUB.")
                    return False
        except zipfile.BadZipFile as exc:
            print(f" [RECHAZADO] El archivo no es un ZIP válido: {exc}")
            return False

        # Validación con EbookLib si está disponible.
        try:
            from ebooklib import epub

            libro = epub.read_epub(str(ruta))
            items = list(libro.get_items())
            if not items:
                print(" [RECHAZADO] El EPUB no contiene items.")
                return False
        except ImportError:
            print(" [AVISO] EbookLib no disponible; validación EPUB básica completada.")
        except Exception as exc:
            print(f" [RECHAZADO] EbookLib no pudo leer el EPUB: {exc}")
            return False

        print(" [OK] Validación de EPUB aprobada.")
        return True

    # ── Validación de ficha de personaje ─────────────────────
    @staticmethod
    def validar_ficha_personaje(ruta_ficha: str | Path) -> bool:
        ruta = Path(ruta_ficha)
        if not ruta.exists():
            print(f" [RECHAZADO] No se encuentra la ficha: {ruta}")
            return False

        contenido = ruta.read_text(encoding="utf-8")
        secciones_requeridas = [
            "## IDENTIDAD",
            "## APARIENCIA FISICA",
            "## PSIQUE Y PERSONALIDAD",
            "## INTERACCIONES",
        ]
        faltantes = [s for s in secciones_requeridas if s not in contenido]
        if faltantes:
            print(f" [FALLO DE FICHA]: Faltan secciones requeridas: {', '.join(faltantes)}")
            return False

        print(" [OK] Ficha de personaje validada.")
        return True

    # ── Validación completa de un capítulo ───────────────────
    def validar_capitulo(
        self,
        proyecto: str,
        arco: str,
        capitulo: str,
        limite_tokens: int = 200_000,
    ) -> bool:
        ruta_proyecto = ROOT_DIR / "proyectos" / proyecto
        ruta_capitulo = ruta_proyecto / "arcos" / arco / "capitulos" / capitulo
        ruta_borrador = ruta_capitulo / "borrador.md"
        ruta_resumen = ruta_capitulo / "resumen_capitulo.md"
        ruta_contexto = ruta_capitulo / "contexto_enviado.md"
        capitulo_id = f"{arco}_{capitulo}"

        print(f"\n=== Validando {proyecto} :: {capitulo_id} ===")

        ok = self.validar_estructura_ip(ruta_proyecto)

        if not ruta_resumen.exists():
            print(f" [FALLO ESTRUCTURAL]: Falta resumen_capitulo.md para {capitulo_id}.")
            ok = False

        if ruta_borrador.exists():
            ok = self.validar_formato_tipografico(ruta_borrador) and ok
        else:
            print(f" [AVISO] No existe borrador para {capitulo_id}.")

        # Buscar el contexto enviado más reciente si existe.
        if ruta_contexto.parent.exists():
            contextos = sorted(ruta_contexto.parent.glob("contexto_enviado_v*.md"), reverse=True)
            if contextos:
                ok = self.preestimar_costes(contextos[0], limite_tokens) and ok

        return ok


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


def _parse_args(args: list[str] | None = None) -> argparse.Namespace:
    return _build_parser().parse_args(args)


def main(args: list[str] | None = None) -> None:
    parser = _build_parser()
    parsed = parser.parse_args(args)
    validador = ValidadorMorgenstern()

    if parsed.archivo:
        validador.validar_formato_tipografico(parsed.archivo)
        return

    if parsed.ficha:
        validador.validar_ficha_personaje(parsed.ficha)
        return

    if parsed.contexto:
        validador.preestimar_costes(parsed.contexto, parsed.limite_tokens)
        return

    if parsed.epub:
        validador.validar_epub(parsed.epub)
        return

    if parsed.proyecto is None:
        parser.error("the following arguments are required: --proyecto")

    validador.validar_capitulo(parsed.proyecto, parsed.arco, parsed.capitulo, parsed.limite_tokens)


if __name__ == "__main__":
    main()
