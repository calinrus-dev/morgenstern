"""Registro de herramientas globales para el modo sin proyecto del CLI conversacional."""

from __future__ import annotations

from typing import Any

from herramientas import paths as paths_mod
from herramientas.services.application_service import ApplicationService
from herramientas.services.models import HumanConfirmationRequiredError
from herramientas.services.structure_service import StructureService
from herramientas.services.work_schema import WORK_SCHEMAS

# Modelos conocidos por proveedor para sugerencias del comando /model.
# Se mantienen como referencia; el usuario puede indicar cualquier modelo soportado.
PROVEEDORES_SOPORTADOS: list[str] = [
    "kimi",
    "openai",
    "anthropic",
    "gemini",
    "deepseek",
    "grok",
    "openrouter",
    "ollama",
    "vllm",
    "mock",
]

MODELOS_POR_PROVEEDOR: dict[str, list[str]] = {
    "kimi": ["kimi-k2-0711-preview", "moonshot-v1-128k", "moonshot-v1-32k"],
    "openai": ["gpt-4o", "gpt-4o-mini", "gpt-4-turbo", "o3-mini"],
    "anthropic": [
        "claude-3-5-sonnet-20241022",
        "claude-3-opus-20240229",
        "claude-3-haiku-20240307",
    ],
    "gemini": ["gemini-1.5-pro-latest", "gemini-1.5-flash-latest"],
    "deepseek": ["deepseek-chat", "deepseek-reasoner"],
    "grok": ["grok-2-latest", "grok-2-vision-latest"],
    "openrouter": ["openrouter/auto", "anthropic/claude-3.5-sonnet"],
    "ollama": ["llama3.1", "qwen2.5", "mistral"],
    "vllm": ["default"],
    "mock": ["mock"],
}


def _esquema_herramienta(nombre: str) -> dict[str, Any] | None:
    for h in _schema_global():
        if h["nombre"] == nombre:
            return h
    return None


def _validar_argumentos(
    argumentos: dict[str, Any], esquema: dict[str, Any]
) -> dict[str, Any] | None:
    for requerido in esquema.get("required", []):
        if requerido not in argumentos or argumentos[requerido] is None:
            return {"ok": False, "error": f"Falta parámetro obligatorio: {requerido}"}
    return None


def _coerce_valor(valor: Any, tipo: str) -> Any:
    if tipo == "integer":
        return int(valor) if valor is not None else 0
    if tipo == "boolean":
        return bool(valor)
    if tipo == "array" and isinstance(valor, str):
        return [valor]
    return valor


def _coerce_argumentos(
    argumentos: dict[str, Any], parametros: dict[str, Any]
) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for param, meta in parametros.items():
        if param in argumentos:
            result[param] = _coerce_valor(argumentos[param], meta.get("tipo", "string"))
    return result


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


def _schema_global() -> list[dict[str, Any]]:
    return [
        {
            "nombre": "list_projects",
            "descripcion": "Lista los proyectos existentes en /proyectos/.",
            "parametros": {},
            "required": [],
        },
        {
            "nombre": "init_project",
            "descripcion": (
                "Crea un nuevo proyecto/IP desde cero. Requiere confirmación humana."
            ),
            "parametros": {
                "slug": {
                    "tipo": "string",
                    "descripcion": "Slug identificador del proyecto, p. ej. 'mi_obra'.",
                },
                "nombre": {
                    "tipo": "string",
                    "descripcion": "Título legible de la obra (opcional).",
                },
                "tipo_obra": {
                    "tipo": "string",
                    "descripcion": (
                        "Tipo de obra: novela, saga, manual_tecnico, ensayo, "
                        "divulgacion, libro_psicologia, libro_economia (default: novela)."
                    ),
                },
                "esquema": {
                    "tipo": "string",
                    "descripcion": "Slug del esquema; si no se indica, se usa tipo_obra.",
                },
                "genero": {"tipo": "string", "descripcion": "Género (default: fantasia)."},
                "subgenero": {"tipo": "string", "descripcion": "Subgénero opcional."},
                "tono": {"tipo": "string", "descripcion": "Tono (default: oscuro)."},
                "estilo": {
                    "tipo": "string",
                    "descripcion": "Estilo narrativo (default: tercera_persona_cercana).",
                },
                "pov": {"tipo": "string", "descripcion": "POV (default: tercera_persona)."},
                "voz": {"tipo": "string", "descripcion": "Voz; si no se indica, estilo."},
                "narrador": {
                    "tipo": "string",
                    "descripcion": "Narrador; si no se indica, pov.",
                },
                "publico": {
                    "tipo": "string",
                    "descripcion": "Público objetivo (default: adulto_joven).",
                },
                "longitud": {
                    "tipo": "string",
                    "descripcion": "Longitud (default: novela_estandar).",
                },
                "objetivo": {"tipo": "string", "descripcion": "Objetivo del libro."},
            },
            "required": ["slug"],
        },
        {
            "nombre": "open_project",
            "descripcion": (
                "Activa un proyecto existente para trabajar en él. "
                "Después de abrirlo, puedes usar las herramientas del proyecto."
            ),
            "parametros": {
                "slug": {
                    "tipo": "string",
                    "descripcion": "Slug del proyecto a abrir.",
                },
            },
            "required": ["slug"],
        },
        {
            "nombre": "list_schemas",
            "descripcion": "Lista los esquemas estructurales disponibles.",
            "parametros": {},
            "required": [],
        },
        {
            "nombre": "list_models",
            "descripcion": (
                "Lista modelos conocidos para un proveedor. "
                "Si no se indica proveedor, lista todos."
            ),
            "parametros": {
                "provider": {
                    "tipo": "string",
                    "descripcion": "Proveedor LLM (opcional).",
                },
            },
            "required": [],
        },
        {
            "nombre": "set_model",
            "descripcion": "Cambia el proveedor y/o modelo LLM activo de la sesión.",
            "parametros": {
                "provider": {
                    "tipo": "string",
                    "descripcion": "Proveedor LLM, p. ej. 'kimi', 'openai', 'anthropic'.",
                },
                "model": {
                    "tipo": "string",
                    "descripcion": "Nombre del modelo (opcional).",
                },
            },
            "required": ["provider"],
        },
    ]


class GlobalToolRegistry:
    """Palancas semánticas disponibles cuando no hay proyecto activo."""

    def __init__(self, session: Any) -> None:
        """Args:
            session: ConversationalSession (se recibe como Any para evitar import circular).
        """
        self.session = session

    def schema(self) -> list[dict[str, Any]]:
        """Esquema de herramientas globales."""
        return _schema_global()

    def renderizar_esquema(self) -> str:
        """Renderiza el esquema como texto para prompts."""
        lineas = [
            "Herramientas globales disponibles (modo sin proyecto):",
            "Usa exactamente TOOL:{\"nombre\": \"...\", \"argumentos\": {...}}",
        ]
        for h in self.schema():
            lineas.append(f"- {h['nombre']}: {h['descripcion']}")
            for param, meta in h["parametros"].items():
                lineas.append(f"    * {param} ({meta['tipo']}): {meta['descripcion']}")
        return "\n".join(lineas)

    def obtener_esquema_herramientas_openai(self) -> list[dict[str, Any]]:
        """Esquema global en formato Function Calling OpenAI/Kimi."""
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
            for h in _schema_global()
        ]

    def obtener_esquema_herramientas_anthropic(self) -> list[dict[str, Any]]:
        """Esquema global en formato nativo Anthropic."""
        resultado: list[dict[str, Any]] = []
        for h in _schema_global():
            item: dict[str, Any] = {
                "name": h["nombre"],
                "description": h["descripcion"],
                "input_schema": {
                    "type": "object",
                    "properties": _propiedades_openai(h.get("parametros", {})),
                },
            }
            requeridos = list(h.get("required", []))
            if requeridos:
                item["input_schema"]["required"] = requeridos
            resultado.append(item)
        return resultado

    async def execute(self, nombre: str, argumentos: dict[str, Any]) -> dict[str, Any]:
        """Ejecuta una herramienta global y devuelve un resultado estructurado."""
        esquema = _esquema_herramienta(nombre)
        if esquema is None:
            return {"ok": False, "error": f"Herramienta global desconocida: '{nombre}'."}

        error = _validar_argumentos(argumentos, esquema)
        if error:
            return error

        argumentos = {
            **argumentos,
            **_coerce_argumentos(argumentos, esquema.get("parametros", {})),
        }

        try:
            resultado = await getattr(self, f"_tool_{nombre}")(**argumentos)
            return {"ok": True, "resultado": resultado}
        except HumanConfirmationRequiredError:
            raise
        except Exception as exc:  # pragma: no cover
            return {"ok": False, "error": f"Error en '{nombre}': {exc}"}

    def _tool_list_projects(self) -> str:
        proyectos = [p.name for p in ApplicationService.listar_proyectos()]
        if not proyectos:
            return "No hay proyectos creados todavía."
        return "Proyectos disponibles:\n" + "\n".join(f"- {p}" for p in proyectos)

    async def _tool_init_project(
        self,
        slug: str,
        nombre: str | None = None,
        tipo_obra: str = "novela",
        esquema: str | None = None,
        genero: str = "fantasia",
        subgenero: str = "",
        tono: str = "oscuro",
        estilo: str = "tercera_persona_cercana",
        pov: str = "tercera_persona",
        voz: str = "",
        narrador: str = "",
        publico: str = "adulto_joven",
        longitud: str = "novela_estandar",
        objetivo: str = "",
    ) -> str:
        structure = StructureService()
        preview = structure.preview_init_project(
            slug=slug,
            nombre=nombre,
            genero=genero,
            subgenero=subgenero,
            tono=tono,
            estilo=estilo,
            pov=pov,
            voz=voz,
            narrador=narrador,
            publico=publico,
            longitud=longitud,
            tipo_obra=tipo_obra,
            esquema=esquema,
            objetivo=objetivo,
        )
        raise HumanConfirmationRequiredError(
            tool_name="init_project",
            task_id=slug,
            preview=preview,
            arguments={
                "slug": slug,
                "nombre": nombre,
                "tipo_obra": tipo_obra,
                "esquema": esquema,
                "genero": genero,
                "subgenero": subgenero,
                "tono": tono,
                "estilo": estilo,
                "pov": pov,
                "voz": voz,
                "narrador": narrador,
                "publico": publico,
                "longitud": longitud,
                "objetivo": objetivo,
            },
        )

    def _tool_open_project(self, slug: str) -> str:
        ruta = paths_mod.ruta_proyecto(slug)
        if not ruta.exists():
            return f"El proyecto '{slug}' no existe. Usa `list_projects` para ver los disponibles."
        self.session.set_active_project(slug)
        return f"Proyecto activo cambiado a '{slug}'."

    def _tool_list_schemas(self) -> str:
        lineas = ["Esquemas estructurales disponibles:"]
        for slug, schema in WORK_SCHEMAS.items():
            lineas.append(f"- `{slug}`: {schema.etiqueta} — {schema.descripcion}")
        return "\n".join(lineas)

    def _tool_list_models(self, provider: str | None = None) -> str:
        if provider:
            proveedor = provider.lower()
            modelos = MODELOS_POR_PROVEEDOR.get(proveedor, [])
            if not modelos:
                return (
                    f"No tengo modelos de referencia para '{provider}'. "
                    "Puedes indicar cualquier modelo soportado."
                )
            return f"Modelos conocidos para `{proveedor}`:\n" + "\n".join(
                f"- {m}" for m in modelos
            )

        lineas = ["Proveedores y modelos de referencia:"]
        for prov, modelos in MODELOS_POR_PROVEEDOR.items():
            lineas.append(f"- `{prov}`: {', '.join(modelos)}")
        return "\n".join(lineas)

    def _tool_set_model(self, provider: str, model: str | None = None) -> str:
        self.session.change_llm(provider, model)
        llm = self.session.llm_client
        prov = getattr(llm, "proveedor", provider)
        mod = getattr(llm, "model", model or "default")
        return f"Modelo cambiado a: {prov} / {mod}"
