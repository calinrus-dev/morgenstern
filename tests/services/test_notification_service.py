"""Tests para NotificationService y backends."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from herramientas.services import (
    DiscordBackend,
    NoopBackend,
    NotificationError,
    NotificationService,
    SlackBackend,
    TelegramBackend,
    WebhookBackend,
)
from herramientas.services.notification_service import _backend_desde_env


class _CapturingBackend(NoopBackend):
    def __init__(self):
        self.payloads: list[dict] = []

    async def send(self, payload: dict) -> None:
        self.payloads.append(payload)


@pytest.mark.asyncio
async def test_notify_envia_payload():
    backend = _CapturingBackend()
    svc = NotificationService(backend=backend)
    await svc.notify(evento="test", razon="prueba", proyecto="p")
    assert len(backend.payloads) == 1
    assert backend.payloads[0]["evento"] == "test"
    assert backend.payloads[0]["proyecto"] == "p"


@pytest.mark.asyncio
async def test_notify_no_falla_con_backend_que_lanza():
    class _FailingBackend(NoopBackend):
        async def send(self, payload: dict) -> None:
            raise RuntimeError("boom")

    svc = NotificationService(backend=_FailingBackend())
    await svc.notify(evento="test", razon="prueba")


def test_backend_desde_env_noop(monkeypatch):
    monkeypatch.setenv("MORGENSTERN_NOTIFY_PROVIDER", "noop")
    backend = _backend_desde_env()
    assert isinstance(backend, NoopBackend)


def test_backend_desde_env_webhook_requiere_url(monkeypatch):
    monkeypatch.setenv("MORGENSTERN_NOTIFY_PROVIDER", "webhook")
    monkeypatch.delenv("MORGENSTERN_NOTIFY_URL", raising=False)
    with pytest.raises(NotificationError, match="MORGENSTERN_NOTIFY_URL"):
        _backend_desde_env()


def test_backend_desde_env_webhook(monkeypatch):
    monkeypatch.setenv("MORGENSTERN_NOTIFY_PROVIDER", "webhook")
    monkeypatch.setenv("MORGENSTERN_NOTIFY_URL", "https://example.com/hook")
    backend = _backend_desde_env()
    assert isinstance(backend, WebhookBackend)


def test_backend_desde_env_discord(monkeypatch):
    monkeypatch.setenv("MORGENSTERN_NOTIFY_PROVIDER", "discord")
    monkeypatch.setenv("MORGENSTERN_NOTIFY_URL", "https://discord.com/api/webhooks/x")
    backend = _backend_desde_env()
    assert isinstance(backend, DiscordBackend)


def test_backend_desde_env_slack(monkeypatch):
    monkeypatch.setenv("MORGENSTERN_NOTIFY_PROVIDER", "slack")
    monkeypatch.setenv("MORGENSTERN_NOTIFY_URL", "https://hooks.slack.com/x")
    backend = _backend_desde_env()
    assert isinstance(backend, SlackBackend)


def test_backend_desde_env_telegram(monkeypatch):
    monkeypatch.setenv("MORGENSTERN_NOTIFY_PROVIDER", "telegram")
    monkeypatch.setenv("MORGENSTERN_NOTIFY_TOKEN", "tok")
    monkeypatch.setenv("MORGENSTERN_NOTIFY_CHAT_ID", "123")
    backend = _backend_desde_env()
    assert isinstance(backend, TelegramBackend)


def test_backend_desde_env_telegram_requiere_credenciales(monkeypatch):
    monkeypatch.setenv("MORGENSTERN_NOTIFY_PROVIDER", "telegram")
    monkeypatch.delenv("MORGENSTERN_NOTIFY_TOKEN", raising=False)
    monkeypatch.setenv("MORGENSTERN_NOTIFY_CHAT_ID", "123")
    with pytest.raises(NotificationError, match="TOKEN"):
        _backend_desde_env()


def test_backend_desde_env_desconocido(monkeypatch):
    monkeypatch.setenv("MORGENSTERN_NOTIFY_PROVIDER", "xyz")
    with pytest.raises(NotificationError, match="desconocido"):
        _backend_desde_env()


def test_backend_desde_env_url_invalida(monkeypatch):
    monkeypatch.setenv("MORGENSTERN_NOTIFY_PROVIDER", "webhook")
    monkeypatch.setenv("MORGENSTERN_NOTIFY_URL", "ftp://example.com")
    with pytest.raises(ValueError):
        _backend_desde_env()


def test_discord_render_incluye_evento():
    payload = {
        "evento": "AUTO_HALTED",
        "proyecto": "p",
        "arco": "a",
        "capitulo": "c",
        "razon": "fallo",
        "timestamp": "2026-01-01T00:00:00Z",
    }
    mensaje = DiscordBackend._render(payload)
    assert "AUTO_HALTED" in mensaje
    assert "p" in mensaje
    assert "a" in mensaje
    assert "c" in mensaje
    assert "fallo" in mensaje


def test_notification_service_falls_back_to_noop() -> None:
    """Si la configuración de notificaciones es inválida, se usa el backend no-op."""
    with patch(
        "herramientas.services.notification_service._backend_desde_env",
        side_effect=NotificationError("config inválida"),
    ):
        service = NotificationService()

    assert isinstance(service.backend, NoopBackend)
