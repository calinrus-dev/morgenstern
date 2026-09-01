"""Tests para herramientas.utils.validation."""

from __future__ import annotations

from pathlib import Path

import pytest

from herramientas.utils.validation import (
    validar_ruta_dentro_de_base,
    validar_slug,
    validar_url_http,
)


class TestValidarSlug:
    def test_slug_valido(self) -> None:
        assert validar_slug("mi_proyecto_123") == "mi_proyecto_123"

    def test_rechaza_vacio(self) -> None:
        with pytest.raises(ValueError, match="no puede estar vacío"):
            validar_slug("")

    def test_rechaza_mayusculas(self) -> None:
        with pytest.raises(ValueError, match="caracteres no permitidos"):
            validar_slug("MiProyecto")

    def test_rechaza_guiones(self) -> None:
        with pytest.raises(ValueError, match="caracteres no permitidos"):
            validar_slug("mi-proyecto")

    def test_rechaza_puntos(self) -> None:
        with pytest.raises(ValueError, match="caracteres no permitidos"):
            validar_slug("../escape")

    def test_rechaza_longitud(self) -> None:
        with pytest.raises(ValueError, match="excede"):
            validar_slug("a" * 101)

    def test_campo_custom(self) -> None:
        with pytest.raises(ValueError, match="campo"):
            validar_slug("", campo="campo")


class TestValidarRutaDentroDeBase:
    def test_ruta_dentro(self, tmp_path: Path) -> None:
        base = tmp_path / "base"
        base.mkdir()
        assert validar_ruta_dentro_de_base("sub/file.txt", base) == base / "sub" / "file.txt"

    def test_ruta_absoluta_dentro(self, tmp_path: Path) -> None:
        base = tmp_path / "base"
        base.mkdir()
        ruta = base / "file.txt"
        ruta.write_text("x")
        assert validar_ruta_dentro_de_base(ruta, base) == ruta

    def test_ruta_fuerza(self, tmp_path: Path) -> None:
        base = tmp_path / "base"
        base.mkdir()
        with pytest.raises(ValueError, match="sale del directorio base"):
            validar_ruta_dentro_de_base("../escape.txt", base)

    def test_ruta_base_igual(self, tmp_path: Path) -> None:
        base = tmp_path / "base"
        base.mkdir()
        assert validar_ruta_dentro_de_base(".", base) == base


class TestValidarUrlHttp:
    def test_url_http_valida(self) -> None:
        assert validar_url_http("https://example.com/path") == "https://example.com/path"

    def test_rechaza_esquema_invalido(self) -> None:
        with pytest.raises(ValueError, match="debe usar esquema http o https"):
            validar_url_http("ftp://example.com")

    def test_rechaza_localhost(self) -> None:
        with pytest.raises(ValueError, match="loopback"):
            validar_url_http("http://localhost:8080")

    def test_permitir_loopback(self) -> None:
        assert validar_url_http("http://127.0.0.1:8080", permitir_loopback=True)

    def test_rechaza_url_vacia(self) -> None:
        with pytest.raises(ValueError, match="URL vacía"):
            validar_url_http("")

    def test_rechaza_sin_host(self) -> None:
        with pytest.raises(ValueError, match="no tiene host"):
            validar_url_http("http:///path")
