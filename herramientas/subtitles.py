"""Generación de subtítulos SRT para vídeos de MORGENSTERN.

Usa una heurística de palabras por minuto para estimar timestamps cuando no se
dispone de segmentos sincronizados del motor TTS.
"""

from __future__ import annotations

DEFAULT_WORDS_PER_MINUTE = 150.0


def _formatear_tiempo(segundos: float) -> str:
    """Convierte segundos a formato SRT HH:MM:SS,mmm."""
    horas = int(segundos // 3600)
    minutos = int((segundos % 3600) // 60)
    segs = int(segundos % 60)
    ms = int((segundos % 1) * 1000)
    return f"{horas:02d}:{minutos:02d}:{segs:02d},{ms:03d}"


def texto_a_srt(
    texto: str,
    *,
    duracion_total: float | None = None,
    palabras_por_minuto: float = DEFAULT_WORDS_PER_MINUTE,
) -> str:
    """Genera un string SRT a partir de un texto plano.

    Args:
        texto: Texto a subtitular. Los párrafos separados por líneas en blanco
            se convierten en entradas de subtítulo.
        duracion_total: Duración total en segundos. Si es None, se estima a
            partir del número de palabras y `palabras_por_minuto`.
        palabras_por_minuto: Velocidad de locución para la estimación.

    Returns:
        Contenido del archivo SRT.
    """
    parrafos = [p.strip() for p in texto.split("\n\n") if p.strip()]
    if not parrafos:
        return ""

    palabras = texto.split()
    total_palabras = len(palabras)
    if total_palabras == 0:
        return ""

    if duracion_total is None or duracion_total <= 0:
        duracion_total = (total_palabras / palabras_por_minuto) * 60.0

    duracion_por_palabra = duracion_total / total_palabras

    bloques: list[str] = []
    inicio = 0.0
    for idx, parrafo in enumerate(parrafos, start=1):
        palabras_parrafo = parrafo.split()
        if not palabras_parrafo:
            continue
        duracion = len(palabras_parrafo) * duracion_por_palabra
        fin = inicio + duracion
        bloques.append(
            f"{idx}\n"
            f"{_formatear_tiempo(inicio)} --> {_formatear_tiempo(fin)}\n"
            f"{parrafo}\n"
        )
        inicio = fin

    return "\n".join(bloques)
