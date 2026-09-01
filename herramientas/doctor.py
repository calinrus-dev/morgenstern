"""Diagnóstico de dependencias externas y credenciales de MORGENSTERN."""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

import httpx
from rich.console import Console
from rich.table import Table

from herramientas import paths as paths_mod
from herramientas.config import FFMPEG_PATH, FFPROBE_PATH, get_llm_provider
from herramientas.providers import _local_fallback_habilitado
from herramientas.services import CanonIndex
from herramientas.services.lock_manager import ProjectLock
from herramientas.services.models import DistributionManifest
from herramientas.services.work_schema import (
    WORK_SCHEMAS,
    _extraer_campo,
    cargar_esquema_proyecto,
)
from herramientas.setup_assistant import es_placeholder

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


async def ejecutar_diagnostico(
    root_dir: Path | None = None,
    *,
    comprobar_red: bool = True,
) -> tuple[list[CheckResult], bool]:
    """Ejecuta los checks y devuelve resultados junto al indicador de éxito.

    ``comprobar_red=False`` omite todas las llamadas externas. Este modo está
    pensado para healthchecks: la salud local del motor no debe depender de la
    disponibilidad puntual de un proveedor LLM.
    """
    resultados: list[CheckResult] = []

    resultados.append(_check_sqlite_vec())
    resultados.extend(_check_ffmpeg_ffprobe())
    resultados.append(_check_proyectos_dir_escribible(root_dir))
    resultados.extend(_check_locks_huerfanos(root_dir))
    resultados.extend(_check_config_proyectos(root_dir))
    resultados.extend(_check_manifiestos(root_dir))
    resultados.append(check_canon())
    if comprobar_red:
        resultados.extend(await _check_proveedores_api())
    else:
        resultados.append(
            CheckResult(
                "api",
                "SKIP",
                "Comprobaciones remotas omitidas (modo offline).",
            )
        )

    exito = all(r.estado in {"OK", "SKIP", "WARN"} for r in resultados)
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
    for nombre, ruta_config in (("ffmpeg", FFMPEG_PATH), ("ffprobe", FFPROBE_PATH)):
        ruta = str(ruta_config)
        if not ruta_config.exists() and shutil.which(nombre) is None:
            resultados.append(
                CheckResult(
                    nombre,
                    "FAIL",
                    f"No se encontro {nombre}. Configura {nombre.upper()}_PATH "
                    "o anadelo al PATH.",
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


def _proyectos_dir(root_dir: Path | None = None) -> Path:
    """Devuelve el directorio de proyectos del root indicado (o el global)."""
    return (root_dir or paths_mod.ROOT_DIR) / "proyectos"


def _listar_directorios_proyectos(root_dir: Path | None = None) -> list[Path]:
    """Lista los directorios de proyecto (excluye ocultos como ``.agentes``)."""
    proyectos_dir = _proyectos_dir(root_dir)
    if not proyectos_dir.is_dir():
        return []
    return sorted(
        d for d in proyectos_dir.iterdir() if d.is_dir() and not d.name.startswith(".")
    )


def _check_proyectos_dir_escribible(root_dir: Path | None = None) -> CheckResult:
    """Verifica que el directorio ``proyectos/`` exista y sea escribible."""
    proyectos_dir = _proyectos_dir(root_dir)
    if not proyectos_dir.is_dir():
        return CheckResult(
            "proyectos_dir",
            "FAIL",
            f"No existe el directorio de proyectos: {proyectos_dir}",
        )
    try:
        with tempfile.NamedTemporaryFile(
            dir=proyectos_dir, prefix=".doctor_", suffix=".tmp"
        ) as tmp:
            tmp.write(b"ok")
            tmp.flush()
        return CheckResult(
            "proyectos_dir",
            "OK",
            f"Directorio de proyectos escribible: {proyectos_dir}",
        )
    except OSError as exc:
        return CheckResult(
            "proyectos_dir",
            "FAIL",
            f"El directorio de proyectos no es escribible: {exc}",
        )


def _check_locks_huerfanos(root_dir: Path | None = None) -> list[CheckResult]:
    """Detecta locks con PID muerto en cada proyecto. Solo reporta, nunca borra."""
    resultados: list[CheckResult] = []
    for proyecto_dir in _listar_directorios_proyectos(root_dir):
        meta_path = proyecto_dir / ".agentes" / ".morgenstern.lock.meta"
        if not meta_path.exists():
            continue
        componente = f"locks:{proyecto_dir.name}"
        try:
            data = json.loads(meta_path.read_text(encoding="utf-8"))
            pid = int(data["pid"])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            resultados.append(
                CheckResult(
                    componente,
                    "WARN",
                    f"Metadatos de lock ilegibles ({meta_path.name}): {exc}",
                )
            )
            continue
        if not ProjectLock._pid_vivo(pid):
            resultados.append(
                CheckResult(
                    componente,
                    "WARN",
                    f"Lock huerfano: el PID {pid} ya no existe. "
                    f"Revisa y elimina manualmente {meta_path}.",
                )
            )
        else:
            resultados.append(
                CheckResult(componente, "OK", f"Lock en uso por el proceso vivo {pid}.")
            )
    if not resultados:
        resultados.append(
            CheckResult("locks", "SKIP", "Ningun proyecto tiene locks con metadatos.")
        )
    return resultados


def _check_config_proyectos(root_dir: Path | None = None) -> list[CheckResult]:
    """Valida ``config_proyecto.md`` de cada proyecto contra ``WORK_SCHEMAS``."""
    resultados: list[CheckResult] = []
    root = root_dir or paths_mod.ROOT_DIR
    for proyecto_dir in _listar_directorios_proyectos(root):
        componente = f"config:{proyecto_dir.name}"
        ruta_config = proyecto_dir / "config_proyecto.md"
        if not ruta_config.exists():
            resultados.append(
                CheckResult(componente, "WARN", "Falta config_proyecto.md.")
            )
            continue
        try:
            contenido = ruta_config.read_text(encoding="utf-8")
        except OSError as exc:
            resultados.append(
                CheckResult(
                    componente, "WARN", f"No se pudo leer config_proyecto.md: {exc}"
                )
            )
            continue

        campo_esquema = _extraer_campo(contenido, "Esquema estructural") or ""
        tipo_obra = _extraer_campo(contenido, "Tipo de obra") or ""
        esquema_resuelto = ""
        if campo_esquema and campo_esquema in WORK_SCHEMAS:
            esquema_resuelto = campo_esquema
        elif tipo_obra and tipo_obra in WORK_SCHEMAS:
            esquema_resuelto = tipo_obra
        declarado = campo_esquema or tipo_obra
        if declarado and not esquema_resuelto:
            resultados.append(
                CheckResult(
                    componente,
                    "WARN",
                    f"Esquema desconocido '{declarado}'. "
                    f"Validos: {', '.join(WORK_SCHEMAS)}.",
                )
            )
            continue

        esquema = cargar_esquema_proyecto(proyecto_dir.name, root_dir=root)
        carpeta_raiz = proyecto_dir / esquema.nivel_raiz().plural
        if not carpeta_raiz.is_dir():
            resultados.append(
                CheckResult(
                    componente,
                    "WARN",
                    f"Esquema '{esquema.slug}' pero falta el contenedor raiz "
                    f"'{esquema.nivel_raiz().plural}/'.",
                )
            )
            continue
        origen = "declarado" if esquema_resuelto else "por defecto"
        resultados.append(
            CheckResult(
                componente,
                "OK",
                f"Esquema {origen} '{esquema.slug}' ({len(esquema.niveles)} niveles).",
            )
        )
    if not resultados:
        resultados.append(CheckResult("config", "SKIP", "No hay proyectos que revisar."))
    return resultados


def _check_manifiestos(root_dir: Path | None = None) -> list[CheckResult]:
    """Verifica la integridad de los manifiestos de distribucion por proyecto."""
    resultados: list[CheckResult] = []
    for proyecto_dir in _listar_directorios_proyectos(root_dir):
        candidatos = (
            proyecto_dir / ".agentes" / "memoria" / "manifest.json",
            proyecto_dir / "distribucion" / "manifest.json",
        )
        for ruta in candidatos:
            if not ruta.exists():
                continue
            componente = f"manifest:{proyecto_dir.name}"
            try:
                data = json.loads(ruta.read_text(encoding="utf-8"))
                if not isinstance(data, dict):
                    raise TypeError(f"el manifiesto no es un objeto JSON: {type(data).__name__}")
                DistributionManifest.from_dict(data)
            except Exception as exc:
                resultados.append(
                    CheckResult(
                        componente,
                        "WARN",
                        f"Manifiesto corrupto ({ruta}): {exc}",
                    )
                )
            else:
                resultados.append(
                    CheckResult(componente, "OK", f"Manifiesto integro: {ruta.name}")
                )
    if not resultados:
        resultados.append(
            CheckResult("manifest", "SKIP", "No hay manifiestos de distribucion que revisar.")
        )
    return resultados


async def _check_proveedores_api() -> list[CheckResult]:
    """Realiza pings de bajo coste a los proveedores configurados."""
    resultados: list[CheckResult] = []
    proveedor_activo = get_llm_provider(default="").lower()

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

        if key_var and (not api_key or es_placeholder(api_key)):
            resultados.append(
                CheckResult(
                    f"api:{nombre}",
                    "SKIP",
                    f"{key_var} no configurada.",
                )
            )
            continue

        es_activo = nombre == proveedor_activo
        try:
            await ping(api_key=api_key, base_url=base_url)
            resultados.append(
                CheckResult(f"api:{nombre}", "OK", "Credenciales validas / servicio disponible.")
            )
        except Exception as exc:  # pragma: no cover - depende de red
            estado = "FAIL" if es_activo else "WARN"
            resultados.append(
                CheckResult(
                    f"api:{nombre}",
                    estado,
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
        indice = CanonIndex(proyecto, root_dir=root_dir)
        entradas = (
            len(indice.lugares)
            + len(indice.personajes)
            + len(indice.eventos_por_anio)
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
