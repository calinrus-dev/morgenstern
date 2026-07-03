"""
MORGENSTERN — Compilador EPUB

Convierte los capítulos procesados de una IP en un EPUB comercialmente válido
usando EbookLib. Inyecta CSS, metadatos, portada e índice.
"""

from __future__ import annotations

import argparse
import hashlib
import re
from pathlib import Path
from typing import Any

from herramientas import config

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
    ):
        self.proyecto = proyecto
        self.titulo = titulo
        self.autor = autor
        self.idioma = idioma
        self.css = css or CSS_DEFAULT
        self.portada = portada
        self.arco = arco
        self.capitulo = capitulo
        self.ruta_proyecto = ROOT_DIR / "proyectos" / proyecto

    @staticmethod
    def _coincide(nombre: str, filtro: str) -> bool:
        """Comprueba si un nombre de carpeta coincide con un filtro.

        Acepta coincidencia exacta o por slug sin el prefijo numérico:
        ``001_nombre`` coincide tanto con ``001_nombre`` como con ``nombre``.
        """
        if nombre == filtro:
            return True
        return f"_{filtro}" in nombre and nombre.endswith(f"_{filtro}")

    def _listar_capitulos(self) -> list[Path]:
        ruta_arcos = self.ruta_proyecto / "arcos"
        if not ruta_arcos.exists():
            raise FileNotFoundError(f"No existe la carpeta de arcos: {ruta_arcos}")

        capitulos: list[Path] = []
        arcos = sorted(ruta_arcos.iterdir(), key=lambda p: p.name)
        for arco in arcos:
            if not arco.is_dir():
                continue
            if self.arco is not None and not self._coincide(arco.name, self.arco):
                continue
            ruta_capitulos = arco / "capitulos"
            if not ruta_capitulos.exists():
                continue
            for carpeta in sorted(ruta_capitulos.iterdir(), key=lambda p: p.name):
                if not carpeta.is_dir():
                    continue
                if self.capitulo is not None and not self._coincide(
                    carpeta.name, self.capitulo
                ):
                    continue
                # Tomar la versión más reciente de texto_v<ns>.md
                versiones = sorted(carpeta.glob("texto_v*.md"), reverse=True)
                if versiones:
                    capitulos.append(versiones[0])

        return capitulos

    def hash_capitulos(self) -> str:
        """Devuelve un hash agregado del contenido de todos los capítulos."""
        capitulos = self._listar_capitulos()
        sha = hashlib.sha256()
        for ruta in capitulos:
            sha.update(ruta.read_bytes())
        return sha.hexdigest()

    @staticmethod
    def _markdown_a_html(markdown_text: str) -> str:
        try:
            import markdown
        except ImportError as exc:
            raise ImportError("Instala 'markdown': pip install markdown") from exc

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
        from herramientas.services.manifest_manager import ManifestManager

        mm = manifest_manager if isinstance(manifest_manager, ManifestManager) else None
        manifest = mm.cargar() if mm else None
        hash_capitulos = self.hash_capitulos()

        if manifest is not None and manifest.hash_epub == hash_capitulos and output.exists():
            print("[EPUB] Sin cambios detectados; usando caché.")
            return output

        try:
            from ebooklib import epub
        except ImportError as exc:
            raise ImportError("Instala 'ebooklib': pip install ebooklib") from exc

        capitulos = self._listar_capitulos()
        if not capitulos:
            raise ValueError("No hay capítulos procesados para compilar.")

        book = epub.EpubBook()
        book.set_identifier(f"morgenstern-{self.proyecto}")
        book.set_title(self.titulo)
        book.set_language(self.idioma)
        book.add_author(self.autor)

        # CSS
        style = epub.EpubItem(
            uid="style",
            file_name="style.css",
            media_type="text/css",
            content=self.css,
        )
        book.add_item(style)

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
            book.spine = ["nav", pagina_portada]
        else:
            book.spine = ["nav"]

        # Capítulos
        toc: list[epub.EpubHtml] = []
        for idx, ruta_capitulo in enumerate(capitulos, start=1):
            texto_md = ruta_capitulo.read_text(encoding="utf-8")
            # Extraer H1 para el título del capítulo
            match = re.search(r"^#\s+(.+)$", texto_md, re.MULTILINE)
            titulo_capitulo = match.group(1).strip() if match else f"Capítulo {idx}"

            html = self._markdown_a_html(texto_md)
            capitulo = epub.EpubHtml(
                uid=f"cap{idx}",
                file_name=f"capitulo_{idx}.xhtml",
                title=titulo_capitulo,
                lang=self.idioma,
            )
            capitulo.content = html
            capitulo.add_item(style)
            book.add_item(capitulo)
            book.spine.append(capitulo)
            toc.append(capitulo)

        book.toc = toc
        book.add_item(epub.EpubNcx())

        # EpubNav se genera automáticamente a partir de book.toc.
        book.add_item(epub.EpubNav())

        output.parent.mkdir(parents=True, exist_ok=True)
        epub.write_epub(str(output), book)

        if mm is not None and manifest is not None:
            manifest.hash_epub = hash_capitulos
            mm.guardar(manifest)

        return output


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
    print(f"EPUB compilado: {ruta}")


if __name__ == "__main__":
    main()
