"""
Jaula semántica de herramientas del agente MORGENSTERN.

Define las 4 palancas de acción del agente:

1. read       – Lectura restringida a archivos del proyecto activo.
2. edit_staging – Escritura obligatoriamente en la zona de aislamiento.
3. audit      – Validación y auditoría estructurada de un capítulo.
4. plan       – Manipulación controlada del registro de tareas.

Toda ejecución pasa por validaciones de seguridad (path traversal,
extensiones peligrosas, límites de tamaño) antes de tocar el sistema de
archivos o el registro de tareas.
"""

from __future__ import annotations

import asyncio
import json
import tempfile
from pathlib import Path
from typing import Any

from herramientas import paths as paths_mod
from herramientas.services.artifact_service import ArtifactService
from herramientas.services.task_registry import TaskRegistry
from herramientas.validadores import ValidadorMorgenstern


class ToolRegistryError(Exception):
    """Error controlado de la jaula de herramientas."""


class ToolSecurityError(ToolRegistryError):
    """La llamada a herramienta viola una regla de seguridad."""


class ToolRegistry:
    """Registro y ejecutor de las 4 palancas semánticas del agente."""

    MAX_READ_BYTES = 100_000
    MAX_STAGING_BYTES = 500_000
    PROHIBITED_SUFFIXES = (".env", ".key", ".pem", ".p12", ".pfx")

    def __init__(
        self,
        proyecto: str,
        task_registry: TaskRegistry,
        artifact_service: ArtifactService | None = None,
    ) -> None:
        self.proyecto = proyecto
        self.task_registry = task_registry
        self.artifact_service = artifact_service or ArtifactService(proyecto)
        self._ruta_proyecto = paths_mod.ruta_proyecto(proyecto)

    def schema(self) -> list[dict[str, Any]]:
        """Devuelve el esquema de herramientas para incluir en prompts."""
        return self._schema_interno()

    def _schema_interno(self) -> list[dict[str, Any]]:
        return [
            {
                "nombre": "read",
                "descripcion": (
                    "Lee un archivo Markdown del proyecto activo. "
                    "Solo puede acceder a archivos dentro del directorio del proyecto."
                ),
                "parametros": {
                    "ruta": {
                        "tipo": "string",
                        "descripcion": (
                            "Ruta relativa al proyecto, p. ej. "
                            "'arcos/acto_1/capitulos/01/texto_v001.md'."
                        ),
                    }
                },
            },
            {
                "nombre": "edit_staging",
                "descripcion": (
                    "Escribe o actualiza contenido en la zona de aislamiento (staging). "
                    "Nunca toca archivos definitivos del capítulo."
                ),
                "parametros": {
                    "task_id": {
                        "tipo": "string",
                        "descripcion": "Identificador del artefacto en staging.",
                    },
                    "contenido": {
                        "tipo": "string",
                        "descripcion": "Nuevo contenido Markdown del artefacto.",
                    },
                },
            },
            {
                "nombre": "audit",
                "descripcion": (
                    "Audita un capítulo: validación estructural + estado de versiones. "
                    "Devuelve JSON con 'valido' y 'estado'."
                ),
                "parametros": {
                    "proyecto": {"tipo": "string", "descripcion": "Slug del proyecto."},
                    "arco": {"tipo": "string", "descripcion": "Slug del arco."},
                    "capitulo": {"tipo": "string", "descripcion": "Slug del capítulo."},
                },
            },
            {
                "nombre": "plan",
                "descripcion": (
                    "Manipula el planificador de tareas. Acciones: 'agregar', "
                    "'aprobar', 'rechazar', 'limpiar'."
                ),
                "parametros": {
                    "accion": {
                        "tipo": "string",
                        "descripcion": "Una de: agregar, aprobar, rechazar, limpiar.",
                    },
                    "parametros": {
                        "tipo": "object",
                        "descripcion": "Parámetros específicos de la acción.",
                    },
                },
            },
            {
                "nombre": "search_lore",
                "descripcion": (
                    "Busca información relevante en el lore y documentos del proyecto "
                    "mediante recuperación semántica (RAG). Úsala para verificar "
                    "consistencia de nombres, reglas mágicas, cronología y hechos "
                    "canónicos antes de emitir un veredicto."
                ),
                "parametros": {
                    "consulta": {
                        "tipo": "string",
                        "descripcion": (
                            "Pregunta o tema sobre el que buscar contexto en el lore, "
                            "p. ej. 'reglas de la magia de sangre' o 'relación entre Vlad y María'."
                        ),
                    },
                    "top_k": {
                        "tipo": "integer",
                        "descripcion": (
                            "Número máximo de fragmentos relevantes a devolver (default 3)."
                        ),
                    },
                },
            },
            {
                "nombre": "compile_verify",
                "descripcion": (
                    "Verifica que la compilación EPUB no tenga errores de empaquetado."
                ),
                "parametros": {
                    "arco": {
                        "tipo": "string",
                        "descripcion": "Filtro opcional por slug del arco, p. ej. 'genesis'.",
                    },
                    "capitulo": {
                        "tipo": "string",
                        "descripcion": "Filtro opcional por slug del capítulo, p. ej. 'despertar'.",
                    },
                },
            },
        ]

    def obtener_esquema_herramientas_openai(self) -> list[dict[str, Any]]:
        """Devuelve las 4 palancas semánticas en formato Function Calling para OpenAI/Kimi."""
        return [
            {
                "type": "function",
                "function": {
                    "name": "read",
                    "description": (
                        "Lectura segura de archivos Markdown dentro del proyecto activo."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "ruta": {
                                "type": "string",
                                "description": "Ruta relativa del archivo a leer.",
                            }
                        },
                        "required": ["ruta"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "edit_staging",
                    "description": (
                        "Escribe o reescribe un borrador literario o análisis en la "
                        "zona de aislamiento (staging)."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "task_id": {
                                "type": "string",
                                "description": "ID de la tarea activa.",
                            },
                            "contenido": {
                                "type": "string",
                                "description": "Texto completo en formato Markdown.",
                            },
                        },
                        "required": ["task_id", "contenido"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "audit",
                    "description": (
                        "Invoca de forma asíncrona los validadores locales para "
                        "verificar consistencia y formato."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "proyecto": {"type": "string"},
                            "arco": {"type": "string"},
                            "capitulo": {"type": "string"},
                        },
                        "required": ["proyecto", "arco", "capitulo"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "plan",
                    "description": (
                        "Modifica y actualiza el estado de las subtareas en el "
                        "TodoList interactivo."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "accion": {
                                "type": "string",
                                "enum": ["agregar", "aprobar", "rechazar", "limpiar"],
                            },
                            "parametros": {"type": "object"},
                        },
                        "required": ["accion", "parametros"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "search_lore",
                    "description": (
                        "Recupera fragmentos relevantes del lore y documentos del proyecto "
                        "para verificar consistencia canónica."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "consulta": {
                                "type": "string",
                                "description": "Tema o pregunta sobre el lore a consultar.",
                            },
                            "top_k": {
                                "type": "integer",
                                "description": "Número de fragmentos a recuperar (default 3).",
                            },
                        },
                        "required": ["consulta"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "compile_verify",
                    "description": (
                        "Verifica que la compilación EPUB no tenga errores de empaquetado."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "arco": {
                                "type": "string",
                                "description": "Filtro por slug del arco.",
                            },
                            "capitulo": {
                                "type": "string",
                                "description": "Filtro por slug del capítulo.",
                            },
                        },
                        "required": [],
                    },
                },
            },
        ]

    def obtener_esquema_herramientas_anthropic(self) -> list[dict[str, Any]]:
        """Devuelve las 4 palancas semánticas en formato nativo de Anthropic."""
        return [
            {
                "name": "read",
                "description": "Lectura segura de archivos Markdown dentro del proyecto activo.",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "ruta": {
                            "type": "string",
                            "description": "Ruta relativa del archivo a leer.",
                        }
                    },
                    "required": ["ruta"],
                },
            },
            {
                "name": "edit_staging",
                "description": (
                    "Escribe o reescribe un borrador literario o análisis en la "
                    "zona de aislamiento (staging)."
                ),
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "task_id": {
                            "type": "string",
                            "description": "ID de la tarea activa.",
                        },
                        "contenido": {
                            "type": "string",
                            "description": "Texto completo en formato Markdown.",
                        },
                    },
                    "required": ["task_id", "contenido"],
                },
            },
            {
                "name": "audit",
                "description": (
                    "Invoca de forma asíncrona los validadores locales para "
                    "verificar consistencia y formato."
                ),
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "proyecto": {"type": "string"},
                        "arco": {"type": "string"},
                        "capitulo": {"type": "string"},
                    },
                    "required": ["proyecto", "arco", "capitulo"],
                },
            },
            {
                "name": "plan",
                "description": (
                    "Modifica y actualiza el estado de las subtareas en el TodoList interactivo."
                ),
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "accion": {
                            "type": "string",
                            "enum": ["agregar", "aprobar", "rechazar", "limpiar"],
                        },
                        "parametros": {"type": "object"},
                    },
                    "required": ["accion", "parametros"],
                },
            },
            {
                "name": "search_lore",
                "description": (
                    "Recupera fragmentos relevantes del lore y documentos del proyecto "
                    "para verificar consistencia canónica."
                ),
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "consulta": {
                            "type": "string",
                            "description": "Tema o pregunta sobre el lore a consultar.",
                        },
                        "top_k": {
                            "type": "integer",
                            "description": "Número de fragmentos a recuperar (default 3).",
                        },
                    },
                    "required": ["consulta"],
                },
            },
            {
                "name": "compile_verify",
                "description": (
                    "Verifica que la compilación EPUB no tenga errores de empaquetado."
                ),
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "arco": {
                            "type": "string",
                            "description": "Filtro por slug del arco.",
                        },
                        "capitulo": {
                            "type": "string",
                            "description": "Filtro por slug del capítulo.",
                        },
                    },
                },
            },
        ]

    def _coerce_valor(self, valor: Any, tipo: str) -> Any:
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

    def _coerce_argumentos(
        self, argumentos: dict[str, Any], parametros: dict[str, Any]
    ) -> dict[str, Any]:
        """Valida y coacciona los argumentos según el esquema de la herramienta."""
        coaccionados: dict[str, Any] = {}
        for nombre_param, meta in parametros.items():
            if nombre_param not in argumentos:
                continue
            tipo = meta.get("tipo", "string")
            try:
                coaccionados[nombre_param] = self._coerce_valor(
                    argumentos[nombre_param], tipo
                )
            except Exception as exc:
                raise ToolRegistryError(
                    f"Parámetro '{nombre_param}' debe ser de tipo {tipo}: {exc}"
                ) from exc
        return coaccionados

    async def execute(self, nombre: str, argumentos: dict[str, Any]) -> dict[str, Any]:
        """Ejecuta una herramienta validada y devuelve un resultado estructurado."""
        nombres_permitidos = {h["nombre"] for h in self.schema()}
        if nombre not in nombres_permitidos:
            return {"ok": False, "error": f"Herramienta desconocida: '{nombre}'."}

        try:
            esquema = next(h for h in self.schema() if h["nombre"] == nombre)
            parametros = esquema.get("parametros", {})
            argumentos = {**argumentos, **self._coerce_argumentos(argumentos, parametros)}

            if nombre == "read":
                return {"ok": True, "resultado": self._tool_read(argumentos.get("ruta", ""))}
            if nombre == "edit_staging":
                return {
                    "ok": True,
                    "resultado": self._tool_edit_staging(
                        argumentos.get("task_id", ""),
                        argumentos.get("contenido", ""),
                    ),
                }
            if nombre == "audit":
                return {
                    "ok": True,
                    "resultado": await self._tool_audit(
                        argumentos.get("proyecto", ""),
                        argumentos.get("arco", ""),
                        argumentos.get("capitulo", ""),
                    ),
                }
            if nombre == "plan":
                return {
                    "ok": True,
                    "resultado": self._tool_plan(
                        argumentos.get("accion", ""),
                        argumentos.get("parametros", {}),
                    ),
                }
            if nombre == "search_lore":
                return {
                    "ok": True,
                    "resultado": await self._tool_search_lore(
                        argumentos.get("consulta", ""),
                        argumentos.get("top_k", 3),
                    ),
                }
            if nombre == "compile_verify":
                return {
                    "ok": True,
                    "resultado": await self._tool_compile_verify(
                        argumentos.get("arco"),
                        argumentos.get("capitulo"),
                    ),
                }
        except ToolRegistryError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception as exc:  # pragma: no cover - protección de última línea
            return {"ok": False, "error": f"Error inesperado en '{nombre}': {exc}"}

        return {"ok": False, "error": f"Herramienta no implementada: '{nombre}'."}

    def _resolver_ruta_lectura(self, ruta_raw: str) -> Path:
        """Resuelve y valida una ruta de lectura dentro del proyecto activo."""
        if not ruta_raw:
            raise ToolSecurityError("La ruta está vacía.")

        ruta = Path(ruta_raw)
        if ruta.is_absolute():
            ruta_resuelta = ruta.resolve()
        else:
            ruta_resuelta = (self._ruta_proyecto / ruta).resolve()

        # Path traversal: debe estar dentro del proyecto.
        try:
            ruta_resuelta.relative_to(self._ruta_proyecto.resolve())
        except ValueError as exc:
            raise ToolSecurityError(
                f"Acceso denegado: '{ruta_raw}' queda fuera del proyecto."
            ) from exc

        # Extensiones peligrosas.
        for sufijo in self.PROHIBITED_SUFFIXES:
            if ruta_resuelta.name.lower().endswith(sufijo):
                raise ToolSecurityError(f"Tipo de archivo prohibido: '{ruta_raw}'.")

        return ruta_resuelta

    def _tool_read(self, ruta_raw: str) -> str:
        """Lee un archivo del proyecto activo con límites de seguridad."""
        ruta = self._resolver_ruta_lectura(ruta_raw)
        if not ruta.exists():
            return f"Error: el archivo no existe: {ruta_raw}"
        if not ruta.is_file():
            return f"Error: la ruta no es un archivo: {ruta_raw}"

        try:
            contenido = ruta.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            return "Error: no se pudo decodificar el archivo como texto."

        if len(contenido.encode("utf-8")) > self.MAX_READ_BYTES:
            truncado = contenido.encode("utf-8")[: self.MAX_READ_BYTES].decode(
                "utf-8", errors="ignore"
            )
            return truncado + "\n\n[truncado por límite de seguridad]"
        return contenido

    def _tool_edit_staging(self, task_id: str, contenido: str) -> str:
        """Escribe contenido en un artefacto existente de staging."""
        if not task_id:
            raise ToolRegistryError("El parámetro 'task_id' es obligatorio.")
        if len(contenido.encode("utf-8")) > self.MAX_STAGING_BYTES:
            raise ToolRegistryError("El contenido excede el tamaño máximo permitido.")

        try:
            artifact = self.artifact_service.cargar(task_id)
        except Exception as exc:
            raise ToolRegistryError(f"No se encontró el artefacto '{task_id}': {exc}") from exc

        ruta_texto = artifact.ruta_staging / "texto.md"
        staging_esperado = paths_mod.ruta_staging(self.proyecto)
        try:
            ruta_texto.relative_to(staging_esperado)
        except ValueError as exc:
            raise ToolSecurityError(
                f"La ruta de staging '{ruta_texto}' no está dentro de '{staging_esperado}'."
            ) from exc

        ruta_texto.write_text(contenido, encoding="utf-8")
        return f"Artefacto '{task_id}' actualizado en staging ({len(contenido)} caracteres)."

    async def _tool_audit(self, proyecto: str, arco: str, capitulo: str) -> dict[str, Any]:
        """Audita un capítulo y devuelve un dict estructurado."""
        if not all([proyecto, arco, capitulo]):
            raise ToolRegistryError("Los parámetros proyecto, arco y capitulo son obligatorios.")

        def _validar() -> bool:
            return ValidadorMorgenstern().validar_capitulo(proyecto, arco, capitulo)

        def _estado() -> dict[str, Any]:
            ruta_cap = paths_mod.ruta_capitulo(proyecto, arco, capitulo)
            ruta_checkpoints = paths_mod.ruta_checkpoints(proyecto)
            checkpoint = ruta_checkpoints / f"{arco}_{capitulo}.json"
            data: dict[str, Any] = {
                "existe": ruta_cap.exists(),
                "versiones": [],
                "checkpoint": None,
            }
            if ruta_cap.exists():
                versiones = sorted(ruta_cap.glob("texto_v*.md"), reverse=True)
                data["versiones"] = [v.name for v in versiones]
            if checkpoint.exists():
                try:
                    data["checkpoint"] = json.loads(checkpoint.read_text(encoding="utf-8"))
                except Exception as exc:
                    data["checkpoint_error"] = str(exc)
            return data

        # Ejecuta validación y estado en un thread para no bloquear el loop.
        valido = await asyncio.to_thread(_validar)
        estado = await asyncio.to_thread(_estado)
        return {"valido": valido, "estado": estado}

    async def _tool_search_lore(self, consulta: str, top_k: int) -> list[dict[str, Any]]:
        """Recupera fragmentos relevantes del lore usando TF-IDF + embeddings."""
        if not consulta:
            raise ToolRegistryError("El parámetro 'consulta' es obligatorio.")
        from herramientas.services.context_retriever import ContextRetriever

        recuperador = ContextRetriever(self.proyecto)
        resultados = await recuperador.recuperar(consulta, top_k=top_k)
        return [
            {
                "ruta": r.ruta,
                "titulo": r.titulo,
                "score": r.score,
                "fragmento": r.fragmento[:300],
            }
            for r in resultados
        ]

    def _tool_plan(self, accion: str, parametros: dict[str, Any]) -> str:
        """Manipula el registro de tareas según la acción solicitada."""
        accion = accion.lower()
        if accion == "agregar":
            tarea = self.task_registry.agregar(
                proyecto=parametros.get("proyecto", self.proyecto),
                arco=parametros.get("arco", ""),
                capitulo=parametros.get("capitulo", ""),
                modo=parametros.get("modo", "escritura"),
                descripcion=parametros.get("descripcion", ""),
            )
            return f"Tarea agregada: {tarea.id}"
        if accion == "aprobar":
            task_id = parametros.get("task_id", "")
            self.task_registry.aprobar(task_id)
            return f"Tarea aprobada: {task_id}"
        if accion == "rechazar":
            task_id = parametros.get("task_id", "")
            self.task_registry.rechazar(task_id)
            return f"Tarea rechazada: {task_id}"
        if accion == "limpiar":
            self.task_registry.limpiar()
            return "Registro de tareas limpiado."

        raise ToolRegistryError(f"Acción de plan desconocida: '{accion}'.")

    async def _tool_compile_verify(
        self, arco: str | None = None, capitulo: str | None = None
    ) -> dict[str, Any]:
        """Intenta compilar la obra o un capítulo a un archivo temporal para verificar errores."""
        from herramientas.compilador import CompiladorEPUB

        def _compilar_en_hilo(out_file: Path) -> None:
            compilador = CompiladorEPUB(
                proyecto=self.proyecto,
                titulo=self.proyecto,
                autor="MORGENSTERN",
                arco=arco,
                capitulo=capitulo,
            )
            compilador.compilar(out_file)

        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                out_path = Path(tmpdir) / "verify.epub"
                await asyncio.to_thread(_compilar_en_hilo, out_path)
            return {"valido": True, "mensaje": "Compilación completada correctamente sin errores."}
        except Exception as exc:
            return {"valido": False, "error": f"Fallo al compilar: {exc}"}

    def renderizar_esquema(self) -> str:
        """Renderiza el esquema de herramientas como texto para prompts."""
        lineas = ["Herramientas disponibles (usa exactamente TOOL:{...} para invocar):"]
        for h in self.schema():
            lineas.append(f"- {h['nombre']}: {h['descripcion']}")
            for param, meta in h["parametros"].items():
                lineas.append(f"    * {param} ({meta['tipo']}): {meta['descripcion']}")
        lineas.append("")
        lineas.append("Formato de llamada:")
        lineas.append('TOOL:{"nombre": "read", "argumentos": {"ruta": "..."}}')
        lineas.append("Si no necesitas herramientas, responde directamente al usuario.")
        return "\n".join(lineas)
