"""Tests para la coerción de tipos del executor."""

from __future__ import annotations

import pytest

from herramientas.services.tooling.errors import ToolRegistryError
from herramientas.services.tooling.executor_coerce import (
    coerce_argumentos,
    coerce_valor,
)


def test_coerce_valor_string() -> None:
    assert coerce_valor(123, "string") == "123"


def test_coerce_valor_integer() -> None:
    assert coerce_valor("5", "integer") == 5
    assert coerce_valor(5, "integer") == 5


def test_coerce_valor_boolean() -> None:
    assert coerce_valor("true", "boolean") is True
    assert coerce_valor("no", "boolean") is False


def test_coerce_valor_object_desde_json() -> None:
    assert coerce_valor('{"a": 1}', "object") == {"a": 1}


def test_coerce_valor_object_falla() -> None:
    with pytest.raises(ToolRegistryError):
        coerce_valor(123, "object")


def test_coerce_argumentos_convierte_tipos() -> None:
    argumentos = {"consulta": "magia", "top_k": "3"}
    parametros = {
        "consulta": {"tipo": "string"},
        "top_k": {"tipo": "integer"},
    }
    resultado = coerce_argumentos(argumentos, parametros)
    assert resultado["consulta"] == "magia"
    assert resultado["top_k"] == 3
