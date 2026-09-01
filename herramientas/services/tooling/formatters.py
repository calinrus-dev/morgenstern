"""Conversores de esquemas internos a formatos OpenAI y Anthropic."""

from __future__ import annotations

from typing import Any

from herramientas.services.tooling.schema import schema_interno

_TIPO_INTERNO_A_OPENAI: dict[str, str] = {
    "string": "string",
    "str": "string",
    "integer": "integer",
    "int": "integer",
    "number": "number",
    "float": "number",
    "boolean": "boolean",
    "bool": "boolean",
    "object": "object",
    "dict": "object",
    "array": "array",
    "list": "array",
}


def _convertir_tipo(tipo_interno: str) -> str:
    return _TIPO_INTERNO_A_OPENAI.get(tipo_interno, "string")


def _propiedades_openai(parametros: dict[str, Any]) -> dict[str, Any]:
    propiedades: dict[str, Any] = {}
    for nombre, meta in parametros.items():
        prop: dict[str, Any] = {"type": _convertir_tipo(meta.get("tipo", "string"))}
        if "descripcion" in meta:
            prop["description"] = meta["descripcion"]
        if prop["type"] == "array" and "items" in meta:
            prop["items"] = meta["items"]
        propiedades[nombre] = prop
    return propiedades


def obtener_esquema_herramientas_openai() -> list[dict[str, Any]]:
    """Devuelve las herramientas en formato Function Calling de OpenAI/Kimi."""
    return [
        {
            "type": "function",
            "function": {
                "name": h["nombre"],
                "description": h["descripcion"],
                "parameters": {
                    "type": "object",
                    "properties": _propiedades_openai(h.get("parametros", {})),
                    "required": list(h.get("required", [])),
                },
            },
        }
        for h in schema_interno()
    ]


def _propiedades_anthropic(parametros: dict[str, Any]) -> dict[str, Any]:
    propiedades: dict[str, Any] = {}
    for nombre, meta in parametros.items():
        prop: dict[str, Any] = {"type": _convertir_tipo(meta.get("tipo", "string"))}
        if "descripcion" in meta:
            prop["description"] = meta["descripcion"]
        if prop["type"] == "array" and "items" in meta:
            prop["items"] = meta["items"]
        propiedades[nombre] = prop
    return propiedades


def obtener_esquema_herramientas_anthropic() -> list[dict[str, Any]]:
    """Devuelve las herramientas en formato nativo de Anthropic."""
    resultado: list[dict[str, Any]] = []
    for h in schema_interno():
        item: dict[str, Any] = {
            "name": h["nombre"],
            "description": h["descripcion"],
            "input_schema": {
                "type": "object",
                "properties": _propiedades_anthropic(h.get("parametros", {})),
            },
        }
        requeridos = list(h.get("required", []))
        if requeridos:
            item["input_schema"]["required"] = requeridos
        resultado.append(item)
    return resultado
