"""Tests para las excepciones de tooling."""

from __future__ import annotations

import pytest

from herramientas.services.tooling.errors import (
    ToolRegistryError,
    ToolSecurityError,
)


def test_tool_security_error_is_registry_error() -> None:
    assert issubclass(ToolSecurityError, ToolRegistryError)


def test_tool_registry_error_is_catchable() -> None:
    with pytest.raises(ToolRegistryError):
        raise ToolRegistryError("boom")


def test_tool_security_error_is_catchable_as_registry_error() -> None:
    with pytest.raises(ToolRegistryError):
        raise ToolSecurityError("boom")
