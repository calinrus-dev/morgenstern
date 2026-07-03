#!/usr/bin/env python3
"""
MORGENSTERN — Empaquetador de Código para Escritorio

Recopila el código fuente del proyecto (evitando entornos virtuales y binarios)
en un único bloque de texto compatible con prompts de IA, lo guarda en un archivo
en tu Escritorio y lo copia directamente al portapapeles utilizando mecanismos
nativos de Windows, macOS y Linux sin necesidad de dependencias de terceros.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

# Configurar codificación UTF-8 en consola para evitar UnicodeEncodeError
# al imprimir emojis en la consola de Windows
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

# Configuración de exclusiones
EXCLUDE_DIRS = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "morgenstern.egg-info",
    "cache",
    "logs",
    "modelos",
    "distribucion",
    "tests/integration",  # Opcional: ignorar tests pesados de integración si se desea
}

EXCLUDE_EXTENSIONS = {
    ".pyc",
    ".pyo",
    ".pyd",
    ".wav",
    ".mp3",
    ".mp4",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".ico",
    ".epub",
    ".pdf",
    ".zip",
    ".tar",
    ".gz",
    ".db",
    ".sqlite",
    ".vec",
}

EXCLUDE_FILES = {
    "empaquetar_escritorio.py",
    ".env",
    "requirements.txt",  # ya documentado en pyproject.toml
    "=0.1.9",
    "=0.7.0",
    "=3.1.0",
    "=3.2.0",
}


def get_desktop_path() -> Path:
    """Detecta de forma inteligente la ruta al Escritorio en Windows, macOS y Linux.

    Soporta configuraciones en inglés y español.
    """
    home = Path.home()

    # Intentar detección precisa en Windows vía Registro (maneja redirección de OneDrive)
    if os.name == "nt":
        try:
            import winreg

            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
            )
            value, _ = winreg.QueryValueEx(key, "Desktop")
            winreg.CloseKey(key)
            expanded = os.path.expandvars(value)
            reg_path = Path(expanded)
            if reg_path.exists() and reg_path.is_dir():
                return reg_path
        except Exception:
            pass

    # Candidatos comunes de directorios en todos los SO e idiomas principales
    candidates = [
        home / "Desktop",
        home / "Escritorio",
        home / "OneDrive" / "Desktop",
        home / "OneDrive" / "Escritorio",
        home / "OneDrive - Personal" / "Desktop",
        home / "OneDrive - Personal" / "Escritorio",
    ]

    for path in candidates:
        if path.exists() and path.is_dir():
            return path

    return home / "Desktop"


def copy_to_clipboard(text: str) -> bool:
    """Copia texto al portapapeles de forma nativa sin dependencias externas."""
    # 1. Windows (usando ctypes para máxima fidelidad unicode)
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            # Constantes y funciones de la API de Windows
            gmem_moveable = 0x0002
            cf_unicodetext = 13

            open_clipboard = ctypes.windll.user32.OpenClipboard
            open_clipboard.argtypes = [wintypes.HWND]
            open_clipboard.restype = wintypes.BOOL

            empty_clipboard = ctypes.windll.user32.EmptyClipboard
            empty_clipboard.argtypes = []
            empty_clipboard.restype = wintypes.BOOL

            set_clipboard_data = ctypes.windll.user32.SetClipboardData
            set_clipboard_data.argtypes = [wintypes.UINT, wintypes.HANDLE]
            set_clipboard_data.restype = wintypes.HANDLE

            close_clipboard = ctypes.windll.user32.CloseClipboard
            close_clipboard.argtypes = []
            close_clipboard.restype = wintypes.BOOL

            global_alloc = ctypes.windll.kernel32.GlobalAlloc
            global_alloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
            global_alloc.restype = wintypes.HGLOBAL

            global_lock = ctypes.windll.kernel32.GlobalLock
            global_lock.argtypes = [wintypes.HGLOBAL]
            global_lock.restype = ctypes.c_void_p

            global_unlock = ctypes.windll.kernel32.GlobalUnlock
            global_unlock.argtypes = [wintypes.HGLOBAL]
            global_unlock.restype = wintypes.BOOL

            global_free = ctypes.windll.kernel32.GlobalFree
            global_free.argtypes = [wintypes.HGLOBAL]
            global_free.restype = wintypes.HGLOBAL

            # Codificar texto a UTF-16 LE (el estándar para CF_UNICODETEXT)
            utf16_text = text.encode("utf-16le") + b"\x00\x00"

            if open_clipboard(None):
                try:
                    empty_clipboard()
                    h_global = global_alloc(gmem_moveable, len(utf16_text))
                    if h_global:
                        ptr = global_lock(h_global)
                        if ptr:
                            ctypes.memmove(ptr, utf16_text, len(utf16_text))
                            global_unlock(h_global)
                            if set_clipboard_data(cf_unicodetext, h_global):
                                return True
                            else:
                                global_free(h_global)
                finally:
                    close_clipboard()
        except Exception as exc:
            print(
                "[Aviso] Error en ctypes del portapapeles de Windows: "
                f"{exc}. Usando clip.exe fallback."
            )

        # Fallback a clip.exe en Windows si ctypes falla
        try:
            process = subprocess.Popen(["clip"], stdin=subprocess.PIPE, text=True, encoding="utf-8")
            process.communicate(input=text)
            return True
        except Exception:
            return False

    # 2. macOS (usando pbcopy)
    elif sys.platform == "darwin":
        try:
            process = subprocess.Popen(
                ["pbcopy"], stdin=subprocess.PIPE, text=True, encoding="utf-8"
            )
            process.communicate(input=text)
            return True
        except Exception:
            return False

    # 3. Linux (usando wl-copy, xclip o xsel)
    else:
        # Wayland
        if shutil.which("wl-copy"):
            try:
                process = subprocess.Popen(
                    ["wl-copy"], stdin=subprocess.PIPE, text=True, encoding="utf-8"
                )
                process.communicate(input=text)
                return True
            except Exception:
                pass
        # X11 xclip
        if shutil.which("xclip"):
            try:
                process = subprocess.Popen(
                    ["xclip", "-selection", "clipboard"],
                    stdin=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                )
                process.communicate(input=text)
                return True
            except Exception:
                pass
        # X11 xsel
        if shutil.which("xsel"):
            try:
                process = subprocess.Popen(
                    ["xsel", "--clipboard", "--input"],
                    stdin=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                )
                process.communicate(input=text)
                return True
            except Exception:
                pass

        return False


def build_ascii_tree(root_path: Path, current_path: Path, prefix: str = "") -> list[str]:
    """Genera una representación en árbol ASCII del proyecto excluyendo directorios ignorados."""
    lines: list[str] = []

    # Filtrar elementos del directorio
    items = sorted(
        [item for item in current_path.iterdir() if item.name not in EXCLUDE_FILES],
        key=lambda x: (not x.is_dir(), x.name.lower()),
    )

    # Filtrar directorios excluidos
    items = [
        item
        for item in items
        if not (item.is_dir() and item.name in EXCLUDE_DIRS)
        and not (item.is_file() and item.suffix in EXCLUDE_EXTENSIONS)
    ]

    for i, item in enumerate(items):
        is_last = i == len(items) - 1
        connector = "└── " if is_last else "├── "
        lines.append(f"{prefix}{connector}{item.name}")

        if item.is_dir():
            next_prefix = prefix + ("    " if is_last else "│   ")
            lines.extend(build_ascii_tree(root_path, item, next_prefix))

    return lines


def main() -> None:
    root_path = Path(__file__).resolve().parent
    print(f"📦 Analizando espacio de trabajo en: {root_path}")

    # 1. Generar la cabecera e índice de estructura
    output_parts = [
        "# CONTEXTO DE PROYECTO — MORGENSTERN v13.0.0",
        (
            "Este bloque contiene el código fuente completo del motor literario y "
            "configuración para auditoría."
        ),
        "",
        "## ESTRUCTURA DEL PROYECTO",
        "```",
        "morgenstern/ (Raíz)",
    ]

    tree_lines = build_ascii_tree(root_path, root_path)
    output_parts.extend(tree_lines)
    output_parts.extend(["```", "", "## CÓDIGO FUENTE DE LOS MÓDULOS", ""])

    # 2. Recorrer y recopilar archivos válidos
    packed_files_count = 0
    total_lines = 0
    total_chars = 0

    for root, dirs, files in os.walk(root_path):
        # Filtrar directorios excluidos in-place para que os.walk no entre en ellos
        dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS]

        for file in sorted(files):
            file_path = Path(root) / file
            rel_path = file_path.relative_to(root_path)
            rel_str = str(rel_path).replace("\\", "/")

            # Exclusión de archivos y extensiones
            if file in EXCLUDE_FILES or file_path.suffix in EXCLUDE_EXTENSIONS:
                continue

            try:
                content = file_path.read_text(encoding="utf-8")
            except Exception:
                # Omitir archivos no legibles como texto
                continue

            # Detectar lenguaje del bloque de código
            lang = "python"
            if file_path.suffix == ".md":
                lang = "markdown"
            elif file_path.suffix == ".toml":
                lang = "toml"
            elif file_path.suffix in (".json", ".jsonl"):
                lang = "json"
            elif file_path.suffix in (".txt", ".example"):
                lang = "text"

            file_lines = content.splitlines()

            output_parts.append(f"### Archivo: `{rel_str}`")
            output_parts.append(f"```{lang}")
            output_parts.append(content)
            output_parts.append("```")
            output_parts.append("")

            packed_files_count += 1
            total_lines += len(file_lines)
            total_chars += len(content)

    final_text = "\n".join(output_parts)

    # 3. Guardar archivo en el Escritorio
    desktop = get_desktop_path()
    output_file = desktop / "morgenstern_source_prompt.txt"
    try:
        output_file.write_text(final_text, encoding="utf-8")
        file_saved = True
    except Exception as exc:
        print(f"❌ Error al guardar en Escritorio: {exc}")
        file_saved = False

    # 4. Copiar al portapapeles
    copied = copy_to_clipboard(final_text)

    # 5. Imprimir informe en consola
    print("\n" + "=" * 55)
    print("🚀 PROCESO DE EMPAQUETADO COMPLETADO")
    print("=" * 55)
    print(f"📁 Escritorio detectado:  {desktop}")
    if file_saved:
        print(f"💾 Archivo guardado en:   {output_file.name}")
    print(f"📚 Total archivos:        {packed_files_count}")
    print(f"📝 Líneas de código:      {total_lines:,}")
    print(f"🔤 Caracteres totales:    {total_chars:,}")
    print("-" * 55)
    if copied:
        print("📋 ¡CÓDIGO COPIADO AL PORTAPAPELES CON ÉXITO!")
        print("   Usa Ctrl+V / Cmd+V directamente en tu chat de IA.")
    else:
        print("⚠️  No se pudo acceder al portapapeles nativo de tu SO.")
        print(f"   Por favor, abre y arrastra el archivo: '{output_file.name}'")
    print("=" * 55)


if __name__ == "__main__":
    main()
