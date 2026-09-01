"""Modelos de datos locales del CLI conversacional."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any


class TodoStatus(Enum):
    """Estado de una tarea del TODO list."""

    ACTIVE = "active"
    DONE = "done"
    FAILED = "failed"
    PENDING = "pending"


@dataclass
class TodoItem:
    """Tarea visual del TODO list."""

    id: str
    text: str
    status: TodoStatus = TodoStatus.PENDING
    created_at: datetime = field(default_factory=datetime.now)
    metadata: dict[str, Any] = field(default_factory=dict)

    def mark_active(self) -> None:
        self.status = TodoStatus.ACTIVE

    def mark_done(self) -> None:
        self.status = TodoStatus.DONE

    def mark_failed(self) -> None:
        self.status = TodoStatus.FAILED
