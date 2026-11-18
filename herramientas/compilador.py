"""
MORGENSTERN — Compilador EPUB

Convierte los capítulos procesados de una IP en un EPUB comercialmente válido
usando EbookLib. Inyecta CSS, metadatos, portada e índice.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import TYPE_CHECKING, Any

from herramientas import config
from herramientas import paths as paths_mod
from herramientas.typo_fixer import normalizar_texto
from herramientas.utils.hash_utils import SourceHasher, hash_archivo

if TYPE_CHECKING:
    from herramientas.services import DistributionManifest, ManifestManager

logger = logging.getLogger("morgenstern.compilador")
ROOT_DIR = config.ROOT_DIR

CSS_DEFAULT = """
body {
    font-family: Georgia, "Times New Roman", serif;
    font-size: 1.1em;
    line-height: 1.6;
    margin: 1em;
    text-align: justify;
}
h1 {
    font-size: 1.8em;
    text-align: center;
    margin-top: 2em;
    margin-bottom: 1em;
    page-break-before: always;
}
h2 {
    font-size: 1.4em;
    margin-top: 1.5em;
}
p {
    text-indent: 1.5em;
    margin: 0;
}
hr {
    border: none;
    text-align: center;
    margin: 2em 0;
}
hr::before {
    content: "***";
}
""".strip()


class CompiladorEPUB:
    def __init__(
        self,
        proyecto: str,
        titulo: str,
        autor: str,
        idioma: str = "es",
        css: str | None = None,
        portada: Path | None = None,
        arco: str | None = None,
        capitulo: str | None = None,
        slugs: tuple[str, ...] | None = None,
        descripcion: str | None = None,
        serie: str | None = None,
        numero_tomo: str | None = None,
        editorial: str | None = None,
        isbn: str | None = None,
        derechos: str | None = None,
        fecha_publicacion: str | None = None,
        aplicar_typo_fix: bool = True,
    ):
        self.proyecto = proyecto
        self.titulo = titulo
        self.autor = autor
        self.idioma = idioma
        self.css = css or CSS_DEFAULT
        self.portada = portada
        self.arco = arco
        self.capitulo = capitulo
        self.slugs = slugs or ()
        self.ruta_proyecto = ROOT_DIR / "proyectos" / proyecto
        self.aplicar_typo_fix = aplicar_typo_fix

        config_export = self._cargar_config_export()
        self.descripcion = (
            descripcion
            or config_export.get("descripcion")
            or os.getenv("MORGENSTERN_EPUB_DESCRIPCION")
        )
        self.serie = (
            serie or config_export.get("serie") or os.getenv("MORGENSTERN_EPUB_SERIE")
        )
        self.numero_tomo = (
            numero_tomo
            or config_export.get("numero_tomo")
            or os.getenv("MORGENSTERN_EPUB_NUMERO_TOMO")
        )
        self.editorial = (
            editorial
            or config_export.get("editorial")
            or os.getenv("MORGENSTERN_EPUB_EDITORIAL")
        )
        self.isbn = isbn or config_export.get("isbn") or os.getenv("MORGENSTERN_EPUB_ISBN")
        self.derechos = (
            derechos
            or config_export.get("derechos")
            or os.getenv("MORGENSTERN_EPUB_DERECHOS")
        )
        self.fecha_publicacion = (
            fecha_publicacion
            or config_export.get("fecha_publicacion")
            or os.getenv("MORGENSTERN_EPUB_FECHA_PUBLICACION")
        )

    def _cargar_config_export(self) -> dict[str, Any]:
        """Lee metadatos de exportación desde la configuración del proyecto."""
        ruta = self.ruta_proyecto / ".agentes" / "config_export.json"
        if ruta.exists():
            try:
                data = json.loads(ruta.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
            except (json.JSONDecodeError, OSError):
                pass
        return {}

    @staticmethod
    def _coincide(nombre: str, filtro: str) -> bool:
        """Comprueba si un nombre de carpeta coincide con un filtro.

        Acepta coincidencia exacta o por slug sin el prefijo numérico:
        ``001_nombre`` coincide tanto con ``001_nombre`` como con ``nombre``.
        """
        if nombre == filtro:
            return True
        return f"_{filtro}" in nombre and nombre.endswith(f"_{filtro}")

    @staticmethod
    def _slugs_coinciden(slugs: tuple[str, ...], filtro: tuple[str, ...]) -> bool:
        """Comprueba si los slugs de un nivel coinciden con un filtro parcial."""
        if len(filtro) > len(slugs):
            return False
        return all(
            CompiladorEPUB._coincide(slugs[i], filtro[i]) for i in range(len(filtro))
        )

    @staticmethod
    def _limpiar_prefijo_numerico(nombre: str) -> str:
        """Convierte '001_nombre_arco' en 'Nombre arco'."""
        partes = nombre.split("_", 1)
        if len(partes) == 2 and partes[0].isdigit():
            return partes[1].replace("_", " ").title()
        return nombre.replace("_", " ").title()

    def _listar_capitulos(self) -> list[Path]:
        return [
            cap
            for caps in self._listar_capitulos_por_arco().values()
            for cap in caps
        ]

    def _listar_capitulos_por_arco(self) -> dict[str, list[Path]]:
        """Lista los niveles hoja agrupados por su contenedor padre.

        Mantiene el nombre legacy "arco" por compatibilidad, pero en esquemas
        no novela el agrupador es el slug del nivel inmediatamente superior a
        la hoja (parte, capítulo, etc.).
        """
        capitulos_por_arco: dict[str, list[Path]] = {}
        root_dir = self.ruta_proyecto.parent.parent
        filtro = self.slugs if self.slugs else ()
        for ruta_nivel, slugs in paths_mod.iter_niveles_hoja_con_slugs(
            self.proyecto, root_dir=root_dir
        ):
            if not slugs:
                continue
            if filtro and not self._slugs_coinciden(slugs, filtro):
                continue
            if self.arco is not None and not self._coincide(slugs[0], self.arco):
                continue
            if self.capitulo is not None and not self._coincide(slugs[-1], self.capitulo):
                continue
            # Import perezoso para evitar ciclo con services/__init__.
            from herramientas.services.artifact_service import ultima_version_texto

            ultima = ultima_version_texto(ruta_nivel)
            if ultima is None:
                texto = ruta_nivel / "texto.md"
                if texto.exists():
                    ultima = texto
            if ultima is not None:
                padre = slugs[-2] if len(slugs) >= 2 else slugs[0]
                capitulos_por_arco.setdefault(padre, []).append(ultima)

        return dict(sorted(capitulos_por_arco.items()))

    def hash_fuentes(self) -> str:
        """Devuelve una huella de todas las fuentes que influyen en el EPUB.

        Además del contenido de los capítulos, incluye CSS, metadatos, portada
        y las versiones de las librerías de renderizado, invalidando la caché
        cuando cambia cualquier ingrediente.
        """
        hasher = SourceHasher()
        for ruta in self._listar_capitulos():
            hasher.update_file(ruta)
        hasher.update_text(self.css)
        hasher.update_dict(
            {
                "titulo": self.titulo,
                "autor": self.autor,
                "idioma": self.idioma,
                "arco": self.arco,
                "capitulo": self.capitulo,
                "descripcion": self.descripcion,
                "serie": self.serie,
                "numero_tomo": self.numero_tomo,
                "editorial": self.editorial,
                "isbn": self.isbn,
                "derechos": self.derechos,
                "fecha_publicacion": self.fecha_publicacion,
                "typo_fix": self.aplicar_typo_fix,
            }
        )
        creditos = self.ruta_proyecto / "recursos" / "creditos.md"
        if creditos.is_file():
            hasher.update_text("recursos/creditos.md")
            hasher.update_file(creditos)
        hasher.update_file(self.portada)
        hasher.update_module_version("ebooklib")
        hasher.update_module_version("markdown")
        return hasher.hexdigest()

    def hash_capitulos(self) -> str:
        """Alias de compatibilidad para ``hash_fuentes``."""
        return self.hash_fuentes()

    def _markdown_a_html(self, markdown_text: str) -> str:
        try:
            import markdown
        except ImportError as exc:
            raise ImportError("Instala 'markdown': pip install markdown") from exc

        if self.aplicar_typo_fix:
            markdown_text = normalizar_texto(markdown_text)

        html = markdown.markdown(markdown_text, extensions=["extra", "toc", "nl2br"])
        # Envolver en XHTML compatible con EPUB. Sin DOCTYPE ni XML declaration,
        # EbookLib los añade al escribir el EPUB.
        return (
            '<html xmlns="http://www.w3.org/1999/xhtml">'
            "<head>"
            '<meta charset="UTF-8"/>'
            '<link rel="stylesheet" type="text/css" href="style.css"/>'
            "<title>Capítulo</title>"
            "</head>"
            f"<body>{html}</body>"
            "</html>"
        )

    def compilar(
        self,
        output: Path,
        *,
        manifest_manager: Any = None,
    ) -> Path:
        ruta, _ = self.compilar_con_estado(output, manifest_manager=manifest_manager)
        return ruta

    def compilar_con_estado(
        self,
        output: Path,
        *,
        manifest_manager: ManifestManager | None = None,
        hash_por_nivel: dict[str, str] | None = None,
        grafo: dict[str, list[str]] | None = None,
    ) -> tuple[Path, bool]:
        """Devuelve la ruta y si se reutilizó exactamente la edición verificada."""
        from herramientas.services import ManifestManager
        from herramientas.validadores import ValidadorMorgenstern

        mm = manifest_manager if isinstance(manifest_manager, ManifestManager) else None
        hash_fuentes = self.hash_fuentes()
        if mm is not None:
            manifest = mm.cargar()
            if (
                not mm.niveles_desactualizados(manifest, hash_por_nivel or {})
                and mm.epub_actualizado(manifest, output, hash_fuentes)
            ):
                logger.info("[EPUB] Sin cambios detectados; usando caché verificada.")
                return output, True

        output.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=output.parent, suffix=".epub", delete=False) as archivo:
            temporal = Path(archivo.name)
        try:
            self._escribir_epub(temporal)
            valido, fallos = ValidadorMorgenstern.validar_epub(temporal)
            if not valido:
                raise ValueError(f"El EPUB generado no supera la validación: {', '.join(fallos)}")

            if mm is None:
                temporal.replace(output)
            else:
                hash_resultado = hash_archivo(temporal)

                def publicar(manifest: DistributionManifest) -> None:
                    temporal.replace(output)
                    manifest.hash_epub = hash_fuentes
                    manifest.hash_archivo_epub = hash_resultado
                    if hash_por_nivel is not None:
                        manifest.hash_por_nivel = hash_por_nivel
                    if grafo is not None:
                        manifest.grafo_dependencias = grafo

                mm.actualizar_bajo_lock(publicar)
        finally:
            temporal.unlink(missing_ok=True)
        return output, False

    def _escribir_epub(self, output: Path) -> None:
        try:
            from ebooklib import epub
        except ImportError as exc:
            raise ImportError("Instala 'ebooklib': pip install ebooklib") from exc

        capitulos = self._listar_capitulos()
        if not capitulos:
            raise ValueError("No hay capítulos procesados para compilar.")

        book = epub.EpubBook()
        identificador = self.isbn if self.isbn else f"morgenstern-{self.proyecto}"
        book.set_identifier(identificador)
        book.set_title(self.titulo)
        book.set_language(self.idioma)
        book.add_author(self.autor)

        if self.descripcion:
            book.add_metadata("DC", "description", self.descripcion)
        if self.serie:
            book.add_metadata("DC", "subject", self.serie)
        if self.numero_tomo:
            book.add_metadata("DC", "subject", f"Tomo {self.numero_tomo}")
        if self.editorial:
            book.add_metadata("DC", "publisher", self.editorial)
        if self.derechos:
            book.add_metadata("DC", "rights", self.derechos)
        if self.fecha_publicacion:
            book.add_metadata("DC", "date", self.fecha_publicacion)

        # CSS
        style = epub.EpubItem(
            uid="style",
            file_name="style.css",
            media_type="text/css",
            content=self.css,
        )
        book.add_item(style)

        book.spine = ["nav"]

        # Portada
        if self.portada and self.portada.exists():
            ext = self.portada.suffix.lower().replace(".", "")
            mime = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png"}.get(
                ext, "image/jpeg"
            )
            imagen_portada = epub.EpubImage(
                uid="portada",
                file_name=f"portada.{ext}",
                media_type=mime,
                content=self.portada.read_bytes(),
            )
            book.add_item(imagen_portada)

            pagina_portada = epub.EpubHtml(
                uid="portada-html",
                file_name="portada.xhtml",
                lang=self.idioma,
            )
            pagina_portada.content = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml">
<head><title>Portada</title></head>
<body style="text-align:center;">
    <img src="portada.{ext}" alt="Portada" style="max-width:100%;height:auto;"/>
</body>
</html>"""
            book.add_item(pagina_portada)
            book.spine.append(pagina_portada)

        # Créditos opcionales
        ruta_creditos = self.ruta_proyecto / "recursos" / "creditos.md"
        if ruta_creditos.exists():
            creditos_html = self._markdown_a_html(ruta_creditos.read_text(encoding="utf-8"))
            pagina_creditos = epub.EpubHtml(
                uid="creditos",
                file_name="creditos.xhtml",
                title="Créditos",
                lang=self.idioma,
            )
            pagina_creditos.content = creditos_html
            pagina_creditos.add_item(style)
            book.add_item(pagina_creditos)
            book.spine.append(pagina_creditos)

        # Capítulos con TOC jerárquico por arco
        toc: list[Any] = []
        capitulos_por_arco = self._listar_capitulos_por_arco()
        global_idx = 0
        for nombre_arco, caps in capitulos_por_arco.items():
            titulo_arco = self._limpiar_prefijo_numerico(nombre_arco)
            seccion = epub.Section(titulo_arco)
            items: list[epub.EpubHtml] = []
            for ruta_capitulo in caps:
                global_idx += 1
                texto_md = ruta_capitulo.read_text(encoding="utf-8")
                match = re.search(r"^#\s+(.+)$", texto_md, re.MULTILINE)
                titulo_capitulo = match.group(1).strip() if match else f"Capítulo {global_idx}"

                html = self._markdown_a_html(texto_md)
                capitulo = epub.EpubHtml(
                    uid=f"cap{global_idx}",
                    file_name=f"capitulo_{global_idx}.xhtml",
                    title=titulo_capitulo,
                    lang=self.idioma,
                )
                capitulo.content = html
                capitulo.add_item(style)
                book.add_item(capitulo)
                book.spine.append(capitulo)
                items.append(capitulo)
            toc.append((seccion, items))

        book.toc = toc
        book.add_item(epub.EpubNcx())

        # EpubNav se genera automáticamente a partir de book.toc.
        book.add_item(epub.EpubNav())

        epub.write_epub(str(output), book, {"raise_exceptions": True})


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Compilador EPUB MORGENSTERN")
    parser.add_argument("--proyecto", type=str, required=True, help="Slug del proyecto.")
    parser.add_argument("--titulo", type=str, required=True, help="Título de la obra.")
    parser.add_argument("--autor", type=str, default="MORGENSTERN", help="Autor.")
    parser.add_argument(
        "--output",
        type=str,
        help="Ruta del EPUB resultante.",
    )
    parser.add_argument("--css", type=str, help="Ruta a un archivo CSS personalizado.")
    parser.add_argument("--portada", type=str, help="Ruta a la imagen de portada.")
    parser.add_argument("--idioma", type=str, default="es", help="Código de idioma.")
    parser.add_argument("--arco", type=str, help="Slug o carpeta de arco a compilar.")
    parser.add_argument(
        "--capitulo", type=str, help="Slug o carpeta de capítulo a compilar."
    )
    return parser.parse_args()


def main() -> None:
    args = _parse_args()

    sufijo = ""
    if args.capitulo:
        sufijo = f"_{args.capitulo}"
    elif args.arco:
        sufijo = f"_{args.arco}"

    output = Path(
        args.output
        or (
            ROOT_DIR
            / "proyectos"
            / args.proyecto
            / "distribucion"
            / "epub"
            / f"{args.proyecto}{sufijo}.epub"
        )
    )

    css = None
    if args.css:
        css = Path(args.css).read_text(encoding="utf-8")

    portada = Path(args.portada) if args.portada else None

    compilador = CompiladorEPUB(
        proyecto=args.proyecto,
        titulo=args.titulo,
        autor=args.autor,
        idioma=args.idioma,
        css=css,
        portada=portada,
        arco=args.arco,
        capitulo=args.capitulo,
    )
    ruta = compilador.compilar(output)
    logger.info("EPUB compilado: %s", ruta)


if __name__ == "__main__":
    main()
