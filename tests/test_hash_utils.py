"""Tests para utilidades de hashing."""

from __future__ import annotations

import hashlib

from herramientas.utils import hash_utils


def test_hash_contenido():
    assert hash_utils.hash_contenido("hola") == hashlib.sha256(b"hola").hexdigest()


def test_hash_archivo(tmp_path):
    ruta = tmp_path / "fichero.txt"
    ruta.write_text("contenido", encoding="utf-8")
    esperado = hashlib.sha256(b"contenido").hexdigest()
    assert hash_utils.hash_archivo(ruta) == esperado


def test_main_texto(monkeypatch, capsys):
    import contextlib
    import sys

    monkeypatch.setattr(sys, "argv", ["hash_utils", "texto"])
    with contextlib.suppress(SystemExit):
        hash_utils.main()
    out, _ = capsys.readouterr()
    assert out.strip() == hashlib.sha256(b"texto").hexdigest()


def test_main_archivo(tmp_path, monkeypatch, capsys):
    import contextlib
    import sys

    ruta = tmp_path / "dato.bin"
    ruta.write_bytes(b"abc")
    monkeypatch.setattr(sys, "argv", ["hash_utils", "--archivo", str(ruta)])
    with contextlib.suppress(SystemExit):
        hash_utils.main()
    out, _ = capsys.readouterr()
    assert out.strip() == hashlib.sha256(b"abc").hexdigest()


def test_source_hasher_version_inexistente():
    hasher = hash_utils.SourceHasher()
    hasher.update_module_version("modulo_que_no_existe_xyz")
    assert hasher.hexdigest() == hashlib.sha256().hexdigest()


def test_source_hasher_update_dict():
    hasher = hash_utils.SourceHasher()
    hasher.update_dict({"a": 1})
    assert len(hasher.hexdigest()) == 64
