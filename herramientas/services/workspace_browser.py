"""Exploración local, acotada y de solo lectura de los proyectos."""

from __future__ import annotations

import argparse
import re
from dataclasses import dataclass
from pathlib import Path

from herramientas.paths import ROOT_DIR
from herramientas.services.work_schema import cargar_esquema_proyecto

TEXT_EXTENSIONS = {".md", ".txt", ".json", ".yaml", ".yml", ".csv", ".srt"}
PREVIEW_LIMIT = 128 * 1024


@dataclass(frozen=True)
class WorkspaceEntry:
    """Entrada del explorador; slugs=None indica un directorio no estructural."""

    path: Path
    project: str
    directory: bool
    slugs: tuple[str, ...] | None = None


class WorkspaceBrowser:
    """Resuelve rutas y niveles sin depender de una interfaz gráfica."""

    def __init__(self, root: Path | None = None) -> None:
        self.root = (root or ROOT_DIR).resolve()
        self.projects = self.root / "proyectos"

    def entry(self, path: Path) -> WorkspaceEntry:
        """Valida pertenencia al proyecto y descubre su nivel mediante WorkSchema."""
        resolved = path.resolve(strict=True)
        relative = resolved.relative_to(self.projects.resolve())
        if not relative.parts or any(part.startswith((".", "_")) for part in relative.parts):
            raise ValueError("Ruta interna o ajena al explorador de proyectos.")
        # No seguir enlaces entre proyectos, tampoco cuando permanecen dentro de proyectos/.
        lexical = path.absolute().relative_to(self.projects)
        if lexical.parts[0] != relative.parts[0]:
            raise ValueError("No se permiten enlaces a otros proyectos.")
        project = relative.parts[0]
        schema = cargar_esquema_proyecto(project, root_dir=self.root)
        slugs: tuple[str, ...] | None = () if len(relative.parts) == 1 else None
        candidate: list[str] = []
        parts = relative.parts[1:]
        offset = 0
        for index, level in enumerate(schema.niveles):
            folder = level.plural if index == 0 else schema.niveles[index - 1].carpeta_hijos
            if folder:
                if offset >= len(parts) or parts[offset] != folder:
                    break
                offset += 1
            if offset >= len(parts) or not re.match(r"^\d{3}_", parts[offset]):
                break
            candidate.append(parts[offset])
            offset += 1
            if offset == len(parts) and resolved.is_dir():
                slugs = tuple(candidate)
                break
        return WorkspaceEntry(resolved, project, resolved.is_dir(), slugs)

    def children(self, path: Path) -> list[WorkspaceEntry]:
        """Lista un solo directorio; no recorre toda la IP al arrancar la aplicación."""
        parent = self.entry(path)
        if not parent.directory:
            raise ValueError("La entrada no es un directorio.")
        entries = [
            self.entry(child)
            for child in parent.path.iterdir()
            if not child.name.startswith((".", "_"))
            and not child.is_symlink()
            and not getattr(child, "is_junction", lambda: False)()
            and (child.is_dir() or child.suffix.lower() in TEXT_EXTENSIONS)
        ]

        # Orden numérico también para las versiones legacy texto_v<time_ns>.md.
        def sort_key(entry: WorkspaceEntry) -> tuple[bool, str, int]:
            match = re.fullmatch(r"texto_v(\d+)\.md", entry.path.name)
            return (
                not entry.directory,
                "texto_v" if match else entry.path.name.casefold(),
                -int(match[1]) if match else 0,
            )

        return sorted(entries, key=sort_key)

    def preview(self, path: Path) -> tuple[str, bool]:
        """Lee como máximo 128 KiB; rechaza binarios y rutas externas."""
        entry = self.entry(path)
        if entry.directory or entry.path.suffix.lower() not in TEXT_EXTENSIONS:
            raise ValueError("Selecciona un documento de texto.")
        with entry.path.open("rb") as stream:
            raw = stream.read(PREVIEW_LIMIT + 1)
        truncated = len(raw) > PREVIEW_LIMIT
        raw = raw[:PREVIEW_LIMIT]
        if b"\x00" in raw:
            raise ValueError("El documento parece binario.")
        # El límite puede cortar un carácter UTF-8 al final, no el resto del documento.
        import codecs

        decoder = codecs.getincrementaldecoder("utf-8-sig")()
        return decoder.decode(raw, final=not truncated), truncated


def main() -> None:
    """CLI de inspección local sin modificar proyectos."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    browser = WorkspaceBrowser()
    if args.path.is_dir():
        for entry in browser.children(args.path):
            print(entry.path.name)
    else:
        print(browser.preview(args.path)[0])


if __name__ == "__main__":
    main()
