"""Orquestador de ejecución de herramientas."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from herramientas.services.artifact_service import ArtifactService
from herramientas.services.models import HumanConfirmationRequiredError
from herramientas.services.structure_service import StructureService
from herramientas.services.task_registry import TaskRegistry
from herramientas.services.tooling.errors import ToolRegistryError
from herramientas.services.tooling.executor_audit import tool_audit
from herramientas.services.tooling.executor_coerce import (
    coerce_argumentos,
    coerce_valor,
)
from herramientas.services.tooling.executor_compile import tool_compile_verify
from herramientas.services.tooling.executor_plan import tool_plan
from herramientas.services.tooling.executor_project import (
    tool_create_arc,
    tool_create_chapter,
    tool_create_character,
    tool_create_container,
    tool_init_project,
    tool_status,
    tool_update_system_prompt,
)
from herramientas.services.tooling.executor_read import tool_read
from herramientas.services.tooling.executor_search import tool_search_lore
from herramientas.services.tooling.executor_write import (
    tool_create_artifact,
    tool_edit_staging,
)
from herramientas.services.tooling.schema import schema_interno
from herramientas.utils.validation import validar_slug


class ToolExecutor:
    """Ejecutor concreto de las palancas semánticas del agente.

    Mantiene los métodos privados `_tool_*` y `_coerce_*` para compatibilidad
    con callers y tests existentes.
    """

    def __init__(
        self,
        proyecto: str,
        task_registry: TaskRegistry,
        artifact_service: ArtifactService,
        structure_service: StructureService,
        ruta_proyecto: Path,
    ) -> None:
        self.proyecto = proyecto
        self.task_registry = task_registry
        self.artifact_service = artifact_service
        self.structure_service = structure_service
        self._ruta_proyecto = ruta_proyecto

    # ------------------------------------------------------------------
    # Coerción de tipos (API privada expuesta por compatibilidad)
    # ------------------------------------------------------------------
    def _coerce_valor(self, valor: Any, tipo: str) -> Any:
        return coerce_valor(valor, tipo)

    def _coerce_argumentos(
        self, argumentos: dict[str, Any], parametros: dict[str, Any]
    ) -> dict[str, Any]:
        return coerce_argumentos(argumentos, parametros)

    # ------------------------------------------------------------------
    # Herramientas de lectura/escritura
    # ------------------------------------------------------------------
    def _tool_read(self, ruta_raw: str) -> str:
        return tool_read(ruta_raw, self._ruta_proyecto)

    def _tool_edit_staging(self, task_id: str, contenido: str) -> str:
        return tool_edit_staging(
            task_id=task_id,
            contenido=contenido,
            proyecto=self.proyecto,
            artifact_service=self.artifact_service,
        )

    async def _tool_create_artifact(
        self,
        *slugs: str,
        tipo: str,
        contenido: str,
        descripcion: str = "",
    ) -> str:
        return await tool_create_artifact(
            tuple(slugs),
            tipo=tipo,
            contenido=contenido,
            descripcion=descripcion,
            proyecto=self.proyecto,
            artifact_service=self.artifact_service,
        )

    # ------------------------------------------------------------------
    # Herramientas de búsqueda y plan
    # ------------------------------------------------------------------
    async def _tool_search_lore(self, consulta: str, top_k: int) -> list[dict[str, Any]]:
        return await tool_search_lore(self.proyecto, consulta, top_k)

    def _tool_plan(self, accion: str, parametros: dict[str, Any]) -> str:
        return tool_plan(
            accion=accion,
            parametros=parametros,
            proyecto=self.proyecto,
            task_registry=self.task_registry,
        )

    # ------------------------------------------------------------------
    # Herramientas de creación estructural
    # ------------------------------------------------------------------
    async def _tool_init_project(
        self,
        slug: str,
        nombre: str | None = None,
        genero: str = "fantasia",
        subgenero: str = "",
        tono: str = "oscuro",
        estilo: str = "tercera_persona_cercana",
        pov: str = "tercera_persona",
        publico: str = "adulto_joven",
        longitud: str = "novela_estandar",
        tipo_obra: str = "novela",
        esquema: str | None = None,
        objetivo: str = "",
        voz: str = "",
        narrador: str = "",
    ) -> str:
        return await tool_init_project(
            slug=slug,
            structure_service=self.structure_service,
            nombre=nombre,
            genero=genero,
            subgenero=subgenero,
            tono=tono,
            estilo=estilo,
            pov=pov,
            publico=publico,
            longitud=longitud,
            tipo_obra=tipo_obra,
            esquema=esquema,
            objetivo=objetivo,
            voz=voz,
            narrador=narrador,
        )

    async def _tool_create_container(
        self,
        tipo: str,
        slug: str,
        titulo: str,
        ruta_padre: list[str] | None = None,
    ) -> str:
        return await tool_create_container(
            proyecto=self.proyecto,
            tipo=tipo,
            slug=slug,
            titulo=titulo,
            ruta_padre=ruta_padre,
        )

    async def _tool_update_system_prompt(self, contenido: str) -> str:
        return await tool_update_system_prompt(self.proyecto, contenido)

    def _tool_status(self) -> str:
        return tool_status(self.proyecto, self._ruta_proyecto)

    async def _tool_create_arc(
        self,
        slug: str,
        titulo: str,
        tipo_arco: str = "desarrollo",
    ) -> str:
        return await tool_create_arc(
            proyecto=self.proyecto,
            structure_service=self.structure_service,
            slug=slug,
            titulo=titulo,
            tipo_arco=tipo_arco,
        )

    async def _tool_create_chapter(
        self,
        arco: str,
        slug: str,
        titulo: str,
        beat: str = "desarrollo",
        tension: int = 5,
        emocion: str = "inquietud",
    ) -> str:
        return await tool_create_chapter(
            proyecto=self.proyecto,
            structure_service=self.structure_service,
            arco=arco,
            slug=slug,
            titulo=titulo,
            beat=beat,
            tension=tension,
            emocion=emocion,
        )

    async def _tool_create_character(
        self,
        nombre: str,
        rol: str = "secundario",
        **datos: Any,
    ) -> str:
        return await tool_create_character(
            proyecto=self.proyecto,
            structure_service=self.structure_service,
            nombre=nombre,
            rol=rol,
            **datos,
        )

    # ------------------------------------------------------------------
    # Auditoría y compilación
    # ------------------------------------------------------------------
    async def _tool_audit(
        self, proyecto: str, *slugs: str, contenido: str | None = None
    ) -> dict[str, Any]:
        return await tool_audit(proyecto, *slugs, contenido=contenido)

    async def _tool_compile_verify(self, *slugs: str) -> dict[str, Any]:
        return await tool_compile_verify(self.proyecto, *slugs)

    # ------------------------------------------------------------------
    # Dispatch principal
    # ------------------------------------------------------------------
    async def execute(self, nombre: str, argumentos: dict[str, Any]) -> dict[str, Any]:
        """Ejecuta una herramienta validada y devuelve un resultado estructurado."""
        esquema = self._esquema_herramienta(nombre)
        if esquema is None:
            return {"ok": False, "error": f"Herramienta desconocida: '{nombre}'."}

        error = self._validar_argumentos(argumentos, esquema)
        if error:
            return error

        argumentos = {
            **argumentos,
            **self._coerce_argumentos(argumentos, esquema.get("parametros", {})),
        }

        dispatch = self._dispatchers.get(nombre)
        if dispatch is None:
            return {"ok": False, "error": f"Herramienta no implementada: '{nombre}'."}

        try:
            return {"ok": True, "resultado": await dispatch(self, argumentos)}
        except HumanConfirmationRequiredError:
            raise
        except ToolRegistryError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception as exc:  # pragma: no cover - protección de última línea
            return {"ok": False, "error": f"Error inesperado en '{nombre}': {exc}"}

    @staticmethod
    def _esquema_herramienta(nombre: str) -> dict[str, Any] | None:
        for h in schema_interno():
            if h["nombre"] == nombre:
                return h
        return None

    @staticmethod
    def _validar_argumentos(
        argumentos: dict[str, Any], esquema: dict[str, Any]
    ) -> dict[str, Any] | None:
        for requerido in esquema.get("required", []):
            if requerido not in argumentos or argumentos[requerido] is None:
                return {"ok": False, "error": f"Falta parámetro obligatorio: {requerido}"}
        return None

    async def _dispatch_read(self, argumentos: dict[str, Any]) -> str:
        return self._tool_read(argumentos.get("ruta", ""))

    async def _dispatch_create_artifact(self, argumentos: dict[str, Any]) -> str:
        slugs = argumentos.get("slugs")
        if slugs is None:
            # Compatibilidad legacy con esquemas antiguos (arco + capitulo).
            arco = argumentos.get("arco")
            capitulo = argumentos.get("capitulo")
            slugs = [s for s in (arco, capitulo) if s]
        return await self._tool_create_artifact(
            *slugs,
            tipo=argumentos.get("tipo", ""),
            contenido=argumentos.get("contenido", ""),
            descripcion=argumentos.get("descripcion", ""),
        )

    async def _dispatch_edit_staging(self, argumentos: dict[str, Any]) -> str:
        return self._tool_edit_staging(
            argumentos.get("task_id", ""),
            argumentos.get("contenido", ""),
        )

    async def _dispatch_init_project(self, argumentos: dict[str, Any]) -> str:
        return await self._tool_init_project(
            slug=argumentos.get("slug", ""),
            nombre=argumentos.get("nombre") or None,
            tipo_obra=argumentos.get("tipo_obra", "novela"),
            esquema=argumentos.get("esquema") or None,
            genero=argumentos.get("genero", "fantasia"),
            subgenero=argumentos.get("subgenero", ""),
            tono=argumentos.get("tono", "oscuro"),
            estilo=argumentos.get("estilo", "tercera_persona_cercana"),
            pov=argumentos.get("pov", "tercera_persona"),
            voz=argumentos.get("voz", ""),
            narrador=argumentos.get("narrador", ""),
            publico=argumentos.get("publico", "adulto_joven"),
            longitud=argumentos.get("longitud", "novela_estandar"),
            objetivo=argumentos.get("objetivo", ""),
        )

    async def _dispatch_create_container(self, argumentos: dict[str, Any]) -> str:
        return await self._tool_create_container(
            tipo=argumentos.get("tipo", ""),
            slug=argumentos.get("slug", ""),
            titulo=argumentos.get("titulo", ""),
            ruta_padre=argumentos.get("ruta_padre") or [],
        )

    async def _dispatch_update_system_prompt(self, argumentos: dict[str, Any]) -> str:
        return await self._tool_update_system_prompt(argumentos.get("contenido", ""))

    async def _dispatch_status(self, _argumentos: dict[str, Any]) -> str:
        return self._tool_status()

    async def _dispatch_create_arc(self, argumentos: dict[str, Any]) -> str:
        return await self._tool_create_arc(
            slug=argumentos.get("slug", ""),
            titulo=argumentos.get("titulo", ""),
            tipo_arco=argumentos.get("tipo_arco", "desarrollo"),
        )

    async def _dispatch_create_chapter(self, argumentos: dict[str, Any]) -> str:
        return await self._tool_create_chapter(
            arco=argumentos.get("arco", ""),
            slug=argumentos.get("slug", ""),
            titulo=argumentos.get("titulo", ""),
            beat=argumentos.get("beat", "desarrollo"),
            tension=argumentos.get("tension", 5),
            emocion=argumentos.get("emocion", "inquietud"),
        )

    async def _dispatch_create_character(self, argumentos: dict[str, Any]) -> str:
        extras = {
            k: v
            for k, v in argumentos.items()
            if k not in {"nombre", "rol"}
        }
        return await self._tool_create_character(
            nombre=argumentos.get("nombre", ""),
            rol=argumentos.get("rol", "secundario"),
            **extras,
        )

    async def _dispatch_audit(self, argumentos: dict[str, Any]) -> dict[str, Any]:
        slugs = argumentos.get("slugs")
        if not slugs:
            # Compatibilidad legacy con esquemas antiguos (arco + capitulo).
            arco = argumentos.get("arco", "")
            capitulo = argumentos.get("capitulo", "")
            slugs = [arco, capitulo] if arco and capitulo else []
        proyecto = argumentos.get("proyecto", "")
        try:
            if proyecto:
                validar_slug(proyecto, "proyecto")
            for slug in slugs:
                if slug:
                    validar_slug(slug)
        except ValueError as exc:
            raise ToolRegistryError(str(exc)) from exc
        return await self._tool_audit(
            proyecto,
            *slugs,
            contenido=argumentos.get("contenido"),
        )

    async def _dispatch_plan(self, argumentos: dict[str, Any]) -> str:
        return self._tool_plan(
            argumentos.get("accion", ""),
            argumentos.get("parametros", {}),
        )

    async def _dispatch_search_lore(self, argumentos: dict[str, Any]) -> list[dict[str, Any]]:
        return await self._tool_search_lore(
            argumentos.get("consulta", ""),
            argumentos.get("top_k", 3),
        )

    async def _dispatch_compile_verify(
        self, argumentos: dict[str, Any]
    ) -> dict[str, Any]:
        slugs = argumentos.get("slugs")
        if slugs is None:
            # Compatibilidad legacy con esquemas antiguos (arco + capitulo).
            arco = argumentos.get("arco")
            capitulo = argumentos.get("capitulo")
            slugs = [s for s in (arco, capitulo) if s]
        return await self._tool_compile_verify(*slugs)

    _dispatchers: dict[str, Callable[[ToolExecutor, dict[str, Any]], Awaitable[Any]]] = {
        "read": _dispatch_read,
        "create_artifact": _dispatch_create_artifact,
        "edit_staging": _dispatch_edit_staging,
        "init_project": _dispatch_init_project,
        "create_container": _dispatch_create_container,
        "update_system_prompt": _dispatch_update_system_prompt,
        "status": _dispatch_status,
        "create_arc": _dispatch_create_arc,
        "create_chapter": _dispatch_create_chapter,
        "create_character": _dispatch_create_character,
        "audit": _dispatch_audit,
        "plan": _dispatch_plan,
        "search_lore": _dispatch_search_lore,
        "compile_verify": _dispatch_compile_verify,
    }
