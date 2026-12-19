"""Menciones de un personaje en las revisiones guardadas de una obra."""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import re
import unicodedata
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path

from herramientas import paths
from herramientas.services.artifact_service import ultima_version_texto
from herramientas.services.character_filter import extraer_aliases
from herramientas.services.work_schema import cargar_esquema_proyecto
from herramientas.utils.validation import validar_slug

logger = logging.getLogger(__name__)
_MAX_SOURCE_BYTES = 2_000_000
_NAME = re.compile(
    r"^[ \t]*[-*][ \t]+(?:\*\*)?Nombre completo:[ \t]*(?:\*\*)?[ \t]*(.+)$", re.I | re.M
)


@dataclass(frozen=True)
class Appearance:
    path: str
    slugs: tuple[str, ...]
    revision: str
    line: int
    excerpt: str
    mentions: int


@dataclass(frozen=True)
class CharacterAppearances:
    names: list[str]
    ambiguous: list[str]
    documents: list[Appearance]
    skipped: int


def _normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split()).casefold()


def _read(path: Path, base: Path) -> str | None:
    # Solo fuentes reales de esta obra. Leemos de forma acotada también si cambia el tamaño.
    if not path.is_relative_to(base) or path.resolve() != path or not path.is_file():
        return None
    try:
        with path.open("rb") as source:
            content = source.read(_MAX_SOURCE_BYTES + 1)
        if len(content) <= _MAX_SOURCE_BYTES:
            return content.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    except (OSError, UnicodeDecodeError) as exc:
        logger.warning("No se pudo leer una fuente de apariciones (%s)", type(exc).__name__)
    return None


def _character_names(text: str) -> dict[str, str]:
    match = _NAME.search(text)
    heading = next(
        (line[2:].strip() for line in text.split("\n", 12)[:12] if line.startswith("# ")), ""
    )
    name = (match[1] if match else heading).strip()
    aliases = extraer_aliases(text)[:16]
    first_name = name.split(maxsplit=1)[0] if name else ""
    names: dict[str, str] = {}
    for candidate in [name, *aliases, first_name]:
        candidate = candidate.strip(" []\"'«»*")
        if 0 < len(candidate) <= 160:
            names.setdefault(_normalize(candidate), candidate)
    return names


def _find_mentions(
    content: str, pattern: re.Pattern[str], character_names: set[str]
) -> tuple[int, int, str]:
    mentions, first_line, excerpt = 0, 0, ""
    for index, line in enumerate(content.split("\n"), start=1):
        line = unicodedata.normalize("NFC", line)
        for match in pattern.finditer(line):
            if _normalize(match[0]) not in character_names:
                continue
            mentions += 1
            if not first_line:
                first_line = index
                start = max(0, match.start() - 75)
                end = match.end() + 125
                excerpt = ("…" if start else "") + line[start:end].strip()
                if end < len(line):
                    excerpt += "…"
    return mentions, first_line, excerpt


def find_character_appearances(
    project: str, character: str, *, root_dir: Path | None = None
) -> CharacterAppearances:
    """Detecta nombres inequívocos por capítulo. La ficha y el manuscrito son de solo lectura."""
    project = validar_slug(project, "proyecto")
    character = validar_slug(character, "personaje")
    root = (root_dir or paths.ROOT_DIR).resolve()
    base = root / "proyectos" / project
    if base.is_symlink() or not base.is_dir() or base.resolve() != base:
        raise ValueError("No existe la obra")
    schema = cargar_esquema_proyecto(project, root_dir=root)
    if not schema.tiene_personajes:
        raise ValueError("Este esquema no admite personajes")
    directory = base / "personajes"
    profiles: dict[str, dict[str, str]] = {}
    owners: defaultdict[str, set[str]] = defaultdict(set)
    for profile in sorted(directory.glob("*/ficha.md")):
        text = _read(profile, base)
        if text is None:
            continue
        slug = profile.parent.name
        profiles[slug] = _character_names(text)
        for name in profiles[slug]:
            owners[name].add(slug)
    if character not in profiles:
        raise ValueError("No existe la ficha del personaje o no se puede leer")

    selected = profiles[character]
    unique = {key for key in selected if owners[key] == {character}}
    names = [name for key, name in selected.items() if key in unique]
    ambiguous = [name for key, name in selected.items() if key not in unique]
    if not unique:
        return CharacterAppearances(names, ambiguous, [], 0)
    # El orden evita contar un nombre corto dentro del nombre completo de otro personaje.
    alternatives = [
        r"\s+".join(re.escape(word) for word in name.split())
        for name in sorted(owners, key=len, reverse=True)
    ]
    pattern = re.compile(r"(?<!\w)(?:" + "|".join(alternatives) + r")(?!\w)", re.I)
    documents = []
    skipped = 0
    for chapter, slugs in paths.iter_niveles_hoja_con_slugs(project, root_dir=root):
        source = ultima_version_texto(chapter) or chapter / "texto.md"
        if not source.exists():
            continue
        content = _read(source, base)
        if content is None:
            skipped += 1
            continue
        mentions, line, excerpt = _find_mentions(content, pattern, unique)
        if mentions:
            documents.append(
                Appearance(
                    path=source.relative_to(base).as_posix(),
                    slugs=slugs,
                    revision=hashlib.sha256(content.encode("utf-8")).hexdigest(),
                    line=line,
                    excerpt=excerpt,
                    mentions=mentions,
                )
            )
    return CharacterAppearances(names, ambiguous, documents, skipped)


def main() -> None:
    """Lista las apariciones de un personaje en formato JSON."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("proyecto")
    parser.add_argument("personaje", help="Nombre de la carpeta del personaje")
    args = parser.parse_args()
    result = find_character_appearances(args.proyecto, args.personaje)
    print(json.dumps(asdict(result), ensure_ascii=False))


if __name__ == "__main__":
    main()
