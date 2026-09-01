"""Coerción de tipos de argumentos provenientes del LLM."""

from __future__ import annotations

import json
from typing import Any

from herramientas.services.tooling.errors import ToolRegistryError


def coerce_valor(valor: Any, tipo: str) -> Any:
    """Convierte un valor proveniente del LLM al tipo esperado por el esquema."""
    if tipo in {"string", "str"}:
        return str(valor)
    if tipo in {"integer", "int"}:
        return int(valor)
    if tipo in {"number", "float"}:
        return float(valor)
    if tipo in {"boolean", "bool"}:
        if isinstance(valor, str):
            return valor.lower() in {"true", "1", "si", "sí", "yes"}
        return bool(valor)
    if tipo in {"object", "dict"}:
        if isinstance(valor, dict):
            return valor
        if isinstance(valor, str):
            return json.loads(valor)
        raise ToolRegistryError(
            f"No se pudo convertir el parámetro a objeto: {valor!r}"
        )
    if tipo in {"array", "list"}:
        if isinstance(valor, list):
            return valor
        if isinstance(valor, str):
            return json.loads(valor)
        raise ToolRegistryError(
            f"No se pudo convertir el parámetro a lista: {valor!r}"
        )
    return valor


def coerce_argumentos(
    argumentos: dict[str, Any], parametros: dict[str, Any]
) -> dict[str, Any]:
    """Valida y coacciona los argumentos según el esquema de la herramienta."""
    coaccionados: dict[str, Any] = {}
    for nombre_param, meta in parametros.items():
        if nombre_param not in argumentos:
            continue
        tipo = meta.get("tipo", "string")
        try:
            coaccionados[nombre_param] = coerce_valor(
                argumentos[nombre_param], tipo
            )
        except Exception as exc:
            raise ToolRegistryError(
                f"Parámetro '{nombre_param}' debe ser de tipo {tipo}: {exc}"
            ) from exc
    return coaccionados
