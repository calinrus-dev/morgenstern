"""
Servicio de notificaciones de MORGENSTERN.

Envía alertas asíncronas cuando el piloto automático frena o una tarea falla.
Soporta webhooks genéricos, Discord, Telegram y Slack mediante variables de
entorno. Por defecto opera en modo noop para no requerir configuración.
"""

from __future__ import annotations

import logging
import os
from abc import ABC, abstractmethod
from datetime import UTC, datetime
from typing import Any

import httpx

from herramientas import __version__
from herramientas.utils.validation import validar_url_http

logger = logging.getLogger("morgenstern.notifications")


class NotificationError(Exception):
    """Error controlado del servicio de notificaciones."""


class NotificationBackend(ABC):
    """Backend abstracto para enviar alertas."""

    @abstractmethod
    async def send(self, payload: dict[str, Any]) -> None:
        """Envía el payload de notificación."""
        ...


class NoopBackend(NotificationBackend):
    """Backend que no envía nada; útil por defecto y en tests."""

    async def send(self, payload: dict[str, Any]) -> None:
        logger.debug("[noop] Notificación suprimida: %s", payload.get("evento"))


class WebhookBackend(NotificationBackend):
    """POST HTTP genérico con el payload como JSON."""

    def __init__(self, url: str, timeout: float = 10.0) -> None:
        self.url = url
        self.timeout = timeout

    async def send(self, payload: dict[str, Any]) -> None:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                self.url,
                json=payload,
                headers={"Content-Type": "application/json"},
            )
            response.raise_for_status()


class DiscordBackend(NotificationBackend):
    """Adapta el payload al formato esperado por los webhooks de Discord."""

    def __init__(self, url: str, timeout: float = 10.0) -> None:
        self.url = url
        self.timeout = timeout

    async def send(self, payload: dict[str, Any]) -> None:
        mensaje = self._render(payload)
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                self.url,
                json={"content": mensaje},
                headers={"Content-Type": "application/json"},
            )
            response.raise_for_status()

    @staticmethod
    def _render(payload: dict[str, Any]) -> str:
        partes = [
            f"🚨 **MORGENSTERN v{__version__} — Freno de emergencia**",
            f"**Evento:** {payload.get('evento')}",
            f"**Proyecto:** {payload.get('proyecto') or 'N/A'}",
        ]
        if payload.get("arco"):
            partes.append(f"**Arco:** {payload['arco']}")
        if payload.get("capitulo"):
            partes.append(f"**Capítulo:** {payload['capitulo']}")
        partes.append(f"**Razón:** {payload.get('razon') or 'Sin detalle'}")
        partes.append(f"**Timestamp:** {payload.get('timestamp')}")
        return "\n".join(partes)


class SlackBackend(NotificationBackend):
    """Adapta el payload al formato de webhooks entrantes de Slack."""

    def __init__(self, url: str, timeout: float = 10.0) -> None:
        self.url = url
        self.timeout = timeout

    async def send(self, payload: dict[str, Any]) -> None:
        mensaje = DiscordBackend._render(payload).replace("**", "*")
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                self.url,
                json={"text": mensaje},
                headers={"Content-Type": "application/json"},
            )
            response.raise_for_status()


class TelegramBackend(NotificationBackend):
    """Envía mensajes a través de la API de bots de Telegram."""

    def __init__(self, token: str, chat_id: str, timeout: float = 10.0) -> None:
        self.token = token
        self.chat_id = chat_id
        self.timeout = timeout

    async def send(self, payload: dict[str, Any]) -> None:
        url = f"https://api.telegram.org/bot{self.token}/sendMessage"
        mensaje = DiscordBackend._render(payload)
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                url,
                data={
                    "chat_id": self.chat_id,
                    "text": mensaje,
                    "parse_mode": "Markdown",
                },
            )
            response.raise_for_status()


class NotificationService:
    """Fachada para enviar notificaciones del sistema."""

    VERSION = __version__

    def __init__(self, backend: NotificationBackend | None = None) -> None:
        if backend is not None:
            self.backend = backend
        else:
            try:
                self.backend = _backend_desde_env()
            except NotificationError as exc:
                logger.warning(
                    "No se pudo inicializar backend de notificaciones (%s); usando NoopBackend.",
                    exc,
                )
                self.backend = NoopBackend()

    async def notify(
        self,
        *,
        evento: str,
        razon: str,
        proyecto: str | None = None,
        arco: str | None = None,
        capitulo: str | None = None,
        modo: str | None = None,
    ) -> None:
        """Envía una notificación de forma asíncrona y no bloqueante."""
        payload: dict[str, Any] = {
            "version": self.VERSION,
            "timestamp": datetime.now(UTC).isoformat(),
            "evento": evento,
            "razon": razon,
            "proyecto": proyecto,
            "arco": arco,
            "capitulo": capitulo,
            "modo": modo,
        }
        try:
            await self.backend.send(payload)
            logger.info("Notificación enviada: %s", evento)
        except Exception as exc:
            # Nunca se debe romper el pipeline por un fallo de notificación.
            logger.warning("No se pudo enviar notificación (%s): %s", evento, exc)


def _backend_desde_env() -> NotificationBackend:
    """Construye el backend apropiado desde variables de entorno."""
    provider = os.getenv("MORGENSTERN_NOTIFY_PROVIDER", "noop").lower()
    timeout = float(os.getenv("MORGENSTERN_NOTIFY_TIMEOUT_SECONDS", "10.0"))

    if provider == "noop":
        return NoopBackend()

    if provider == "webhook":
        url = os.getenv("MORGENSTERN_NOTIFY_URL", "")
        if not url:
            raise NotificationError("MORGENSTERN_NOTIFY_URL es obligatorio con provider=webhook")
        url = validar_url_http(url)
        return WebhookBackend(url, timeout=timeout)

    if provider in {"discord", "slack"}:
        url = os.getenv("MORGENSTERN_NOTIFY_URL", "")
        if not url:
            raise NotificationError(
                f"MORGENSTERN_NOTIFY_URL es obligatorio con provider={provider}"
            )
        url = validar_url_http(url)
        if provider == "discord":
            return DiscordBackend(url, timeout=timeout)
        return SlackBackend(url, timeout=timeout)

    if provider == "telegram":
        token = os.getenv("MORGENSTERN_NOTIFY_TOKEN", "")
        chat_id = os.getenv("MORGENSTERN_NOTIFY_CHAT_ID", "")
        if not token or not chat_id:
            raise NotificationError(
                "MORGENSTERN_NOTIFY_TOKEN y MORGENSTERN_NOTIFY_CHAT_ID son obligatorios"
            )
        return TelegramBackend(token, chat_id, timeout=timeout)

    raise NotificationError(f"Proveedor de notificaciones desconocido: {provider}")
