"""Tests para el modulo de diagnostico de MORGENSTERN."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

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
        patch("shutil.which", return_value=None),
        patch.dict("os.environ", {"FFMPEG_PATH": "", "FFPROBE_PATH": ""}, clear=False),
    ):
        resultados, _ = await doctor.ejecutar_diagnostico()
        ffmpeg = next((r for r in resultados if r.componente == "ffmpeg"), None)
        ffprobe = next((r for r in resultados if r.componente == "ffprobe"), None)
        assert ffmpeg is not None
        assert ffprobe is not None
        assert ffmpeg.estado == "FAIL"
        assert ffprobe.estado == "FAIL"


@pytest.mark.asyncio
async def test_doctor_skips_api_sin_key():
    with patch.dict(
        "os.environ",
        {
            "KIMI_API_KEY": "",
            "OPENAI_API_KEY": "",
            "ANTHROPIC_API_KEY": "",
            "GEMINI_API_KEY": "",
        },
        clear=False,
    ):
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
            {"OPENROUTER_API_KEY": "fake-key", "OPENROUTER_BASE_URL": "https://openrouter.ai/api/v1"},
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


def test_render_resultados_contiene_componentes():
    resultados = [
        doctor.CheckResult("sqlite-vec", "OK", "ok"),
        doctor.CheckResult("ffmpeg", "FAIL", "fail"),
    ]
    salida = doctor.render_resultados(resultados)
    assert "sqlite-vec" in salida
    assert "ffmpeg" in salida
