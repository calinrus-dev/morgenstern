"""Normalización tipográfica para textos de MORGENSTERN.

Convierte artefactos comunes de texto generado o mal formateado en convenciones
tipográficas en español:
- Comillas rectas a « ».
- Tres puntos a elipsis.
- Guiones dobles/triples a em-dash.
- Espacios antes de puntuación eliminados.
- Espacios múltiples reducidos.

La normalización es conservadora: no toca contenido entre bloques de código
ni URLs. Tampoco toca el frontmatter YAML inicial ni los separadores
horizontales Markdown (``---``, ``***``, ``___`` solos en una línea).
"""

from __future__ import annotations

import re

# Expresiones regulares precompiladas
_RE_ESPACIOS_MULTIPLES = re.compile(r"[ \t]+")
_RE_ESPACIO_ANTES_PUNTUACION = re.compile(r"(?<=\w)\s+([,;:.?!])")
_RE_PUNTOS_SUSPENSIVOS = re.compile(r"\.{3,}")
_RE_GUIONES = re.compile(r"-{2,}")
_RE_EM_DASH_INICIO_LINEA = re.compile(r"^(\s*)—\s+")

# Segmentos protegidos: no se normalizan bajo ningún concepto.
_RE_FRONTMATTER = re.compile(r"\A---[^\S\n]*\n.*?\n---[^\S\n]*(?:\n|\Z)", re.DOTALL)
_RE_FENCE = re.compile(r"^\s*```")
_RE_SEPARADOR_MD = re.compile(r"^\s{0,3}(?:-{3,}|\*{3,}|_{3,})\s*$")
_RE_PROTEGIDO_INLINE = re.compile(r"(`[^`\n]*`|https?://[^\s\"'«»]+)")


def normalizar_texto(texto: str) -> str:
    """Aplica normalización tipográfica básica a un texto en español."""
    frontmatter, cuerpo = _extraer_frontmatter(texto)
    return frontmatter + _normalizar_cuerpo(cuerpo)


def _extraer_frontmatter(texto: str) -> tuple[str, str]:
    """Separa el frontmatter YAML inicial (``---\\n...\\n---``) del cuerpo."""
    match = _RE_FRONTMATTER.match(texto)
    if not match:
        return "", texto
    return match.group(0), texto[match.end() :]


def _normalizar_cuerpo(texto: str) -> str:
    """Normaliza línea a línea, respetando fences de código y separadores."""
    lineas = texto.split("\n")
    en_fence = False
    resultado: list[str] = []
    for linea in lineas:
        if _RE_FENCE.match(linea):
            en_fence = not en_fence
            resultado.append(linea)
            continue
        if en_fence or _RE_SEPARADOR_MD.match(linea):
            resultado.append(linea)
            continue
        resultado.append(_normalizar_linea_prosa(linea))
    return "\n".join(resultado)


def _normalizar_linea_prosa(linea: str) -> str:
    """Normaliza una línea de prosa protegiendo código inline y URLs."""
    # Em-dash al inicio de línea (diálogos): pegar al texto.
    linea = _RE_EM_DASH_INICIO_LINEA.sub(r"\1—", linea)
    partes = _RE_PROTEGIDO_INLINE.split(linea)
    normalizadas = [
        parte if indice % 2 == 1 else _normalizar_prosa(parte)
        for indice, parte in enumerate(partes)
    ]
    return "".join(normalizadas).rstrip()


def _normalizar_prosa(texto: str) -> str:
    """Aplica las normalizaciones tipográficas a un fragmento de prosa."""
    texto = _normalizar_comillas(texto)
    texto = _RE_PUNTOS_SUSPENSIVOS.sub("…", texto)
    texto = _RE_GUIONES.sub("—", texto)
    # Espacios antes de signos de puntuación.
    texto = _RE_ESPACIO_ANTES_PUNTUACION.sub(r"\1", texto)
    # Reducir espacios múltiples.
    texto = _RE_ESPACIOS_MULTIPLES.sub(" ", texto)
    return texto


def _normalizar_comillas(texto: str) -> str:
    """Convierte comillas rectas a españolas, alternando niveles."""
    resultado: list[str] = []
    nivel = 0
    for caracter in texto:
        if caracter == '"':
            if nivel == 0:
                resultado.append("«")
                nivel = 1
            else:
                resultado.append("»")
                nivel = 0
        else:
            resultado.append(caracter)
    return "".join(resultado)
