"""Manejo de input y autocompletado del CLI conversacional."""

from __future__ import annotations

import re
import shlex
from pathlib import Path

COMMANDS = [
    "/help",
    "/settings",
    "/explorer",
    "/exit",
    "/clear",
    # Navegación (singular y plural)
    "/project",
    "/projects",
    "/global",
    "/node",
    "/nodes",
    "/chat",
    "/chats",
    "/chat list",
    "/chat new",
    "/chat open",
    "/chat rename",
    "/chat delete",
    "/chat save",
    "/status",
    "/dashboard",
    "/costs",
    "/checkpoint",
    "/restore",
    "/doctor",
    "/build",
    "/export",
    "/autopilot",
    "/accept",
    "/deny",
    "/tools",
    "/model",
    "/models",
    "/model list",
    "/provider",
    "/fallback",
    "/stream",
    "/goal",
    "/auto",
    "/plan",
    "/todo",
    "/todo list",
    "/todo add",
    "/todo done",
    "/todo fail",
    "/todo remove",
    "/todo clear",
    "/copy",
    "/theme",
    "/theme claro",
    "/theme oscuro",
    "/preview",
    "/diffs",
    "/context",
    "/lore",
    "/history",
    "/save",
    "/create project",
    "/create arc",
    "/create chapter",
    "/create level",
    "/create character",
]

# Alias de comandos: cada alias apunta al comando canónico.
COMMAND_ALIASES: dict[str, str] = {
    "/projects": "/project",
    "/nodes": "/node",
    "/chats": "/chat",
    "/models": "/model",
}

# Tamaño máximo de contenido leído por adjunto ``@fichero``.
ATTACHMENT_MAX_BYTES = 50 * 1024
ATTACHMENT_RE = re.compile(r'(?<!\S)@(?:"([^"]+)"|\'([^\']+)\'|(\S+))')


def split_command_args(args: str) -> list[str]:
    """Divide argumentos slash respetando comillas y rutas de Windows.

    Se desactiva el escape con barra inversa de ``shlex`` para no convertir
    ``C:\\ruta\\archivo`` en ``C:rutaarchivo``. Las comillas simples y dobles
    siguen agrupando valores con espacios.
    """
    lexer = shlex.shlex(args, posix=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    lexer.escape = ""
    try:
        return list(lexer)
    except ValueError as exc:
        raise ValueError(f"Argumentos inválidos: {exc}") from exc


def read_attachment(nombre: str, base_dir: Path | None = None) -> str:
    """Lee el contenido real de un adjunto ``@fichero`` para el contexto del agente.

    La ruta puede ser absoluta o relativa a ``base_dir`` (por defecto el cwd).
    Nunca lanza excepciones: ante un fichero inexistente, ilegible o binario
    devuelve una nota clara para que el agente sepa que no pudo leerse.
    """
    header = f"--- Adjunto: {nombre} ---"
    ruta = Path(nombre).expanduser()
    if not ruta.is_absolute():
        ruta = (base_dir or Path.cwd()) / ruta
    if not ruta.is_file():
        return f"{header}\n[No se pudo leer el adjunto: el archivo no existe]"
    try:
        with ruta.open("rb") as stream:
            raw = stream.read(ATTACHMENT_MAX_BYTES + 1)
    except OSError as exc:
        return f"{header}\n[No se pudo leer el adjunto: {exc}]"
    truncated = len(raw) > ATTACHMENT_MAX_BYTES
    if truncated:
        raw = raw[:ATTACHMENT_MAX_BYTES]
    try:
        import codecs

        texto = codecs.getincrementaldecoder("utf-8")().decode(raw, final=not truncated)
    except UnicodeDecodeError:
        return f"{header}\n[Adjunto binario o con codificación no legible; contenido omitido]"
    if truncated:
        texto += f"\n[... contenido truncado a {ATTACHMENT_MAX_BYTES // 1024} KB ...]"
    return f"{header}\n{texto}"


def parse_input(text: str) -> tuple[bool, str, str, list[str]]:
    """Parsea el texto introducido por el usuario.

    Returns:
        (es_comando, comando, argumentos, adjuntos)
    """
    stripped = text.strip()
    # En formularios de creación, @ forma parte del título u objetivo, no de un adjunto.
    parts = stripped.split(maxsplit=1)
    if parts and parts[0].lower() == "/create":
        return True, "/create", parts[1] if len(parts) > 1 else "", []
    matches = list(ATTACHMENT_RE.finditer(stripped))
    attachments = [
        next(group for group in match.groups() if group is not None)
        for match in matches
    ]
    base = ATTACHMENT_RE.sub("", stripped).strip()

    if base.startswith("/"):
        parts = base.split(maxsplit=1)
        command = parts[0].lower()
        command = COMMAND_ALIASES.get(command, command)
        args = parts[1] if len(parts) > 1 else ""
        return True, command, args, attachments

    return False, "", base, attachments
