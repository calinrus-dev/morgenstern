"""Tests para el modulo de diagnostico de MORGENSTERN."""

from __future__ import annotations

import json
import os
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

import pytest

from herramientas import doctor


@pytest.mark.asyncio
async def test_doctor_reporta_sqlite_vec():
    resultados, exito = await doctor.ejecutar_diagnostico()
    sqlite_result = next((r for r in resultados if r.componente == "sqlite-vec"), None)
    assert sqlite_result is not None
    assert sqlite_result.estado in {"OK", "FAIL"}


@pytest.mark.asyncio
async def test_doctor_detecta_ffmpeg_ausente():
    with (
        patch.object(doctor, "FFMPEG_PATH", Path("ffmpeg_no_existe")),
        patch.object(doctor, "FFPROBE_PATH", Path("ffprobe_no_existe")),
        patch("shutil.which", return_value=None),
    ):
        resultados, _ = await doctor.ejecutar_diagnostico()
        ffmpeg = next((r for r in resultados if r.componente == "ffmpeg"), None)
        ffprobe = next((r for r in resultados if r.componente == "ffprobe"), None)
        assert ffmpeg is not None
        assert ffprobe is not None
        assert ffmpeg.estado == "FAIL"
        assert ffprobe.estado == "FAIL"


@pytest.mark.asyncio
async def test_doctor_detecta_binario_empaquetado(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    ffmpeg_fake = bin_dir / "ffmpeg.exe"
    ffprobe_fake = bin_dir / "ffprobe.exe"
    ffmpeg_fake.write_text("fake", encoding="utf-8")
    ffprobe_fake.write_text("fake", encoding="utf-8")

    with (
        patch.object(doctor, "FFMPEG_PATH", ffmpeg_fake),
        patch.object(doctor, "FFPROBE_PATH", ffprobe_fake),
        patch("shutil.which", return_value=None),
        patch("subprocess.check_output", return_value="ffmpeg version fake"),
    ):
        resultados, _ = await doctor.ejecutar_diagnostico()
        ffmpeg = next((r for r in resultados if r.componente == "ffmpeg"), None)
        ffprobe = next((r for r in resultados if r.componente == "ffprobe"), None)
        assert ffmpeg is not None
        assert ffprobe is not None
        assert ffmpeg.estado == "OK"
        assert ffprobe.estado == "OK"


@pytest.mark.asyncio
async def test_doctor_skips_api_sin_key(monkeypatch: pytest.MonkeyPatch):
    for key in (
        "KIMI_API_KEY",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "GEMINI_API_KEY",
        "OPENROUTER_API_KEY",
        "DEEPSEEK_API_KEY",
        "GROK_API_KEY",
        "XAI_API_KEY",
    ):
        monkeypatch.delenv(key, raising=False)

    resultados, _ = await doctor.ejecutar_diagnostico()
    for nombre in (
        "api:kimi",
        "api:openai",
        "api:anthropic",
        "api:gemini",
        "api:openrouter",
        "api:deepseek",
    ):
        check = next((r for r in resultados if r.componente == nombre), None)
        assert check is not None, f"Falta check {nombre}"
        assert check.estado == "SKIP"


@pytest.mark.asyncio
async def test_doctor_offline_no_realiza_llamadas_de_red():
    with patch.object(
        doctor,
        "_check_proveedores_api",
        new=AsyncMock(side_effect=AssertionError("no debe consultar la red")),
    ):
        resultados, _ = await doctor.ejecutar_diagnostico(comprobar_red=False)

    api = next((r for r in resultados if r.componente == "api"), None)
    assert api is not None
    assert api.estado == "SKIP"
    assert "offline" in api.mensaje


def _fake_raise_for_status() -> None:
    return None


@pytest.mark.asyncio
async def test_doctor_ping_kimi_ok():
    with (
        patch.dict("os.environ", {"KIMI_API_KEY": "fake-key"}, clear=False),
        patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get,
    ):
        mock_response = AsyncMock()
        mock_response.raise_for_status = _fake_raise_for_status
        mock_get.return_value = mock_response
        resultados, _ = await doctor.ejecutar_diagnostico()
        kimi = next((r for r in resultados if r.componente == "api:kimi"), None)
        assert kimi is not None
        assert kimi.estado == "OK"


@pytest.mark.asyncio
async def test_doctor_ping_ollama_ok():
    with (
        patch.dict(
            "os.environ",
            {
                "LLM_FALLBACK_PROVIDER": "ollama",
                "LLM_LOCAL_FALLBACK_ENABLED": "true",
                "OLLAMA_BASE_URL": "http://localhost:11434",
            },
            clear=False,
        ),
        patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get,
    ):
        mock_response = AsyncMock()
        mock_response.raise_for_status = _fake_raise_for_status
        mock_get.return_value = mock_response
        resultados, _ = await doctor.ejecutar_diagnostico()
        ollama = next((r for r in resultados if r.componente == "api:ollama"), None)
        assert ollama is not None
        assert ollama.estado == "OK"


@pytest.mark.asyncio
async def test_doctor_saltea_ollama_cuando_fallback_deshabilitado():
    with patch.dict(
        "os.environ",
        {
            "LLM_FALLBACK_PROVIDER": "ollama",
            "LLM_LOCAL_FALLBACK_ENABLED": "false",
            "OLLAMA_BASE_URL": "http://localhost:11434",
        },
        clear=False,
    ):
        resultados, exito = await doctor.ejecutar_diagnostico()
        ollama = next((r for r in resultados if r.componente == "api:ollama"), None)
        assert ollama is None
        local = next((r for r in resultados if r.componente == "api:local-fallback"), None)
        assert local is not None
        assert local.estado == "SKIP"


@pytest.mark.asyncio
async def test_doctor_ping_openrouter_ok():
    with (
        patch.dict(
            "os.environ",
            {
                "OPENROUTER_API_KEY": "fake-key",
                "OPENROUTER_BASE_URL": "https://openrouter.ai/api/v1",
            },
            clear=False,
        ),
        patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get,
    ):
        mock_response = AsyncMock()
        mock_response.raise_for_status = _fake_raise_for_status
        mock_get.return_value = mock_response
        resultados, _ = await doctor.ejecutar_diagnostico()
        or_ = next((r for r in resultados if r.componente == "api:openrouter"), None)
        assert or_ is not None
        assert or_.estado == "OK"


@pytest.mark.asyncio
async def test_doctor_ping_deepseek_ok():
    with (
        patch.dict(
            "os.environ",
            {"DEEPSEEK_API_KEY": "fake-key", "DEEPSEEK_BASE_URL": "https://api.deepseek.com"},
            clear=False,
        ),
        patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get,
    ):
        mock_response = AsyncMock()
        mock_response.raise_for_status = _fake_raise_for_status
        mock_get.return_value = mock_response
        resultados, _ = await doctor.ejecutar_diagnostico()
        ds = next((r for r in resultados if r.componente == "api:deepseek"), None)
        assert ds is not None
        assert ds.estado == "OK"


@pytest.mark.asyncio
async def test_doctor_placeholder_api_key_se_salta(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-xxxxxxxxxx")
    resultados, _ = await doctor.ejecutar_diagnostico()
    check = next((r for r in resultados if r.componente == "api:openai"), None)
    assert check is not None
    assert check.estado == "SKIP"


def _mock_response_para_url(url: str) -> AsyncMock:
    mock_response = AsyncMock()
    if "openai" in url:
        mock_response.raise_for_status = Mock(side_effect=Exception("401"))
    else:
        mock_response.raise_for_status = Mock(return_value=None)
    return mock_response


@pytest.mark.asyncio
async def test_doctor_api_no_activa_fallida_es_warn(tmp_path: Path):
    (tmp_path / "proyectos").mkdir()
    with (
        patch.object(
            doctor, "_check_sqlite_vec", return_value=doctor.CheckResult("sqlite", "OK", "")
        ),
        patch.object(doctor, "_check_ffmpeg_ffprobe", return_value=[]),
        patch.dict(
            "os.environ",
            {
                "LLM_PROVIDER": "kimi",
                "KIMI_API_KEY": "fake-key",
                "OPENAI_API_KEY": "fake-key",
                "OPENAI_BASE_URL": "https://api.openai.com/v1",
            },
            clear=False,
        ),
        patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get,
    ):
        mock_get.side_effect = lambda url, **kwargs: _mock_response_para_url(url)
        resultados, exito = await doctor.ejecutar_diagnostico()
        openai_check = next((r for r in resultados if r.componente == "api:openai"), None)
        assert openai_check is not None
        assert openai_check.estado == "WARN"
        assert exito is True


@pytest.mark.asyncio
async def test_doctor_api_activa_fallida_es_fail():
    with (
        patch.dict(
            "os.environ",
            {
                "LLM_PROVIDER": "openai",
                "OPENAI_API_KEY": "fake-key",
                "OPENAI_BASE_URL": "https://api.openai.com/v1",
            },
            clear=False,
        ),
        patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get,
    ):
        mock_get.side_effect = lambda url, **kwargs: _mock_response_para_url(url)
        resultados, exito = await doctor.ejecutar_diagnostico()
        openai_check = next((r for r in resultados if r.componente == "api:openai"), None)
        assert openai_check is not None
        assert openai_check.estado == "FAIL"
        assert exito is False


def test_render_resultados_contiene_componentes():
    resultados = [
        doctor.CheckResult("sqlite-vec", "OK", "ok"),
        doctor.CheckResult("ffmpeg", "FAIL", "fail"),
    ]
    salida = doctor.render_resultados(resultados)
    assert "sqlite-vec" in salida
    assert "ffmpeg" in salida


# ── Checks de proyectos/: escritura, locks, configs y manifiestos ──────


def _crear_proyecto(tmp_path: Path, slug: str) -> Path:
    proyecto_dir = tmp_path / "proyectos" / slug
    proyecto_dir.mkdir(parents=True)
    return proyecto_dir


def test_check_proyectos_dir_escribible_ok(tmp_path):
    (tmp_path / "proyectos").mkdir()
    resultado = doctor._check_proyectos_dir_escribible(tmp_path)
    assert resultado.estado == "OK"


def test_check_proyectos_dir_inexistente_es_fail(tmp_path):
    resultado = doctor._check_proyectos_dir_escribible(tmp_path)
    assert resultado.estado == "FAIL"


def test_check_proyectos_dir_no_escribible_es_fail(tmp_path):
    (tmp_path / "proyectos").mkdir()
    with patch("tempfile.NamedTemporaryFile", side_effect=OSError("permiso denegado")):
        resultado = doctor._check_proyectos_dir_escribible(tmp_path)
    assert resultado.estado == "FAIL"


def test_check_locks_sin_metadatos_es_skip(tmp_path):
    _crear_proyecto(tmp_path, "demo")
    resultados = doctor._check_locks_huerfanos(tmp_path)
    assert len(resultados) == 1
    assert resultados[0].estado == "SKIP"


def test_check_lock_huerfano_es_warn(tmp_path):
    proyecto_dir = _crear_proyecto(tmp_path, "demo")
    agentes = proyecto_dir / ".agentes"
    agentes.mkdir()
    pid_muerto = 4_000_000_000  # fuera de rango razonable de PIDs vivos
    (agentes / ".morgenstern.lock.meta").write_text(
        json.dumps({"pid": pid_muerto, "created_at": "2026-01-01T00:00:00+00:00"}),
        encoding="utf-8",
    )
    resultados = doctor._check_locks_huerfanos(tmp_path)
    assert len(resultados) == 1
    assert resultados[0].componente == "locks:demo"
    assert resultados[0].estado == "WARN"
    assert "huerfano" in resultados[0].mensaje
    # El check solo reporta: nunca borra el lock.
    assert (agentes / ".morgenstern.lock.meta").exists()


def test_check_lock_vivo_es_ok(tmp_path):
    proyecto_dir = _crear_proyecto(tmp_path, "demo")
    agentes = proyecto_dir / ".agentes"
    agentes.mkdir()
    (agentes / ".morgenstern.lock.meta").write_text(
        json.dumps({"pid": os.getpid(), "created_at": "2026-01-01T00:00:00+00:00"}),
        encoding="utf-8",
    )
    resultados = doctor._check_locks_huerfanos(tmp_path)
    assert len(resultados) == 1
    assert resultados[0].estado == "OK"


def test_check_lock_meta_ilegible_es_warn(tmp_path):
    proyecto_dir = _crear_proyecto(tmp_path, "demo")
    agentes = proyecto_dir / ".agentes"
    agentes.mkdir()
    (agentes / ".morgenstern.lock.meta").write_text("no es json", encoding="utf-8")
    resultados = doctor._check_locks_huerfanos(tmp_path)
    assert len(resultados) == 1
    assert resultados[0].estado == "WARN"


def test_check_config_falta_es_warn(tmp_path):
    _crear_proyecto(tmp_path, "demo")
    resultados = doctor._check_config_proyectos(tmp_path)
    assert len(resultados) == 1
    assert resultados[0].componente == "config:demo"
    assert resultados[0].estado == "WARN"


def test_check_config_esquema_desconocido_es_warn(tmp_path):
    proyecto_dir = _crear_proyecto(tmp_path, "demo")
    (proyecto_dir / "arcos").mkdir()
    (proyecto_dir / "config_proyecto.md").write_text(
        "- **Esquema estructural:** novel\n", encoding="utf-8"
    )
    resultados = doctor._check_config_proyectos(tmp_path)
    assert len(resultados) == 1
    assert resultados[0].estado == "WARN"
    assert "novel" in resultados[0].mensaje


def test_check_config_sin_contenedor_raiz_es_warn(tmp_path):
    proyecto_dir = _crear_proyecto(tmp_path, "demo")
    (proyecto_dir / "config_proyecto.md").write_text(
        "- **Esquema estructural:** novela\n", encoding="utf-8"
    )
    resultados = doctor._check_config_proyectos(tmp_path)
    assert len(resultados) == 1
    assert resultados[0].estado == "WARN"
    assert "arcos" in resultados[0].mensaje


def test_check_config_valida_es_ok(tmp_path):
    proyecto_dir = _crear_proyecto(tmp_path, "demo")
    (proyecto_dir / "arcos").mkdir()
    (proyecto_dir / "config_proyecto.md").write_text(
        "- **Tipo de obra:** novela\n- **Esquema estructural:** novela\n",
        encoding="utf-8",
    )
    resultados = doctor._check_config_proyectos(tmp_path)
    assert len(resultados) == 1
    assert resultados[0].estado == "OK"


def test_check_manifiesto_corrupto_es_warn(tmp_path):
    proyecto_dir = _crear_proyecto(tmp_path, "demo")
    memoria = proyecto_dir / ".agentes" / "memoria"
    memoria.mkdir(parents=True)
    (memoria / "manifest.json").write_text("{json roto", encoding="utf-8")
    resultados = doctor._check_manifiestos(tmp_path)
    assert len(resultados) == 1
    assert resultados[0].componente == "manifest:demo"
    assert resultados[0].estado == "WARN"


def test_check_manifiesto_integro_es_ok(tmp_path):
    proyecto_dir = _crear_proyecto(tmp_path, "demo")
    distribucion = proyecto_dir / "distribucion"
    distribucion.mkdir()
    (distribucion / "manifest.json").write_text(
        json.dumps({"hash_por_nivel": {"001_a/001_c": "abc"}}),
        encoding="utf-8",
    )
    resultados = doctor._check_manifiestos(tmp_path)
    assert len(resultados) == 1
    assert resultados[0].estado == "OK"


def test_check_manifiestos_ausentes_es_skip(tmp_path):
    _crear_proyecto(tmp_path, "demo")
    resultados = doctor._check_manifiestos(tmp_path)
    assert len(resultados) == 1
    assert resultados[0].estado == "SKIP"


@pytest.mark.asyncio
async def test_ejecutar_diagnostico_incluye_checks_de_proyectos(
    tmp_path, monkeypatch: pytest.MonkeyPatch
):
    for key in (
        "KIMI_API_KEY",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "GEMINI_API_KEY",
        "OPENROUTER_API_KEY",
        "DEEPSEEK_API_KEY",
        "GROK_API_KEY",
        "XAI_API_KEY",
    ):
        monkeypatch.delenv(key, raising=False)
    (tmp_path / "proyectos").mkdir()
    resultados, exito = await doctor.ejecutar_diagnostico(root_dir=tmp_path)
    componentes = {r.componente for r in resultados}
    assert "proyectos_dir" in componentes
    assert "locks" in componentes
    assert "config" in componentes
    assert "manifest" in componentes
    assert exito is True
