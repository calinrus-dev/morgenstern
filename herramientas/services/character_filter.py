"""Filtro compartido de personajes por aparición en el texto.

Única implementación usada por el orquestador y por ``ContextBuilder`` para
seleccionar las fichas de personaje relevantes. Semántica:

- Coincidencia de **palabra completa** (regex ``\\b``) sobre el texto en
  minúsculas, para evitar falsos positivos (``ana`` no matchea ``ventana``).
- Longitud mínima de candidato: 3 caracteres.
- Candidatos: nombre de carpeta (sin prefijo numérico), sus partes separadas
  por ``_`` y los aliases declarados en la ficha (frontmatter YAML o campo
  ``- **Alias:**`` de Markdown).
- Carga de fichas modulares: ``ficha.md`` siempre; ``evolucion.md`` y
  ``relaciones.md`` cuando ``incluir_fichas_modulares=True``.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

import yaml

logger = logging.getLogger("morgenstern.services.character_filter")

LONGITUD_MINIMA_CANDIDATO = 3
FICHAS_MODULARES = ("ficha.md", "evolucion.md", "relaciones.md")


def obtener_aliases(ruta_ficha: Path) -> list[str]:
    """Extrae los aliases de una ficha de personaje (YAML frontmatter o Markdown)."""
    if not ruta_ficha.exists():
        return []
    contenido = ruta_ficha.read_text(encoding="utf-8")
    return [alias.lower() for alias in extraer_aliases(contenido, fuente=ruta_ficha)]


def extraer_aliases(contenido: str, *, fuente: Path | None = None) -> list[str]:
    """Lee alias desde Markdown o YAML, conservando la grafía de la ficha."""
    aliases: list[str] = []

    # 1. Frontmatter YAML: ``aliases: [a, b]`` o ``alias: "a, b"``.
    match = re.match(r"^---\s*\n(.*?)\n---\s*\n", contenido, re.DOTALL)
    if match:
        try:
            data = yaml.safe_load(match.group(1))
            if isinstance(data, dict):
                aliases_val = data.get("aliases") or data.get("alias")
                if isinstance(aliases_val, list):
                    aliases.extend(str(a).strip() for a in aliases_val)
                elif isinstance(aliases_val, str):
                    aliases.extend(a.strip() for a in aliases_val.split(",") if a.strip())
        except Exception as exc:
            logger.warning(
                "[Personajes] Frontmatter YAML inválido en %s (%s)", fuente, type(exc).__name__
            )

    # 2. Campo de alias en la sección de identidad: ``- **Alias:** Vlad, Tenebris``.
    match_alias = re.search(r"-[ \t]*\*\*Alias:\*\*[ \t]*(.+)", contenido, re.IGNORECASE)
    if match_alias:
        seen = {alias.lower() for alias in aliases}
        for val in re.split(r"[,;|]", match_alias.group(1)):
            val_clean = re.sub(r"[`*_]", "", val.strip())
            if val_clean and val_clean.lower() not in seen:
                aliases.append(val_clean)
                seen.add(val_clean.lower())

    return aliases


def candidatos_personaje(personaje_dir: Path) -> list[str]:
    """Devuelve los candidatos de coincidencia (nombre de carpeta, partes y aliases)."""
    nombre_carpeta = personaje_dir.name.lower().lstrip("0123456789_")
    aliases = obtener_aliases(personaje_dir / "ficha.md")

    candidatos = [nombre_carpeta] + aliases
    # Si el nombre de la carpeta tiene guión bajo, agregar partes
    # (ej. "vlad" y "tenebris" de "vlad_tenebris").
    if "_" in nombre_carpeta:
        candidatos.extend(nombre_carpeta.split("_"))

    return list({c.lower().strip() for c in candidatos if c.strip()})


def personaje_mencionado(personaje_dir: Path, texto_lower: str) -> bool:
    """Indica si algún candidato del personaje aparece como palabra completa."""
    for cand in candidatos_personaje(personaje_dir):
        if len(cand) < LONGITUD_MINIMA_CANDIDATO:
            continue
        if re.search(rf"\b{re.escape(cand)}\b", texto_lower):
            return True
    return False


def filtrar_personajes(
    ruta_proyecto: Path,
    texto: str,
    *,
    incluir_fichas_modulares: bool = True,
) -> list[Path]:
    """Selecciona las fichas de personajes cuyo nombre o alias aparezcan en el texto.

    Args:
        ruta_proyecto: ruta raíz del proyecto (contiene ``personajes/``).
        texto: borrador o texto donde buscar apariciones.
        incluir_fichas_modulares: si es ``True`` devuelve ``ficha.md``,
            ``evolucion.md`` y ``relaciones.md``; si no, solo ``ficha.md``.

    Returns:
        Lista ordenada de rutas de fichas a incluir en el contexto.
    """
    ruta_personajes = ruta_proyecto / "personajes"
    if not ruta_personajes.exists():
        return []

    seleccionados: list[Path] = []
    texto_lower = texto.lower()
    for personaje_dir in sorted(ruta_personajes.iterdir()):
        if not personaje_dir.is_dir():
            continue
        if not personaje_mencionado(personaje_dir, texto_lower):
            continue
        if incluir_fichas_modulares:
            seleccionados.extend(personaje_dir / ficha for ficha in FICHAS_MODULARES)
        else:
            seleccionados.append(personaje_dir / "ficha.md")
        logger.debug("[Personajes] Incluido %s por alias/nombre", personaje_dir.name)

    if not seleccionados:
        logger.warning("[Personajes] Ningun personaje detectado en el borrador.")

    return seleccionados
