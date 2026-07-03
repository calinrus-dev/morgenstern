"""Diagnóstico de dependencias externas y credenciales de MORGENSTERN."""

from __future__ import annotations

import os
import shutil
import sqlite3
import subprocess
from dataclasses import dataclass
from pathlib import Path

import httpx
from rich.console import Console
from rich.table import Table

from herramientas.api_client import _local_fallback_habilitado

try:
    import sqlite_vec

    SQLITE_VEC_AVAILABLE = True
except ImportError:  # pragma: no cover - entorno sin sqlite-vec
    sqlite_vec = None
    SQLITE_VEC_AVAILABLE = False


@dataclass
class CheckResult:
    """Resultado de un check individual del diagnostico."""

    componente: str
    estado: str  # OK | FAIL | SKIP | WARN
    mensaje: str


async def ejecutar_diagnostico() -> tuple[list[CheckResult], bool]:
    """Ejecuta todos los checks y devuelve resultados + flag de exito."""
    resultados: list[CheckResult] = []

    resultados.append(_check_sqlite_vec())
    resultados.extend(_check_ffmpeg_ffprobe())
    resultados.append(check_canon())
    resultados.extend(await _check_proveedores_api())

    exito = all(r.estado in {"OK", "SKIP"} for r in resultados)
    return resultados, exito


def _check_sqlite_vec() -> CheckResult:
    """Valida que sqlite-vec se pueda cargar en una base temporal."""
    if not SQLITE_VEC_AVAILABLE:
        return CheckResult(
            "sqlite-vec",
            "FAIL",
            "sqlite-vec no esta instalado. Prueba: pip install sqlite-vec",
        )
    try:
        conn = sqlite3.connect(":memory:")
        conn.enable_load_extension(True)
        sqlite_vec.load(conn)
        conn.enable_load_extension(False)
        conn.execute("CREATE VIRTUAL TABLE vec_test USING vec0(embedding float[4])")
        vector = sqlite_vec.serialize_float32([0.1, 0.2, 0.3, 0.4])
        conn.execute("INSERT INTO vec_test(rowid, embedding) VALUES (1, ?)", (vector,))
        conn.close()
        return CheckResult("sqlite-vec", "OK", "Extension cargada correctamente en memoria.")
    except Exception as exc:  # pragma: no cover - depende del entorno
        return CheckResult("sqlite-vec", "FAIL", f"No se pudo cargar sqlite-vec: {exc}")


def _check_ffmpeg_ffprobe() -> list[CheckResult]:
    """Valida la presencia y funcionamiento de ffmpeg y ffprobe."""
    resultados: list[CheckResult] = []
    for nombre, env_var in (("ffmpeg", "FFMPEG_PATH"), ("ffprobe", "FFPROBE_PATH")):
        ruta_env = os.getenv(env_var, "").strip()
        ruta = ruta_env or shutil.which(nombre)
        if not ruta:
            resultados.append(
                CheckResult(
                    nombre,
                    "FAIL",
                    f"No se encontro {nombre}. Configura {env_var} o anadelo al PATH.",
                )
            )
            continue
        try:
            salida = subprocess.check_output(
                [ruta, "-version"],
                stderr=subprocess.STDOUT,
                text=True,
            )
            primera_linea = salida.splitlines()[0].strip() if salida else "version desconocida"
            resultados.append(
                CheckResult(
                    nombre,
                    "OK",
                    f"{ruta} -> {primera_linea}",
                )
            )
        except Exception as exc:  # pragma: no cover - depende del entorno
            resultados.append(
                CheckResult(
                    nombre,
                    "FAIL",
                    f"{ruta} no responde: {exc}",
                )
            )
    return resultados


async def _check_proveedores_api() -> list[CheckResult]:
    """Realiza pings de bajo coste a los proveedores configurados."""
    resultados: list[CheckResult] = []

    checks = [
        ("kimi", "KIMI_API_KEY", "KIMI_BASE_URL", _ping_openai_compatible),
        ("openai", "OPENAI_API_KEY", "OPENAI_BASE_URL", _ping_openai_compatible),
        ("anthropic", "ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL", _ping_anthropic),
        ("gemini", "GEMINI_API_KEY", "GEMINI_BASE_URL", _ping_gemini),
        ("openrouter", "OPENROUTER_API_KEY", "OPENROUTER_BASE_URL", _ping_openai_compatible),
        ("deepseek", "DEEPSEEK_API_KEY", "DEEPSEEK_BASE_URL", _ping_openai_compatible),
        ("grok", "GROK_API_KEY", "GROK_BASE_URL", _ping_openai_compatible),
    ]

    fallback = (os.getenv("LLM_FALLBACK_PROVIDER") or "").lower()
    if _local_fallback_habilitado():
        if fallback == "ollama":
            checks.append(("ollama", "", "OLLAMA_BASE_URL", _ping_ollama))
        elif fallback == "vllm":
            checks.append(("vllm", "", "VLLM_BASE_URL", _ping_openai_compatible))
    elif fallback:
        resultados.append(
            CheckResult(
                "api:local-fallback",
                "SKIP",
                "Fallback local configurado pero desactivado (LLM_LOCAL_FALLBACK_ENABLED != true).",
            )
        )

    for nombre, key_var, url_var, ping in checks:
        api_key = os.getenv(key_var, "").strip() if key_var else ""
        if nombre == "grok" and not api_key:
            api_key = os.getenv("XAI_API_KEY", "").strip()
        base_url = os.getenv(url_var, "").strip() if url_var else ""

        if not base_url:
            if nombre == "kimi":
                base_url = "https://api.kimi.com/coding/v1" if api_key.startswith("sk-kimi-") else "https://api.moonshot.cn/v1"
            elif nombre == "openai":
                base_url = "https://api.openai.com/v1"
            elif nombre == "openrouter":
                base_url = "https://openrouter.ai/api/v1"
            elif nombre == "deepseek":
                base_url = "https://api.deepseek.com"
            elif nombre == "grok":
                base_url = "https://api.x.ai/v1"

        if key_var and not api_key:
            resultados.append(
                CheckResult(
                    f"api:{nombre}",
                    "SKIP",
                    f"{key_var} no configurada.",
                )
            )
            continue

        try:
            await ping(api_key=api_key, base_url=base_url)
            resultados.append(
                CheckResult(f"api:{nombre}", "OK", "Credenciales validas / servicio disponible.")
            )
        except Exception as exc:  # pragma: no cover - depende de red
            resultados.append(
                CheckResult(
                    f"api:{nombre}",
                    "FAIL",
                    f"No se pudo contactar con {nombre}: {exc}",
                )
            )

    return resultados


async def _ping_openai_compatible(*, api_key: str, base_url: str) -> None:
    """Ping a API compatible con OpenAI usando /models."""
    headers = {"Authorization": f"Bearer {api_key}"}
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.get(f"{base_url.rstrip('/')}/models", headers=headers)
        response.raise_for_status()


async def _ping_anthropic(*, api_key: str, base_url: str) -> None:
    """Ping a Anthropic listando modelos."""
    headers = {"x-api-key": api_key, "anthropic-version": "2023-06-01"}
    url = f"{base_url.rstrip('/')}/v1/models" if base_url else "https://api.anthropic.com/v1/models"
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.get(url, headers=headers)
        response.raise_for_status()


async def _ping_gemini(*, api_key: str, base_url: str) -> None:
    """Ping a Gemini listando modelos."""
    url = f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}"
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.get(url)
        response.raise_for_status()


async def _ping_ollama(*, api_key: str, base_url: str) -> None:
    """Ping a Ollama local."""
    url = (base_url or "http://localhost:11434").rstrip("/") + "/api/tags"
    async with httpx.AsyncClient(timeout=5.0) as client:
        response = await client.get(url)
        response.raise_for_status()


def check_canon(
    proyecto: str | None = None,
    root_dir: Path | None = None,
) -> CheckResult:
    """Construye el índice canónico del proyecto y reporta su estado."""
    proyecto = proyecto or os.getenv("MORGENSTERN_PROYECTO_ACTUAL", "").strip()
    if not proyecto:
        return CheckResult(
            "canon",
            "SKIP",
            "No hay proyecto activo (MORGENSTERN_PROYECTO_ACTUAL).",
        )

    try:
        from herramientas.services.canon_guard import CanonIndex

        indice = CanonIndex(proyecto, root_dir=root_dir)
        entradas = (
            len(indice.lugares)
            + len(indice.personajes)
            + len([k for k in indice.cronologia if k.isdigit()])
            + len(indice.reglas)
        )
        if entradas == 0:
            return CheckResult(
                "canon",
                "WARN",
                f"Índice canónico vacío para '{proyecto}'.",
            )
        return CheckResult(
            "canon",
            "OK",
            f"Índice canónico saludable para '{proyecto}' ({entradas} entradas).",
        )
    except Exception as exc:
        return CheckResult(
            "canon",
            "FAIL",
            f"No se pudo construir el índice canónico: {exc}",
        )


def render_resultados(resultados: list[CheckResult]) -> str:
    """Devuelve una tabla rich como string para logs/tests."""
    table = Table(title="Diagnostico MORGENSTERN")
    table.add_column("Componente", style="cyan")
    table.add_column("Estado", style="bold")
    table.add_column("Mensaje")

    for r in resultados:
        color = {"OK": "green", "FAIL": "red", "SKIP": "yellow", "WARN": "yellow"}.get(
            r.estado, "white"
        )
        table.add_row(r.componente, f"[{color}]{r.estado}[/{color}]", r.mensaje)

    console = Console(force_terminal=False, width=120)
    with console.capture() as capture:
        console.print(table)
    return capture.get()


def imprimir_resultados(resultados: list[CheckResult], exito: bool) -> None:
    """Imprime los resultados del diagnostico por stdout/stderr."""
    console = Console()
    console.print(render_resultados(resultados))
    if exito:
        console.print("[bold green]Diagnostico completado sin problemas criticos.[/bold green]")
    else:
        console.print("[bold red]Diagnostico completado con errores.[/bold red]")
