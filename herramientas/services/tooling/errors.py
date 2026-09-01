"""Excepciones de la jaula semántica de herramientas."""

from __future__ import annotations


class ToolRegistryError(Exception):
    """Error controlado de la jaula de herramientas."""


class ToolSecurityError(ToolRegistryError):
    """La llamada a herramienta viola una regla de seguridad."""
