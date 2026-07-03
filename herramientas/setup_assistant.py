"""Utilidades compartidas para el asistente de configuración de MORGENSTERN."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ProveedorLLM:
    """Metadatos de un proveedor de LLM soportado."""

    id: str
    nombre: str
    env_key: str
    base_url_env: str
    modelo_default: str
    recomendado: bool = False


PROVEEDORES_LLM: list[ProveedorLLM] = [
    ProveedorLLM(
        "kimi",
        "Kimi (Moonshot AI)",
        "KIMI_API_KEY",
        "KIMI_BASE_URL",
        "kimi-k1-256k",
        recomendado=True,
    ),
    ProveedorLLM(
        "openai",
        "OpenAI",
        "OPENAI_API_KEY",
        "OPENAI_BASE_URL",
        "gpt-4o",
    ),
    ProveedorLLM(
        "anthropic",
        "Anthropic Claude",
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_BASE_URL",
        "claude-3-5-sonnet-20241022",
    ),
    ProveedorLLM(
        "gemini",
        "Google Gemini",
        "GEMINI_API_KEY",
        "GEMINI_BASE_URL",
        "gemini-1.5-flash",
    ),
    ProveedorLLM(
        "openrouter",
        "OpenRouter",
        "OPENROUTER_API_KEY",
        "OPENROUTER_BASE_URL",
        "anthropic/claude-3.5-sonnet",
    ),
    ProveedorLLM(
        "deepseek",
        "DeepSeek",
        "DEEPSEEK_API_KEY",
        "DEEPSEEK_BASE_URL",
        "deepseek-chat",
    ),
    ProveedorLLM(
        "mock",
        "Mock (Simulado para pruebas locales)",
        "",
        "",
        "mock",
    ),
]


@dataclass(frozen=True)
class ProveedorNotificacion:
    """Metadatos de un backend de notificaciones soportado."""

    id: str
    nombre: str
    necesita_url: bool = False
    necesita_token: bool = False
    necesita_chat_id: bool = False


PROVEEDORES_NOTIFICACION: list[ProveedorNotificacion] = [
    ProveedorNotificacion("noop", "No"),
    ProveedorNotificacion("discord", "Discord Webhook", necesita_url=True),
    ProveedorNotificacion("slack", "Slack Webhook", necesita_url=True),
    ProveedorNotificacion("telegram", "Telegram Bot", necesita_token=True, necesita_chat_id=True),
]


def proveedor_por_id(proveedor_id: str) -> ProveedorLLM | None:
    """Devuelve los metadatos de un proveedor de LLM por su id."""
    proveedor_id = proveedor_id.lower()
    for p in PROVEEDORES_LLM:
        if p.id == proveedor_id:
            return p
    return None


def proveedor_notificacion_por_id(proveedor_id: str) -> ProveedorNotificacion | None:
    """Devuelve los metadatos de un proveedor de notificaciones por su id."""
    proveedor_id = proveedor_id.lower()
    for p in PROVEEDORES_NOTIFICACION:
        if p.id == proveedor_id:
            return p
    return None


def es_configuracion_minima_valida() -> bool:
    """Devuelve True si existe .env y tiene un proveedor de LLM configurado."""
    env_path = Path(".env")
    if not env_path.exists():
        return False
    proveedor = os.getenv("LLM_PROVIDER", "").strip().lower()
    return proveedor in {p.id for p in PROVEEDORES_LLM if p.id != "mock"} or proveedor == "mock"


def leer_env(path: Path) -> dict[str, str]:
    """Lee un archivo .env y devuelve un dict clave-valor (sin comentarios)."""
    valores: dict[str, str] = {}
    if not path.exists():
        return valores
    for linea in path.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#"):
            continue
        if "=" in linea:
            clave, valor = linea.split("=", 1)
            valores[clave.strip()] = valor.strip()
    return valores


def escribir_env(
    path: Path,
    valores: dict[str, str],
    template_path: Path | None = None,
) -> None:
    """Escribe un archivo .env fusionando valores nuevos con una plantilla existente.

    Si `template_path` existe, se usa como base conservando comentarios y orden.
    Las claves presentes en `valores` se actualizan; el resto se mantiene.
    """
    path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)

    if template_path is None:
        template_path = Path(".env.example")

    texto_base = template_path.read_text(encoding="utf-8") if template_path.exists() else ""

    lineas_salida: list[str] = []
    claves_vistas: set[str] = set()

    if texto_base:
        for linea in texto_base.splitlines():
            if linea.strip().startswith("#") or "=" not in linea:
                lineas_salida.append(linea)
                continue
            clave, _ = linea.split("=", 1)
            clave = clave.strip()
            if clave in valores:
                lineas_salida.append(f"{clave}={valores[clave]}")
                claves_vistas.add(clave)
            else:
                lineas_salida.append(linea)

    # Añadir claves nuevas que no estaban en la plantilla.
    claves_restantes = [k for k in valores if k not in claves_vistas]
    if claves_restantes:
        if lineas_salida and lineas_salida[-1].strip():
            lineas_salida.append("")
        lineas_salida.append("# Valores añadidos por el asistente de configuración")
        for clave in claves_restantes:
            lineas_salida.append(f"{clave}={valores[clave]}")

    # Asegurar que el archivo termina con una línea en blanco.
    if lineas_salida and lineas_salida[-1].strip():
        lineas_salida.append("")

    path.write_text("\n".join(lineas_salida), encoding="utf-8")


def construir_valores_env(
    proveedor: ProveedorLLM,
    api_key: str,
    *,
    root_dir: Path | None = None,
    multi_agent_audit: bool = False,
    notification_provider: str = "noop",
    notification_url: str = "",
    notification_token: str = "",
    notification_chat_id: str = "",
) -> dict[str, str]:
    """Construye el dict de variables de entorno a partir de las respuestas del usuario."""
    root = root_dir or Path.cwd()
    valores: dict[str, str] = {
        "MORGENSTERN_ROOT": str(root),
        "LLM_PROVIDER": proveedor.id,
        "LLM_MODEL": proveedor.modelo_default,
        "MORGENSTERN_USE_MULTI_AGENT_AUDIT": "true" if multi_agent_audit else "false",
        "MORGENSTERN_NOTIFY_PROVIDER": notification_provider,
        "MORGENSTERN_NOTIFY_URL": notification_url,
        "MORGENSTERN_NOTIFY_TOKEN": notification_token,
        "MORGENSTERN_NOTIFY_CHAT_ID": notification_chat_id,
    }

    if proveedor.env_key:
        valores[proveedor.env_key] = api_key
    if proveedor.base_url_env:
        valores[proveedor.base_url_env] = os.getenv(
            proveedor.base_url_env,
            _default_base_url(proveedor.id),
        )

    # Valores por defecto para rutas de FFmpeg si están en PATH.
    ffmpeg = _buscar_binario("ffmpeg")
    ffprobe = _buscar_binario("ffprobe")
    if ffmpeg:
        valores["FFMPEG_PATH"] = ffmpeg
    if ffprobe:
        valores["FFPROBE_PATH"] = ffprobe

    return valores


def _default_base_url(proveedor_id: str) -> str:
    defaults = {
        "kimi": "https://api.moonshot.cn/v1",
        "openai": "https://api.openai.com/v1",
        "anthropic": "https://api.anthropic.com",
        "gemini": "",
    }
    return defaults.get(proveedor_id, "")


def _buscar_binario(nombre: str) -> str:
    """Devuelve la ruta absoluta de un binario si está en PATH."""
    import shutil

    ruta = shutil.which(nombre)
    return ruta if ruta else ""


def prompt_opciones(
    mensaje: str,
    opciones: list[Any],
    *,
    mostrar_recomendado: bool = True,
) -> Any:
    """Muestra opciones numeradas y devuelve la elegida."""
    print(f"\n{mensaje}")
    for idx, opcion in enumerate(opciones, 1):
        etiqueta = _etiqueta_opcion(opcion)
        marca = ""
        if mostrar_recomendado and getattr(opcion, "recomendado", False):
            marca = " [Recomendado]"
        print(f"  {idx}. {etiqueta}{marca}")
    while True:
        try:
            eleccion = int(input("Selecciona una opción: ").strip())
            if 1 <= eleccion <= len(opciones):
                return opciones[eleccion - 1]
        except ValueError:
            pass
        print("Opción no válida. Inténtalo de nuevo.")


def prompt_sn(mensaje: str, default: bool = False) -> bool:
    """Pregunta s/N y devuelve booleano."""
    sufijo = "s/N" if not default else "S/n"
    respuesta = input(f"{mensaje} ({sufijo}): ").strip().lower()
    if not respuesta:
        return default
    return respuesta in {"s", "si", "sí", "y", "yes"}


def _etiqueta_opcion(opcion: Any) -> str:
    if hasattr(opcion, "nombre"):
        return str(opcion.nombre)
    return str(opcion)


def configuracion_interactiva(
    env_path: Path | None = None,
    root_dir: Path | None = None,
) -> dict[str, str]:
    """Ejecuta el asistente interactivo y devuelve el dict de valores a escribir."""
    if env_path is None:
        env_path = Path(".env")

    print("=== ASISTENTE DE CONFIGURACION MORGENSTERN ===")

    proveedor: ProveedorLLM = prompt_opciones(
        "Selecciona tu proveedor principal de LLM:",
        PROVEEDORES_LLM,
    )

    api_key = ""
    if proveedor.env_key:
        import getpass

        api_key = getpass.getpass(f"Introduce tu API Key para {proveedor.nombre}: ").strip()

    multi_agent = prompt_sn("¿Deseas activar el panel de auditoria multi-agente en autopilot?")

    notif: ProveedorNotificacion = prompt_opciones(
        "¿Deseas configurar notificaciones de freno de emergencia?",
        PROVEEDORES_NOTIFICACION,
    )

    url = ""
    token = ""
    chat_id = ""
    if notif.necesita_url:
        url = input("Introduce la URL del webhook: ").strip()
    if notif.necesita_token:
        token = input("Introduce el token del bot: ").strip()
    if notif.necesita_chat_id:
        chat_id = input("Introduce el chat ID: ").strip()

    valores = construir_valores_env(
        proveedor=proveedor,
        api_key=api_key,
        root_dir=root_dir,
        multi_agent_audit=multi_agent,
        notification_provider=notif.id,
        notification_url=url,
        notification_token=token,
        notification_chat_id=chat_id,
    )

    # Fusionar con valores existentes para no perder configuración previa.
    valores_existentes = leer_env(env_path)
    valores_finales = {**valores_existentes, **valores}

    escribir_env(env_path, valores_finales)
    return valores_finales


def aplicar_a_entorno(valores: dict[str, str]) -> None:
    """Aplica un dict de valores a os.environ para recarga en caliente."""
    for clave, valor in valores.items():
        os.environ[clave] = valor
