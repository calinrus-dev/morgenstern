"""
Modelos de datos compartidos por los servicios de MORGENSTERN.

Estos DTOs desacoplan la interfaz de usuario del motor de producción.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from pathlib import Path
from typing import Any


class TaskStatus(Enum):
    """Estados posibles de una tarea en el registro de producción."""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class Task:
    """Una tarea de producción propuesta o en ejecución.

    El nivel de la obra se identifica mediante ``slugs`` (tupla de slugs de
    contenedores desde la raíz hasta la hoja). Los campos ``arco`` y
    ``capitulo`` se mantienen como propiedades de compatibilidad para
    esquemas de novela.
    """

    id: str
    proyecto: str
    slugs: tuple[str, ...]
    modo: str
    descripcion: str = ""
    status: TaskStatus = TaskStatus.PENDING
    creada: datetime = field(default_factory=lambda: datetime.now(UTC))
    metadata: dict[str, Any] = field(default_factory=dict)
    negative_constraints: list[str] = field(default_factory=list)
    temperatura: float | None = None
    prioridad: int = 0

    @property
    def arco(self) -> str:
        """Primer slug; para novelas es el arco."""
        return self.slugs[0] if self.slugs else ""

    @property
    def capitulo(self) -> str:
        """Último slug; para novelas es el capítulo."""
        return self.slugs[-1] if self.slugs else ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "proyecto": self.proyecto,
            "slugs": list(self.slugs),
            "arco": self.arco,
            "capitulo": self.capitulo,
            "modo": self.modo,
            "descripcion": self.descripcion,
            "status": self.status.value,
            "creada": self.creada.isoformat(),
            "metadata": self.metadata,
            "negative_constraints": self.negative_constraints,
            "temperatura": self.temperatura,
            "prioridad": self.prioridad,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Task:
        slugs = (
            tuple(data["slugs"])
            if "slugs" in data
            # Compatibilidad con JSON antiguo (novela de dos niveles).
            else (data["arco"], data["capitulo"])
        )
        return cls(
            id=data["id"],
            proyecto=data["proyecto"],
            slugs=slugs,
            modo=data["modo"],
            descripcion=data.get("descripcion", ""),
            status=TaskStatus(data.get("status", "pending")),
            creada=datetime.fromisoformat(data["creada"]),
            metadata=data.get("metadata", {}),
            negative_constraints=list(data.get("negative_constraints", [])),
            temperatura=data.get("temperatura"),
            prioridad=data.get("prioridad", 0),
        )


@dataclass
class Artifact:
    """Representa un artefacto generado en la zona de aislamiento (staging).

    El nivel de la obra se identifica mediante ``slugs``. Los campos
    ``arco`` y ``capitulo`` se mantienen como propiedades de compatibilidad.
    """

    task_id: str
    proyecto: str
    slugs: tuple[str, ...]
    tipo: str
    ruta_staging: Path
    ruta_diff: Path | None
    ruta_meta: Path
    coste_usd: float = 0.0
    tokens_in: int = 0
    tokens_out: int = 0
    tokens_reasoning: int = 0
    aceptado: bool | None = None

    @property
    def arco(self) -> str:
        return self.slugs[0] if self.slugs else ""

    @property
    def capitulo(self) -> str:
        return self.slugs[-1] if self.slugs else ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "proyecto": self.proyecto,
            "slugs": list(self.slugs),
            "arco": self.arco,
            "capitulo": self.capitulo,
            "tipo": self.tipo,
            "ruta_staging": str(self.ruta_staging),
            "ruta_diff": str(self.ruta_diff) if self.ruta_diff else None,
            "ruta_meta": str(self.ruta_meta),
            "coste_usd": self.coste_usd,
            "tokens_in": self.tokens_in,
            "tokens_out": self.tokens_out,
            "tokens_reasoning": self.tokens_reasoning,
            "aceptado": self.aceptado,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Artifact:
        slugs = (
            tuple(data["slugs"])
            if "slugs" in data
            else (data["arco"], data["capitulo"])
        )
        return cls(
            task_id=data["task_id"],
            proyecto=data["proyecto"],
            slugs=slugs,
            tipo=data["tipo"],
            ruta_staging=Path(data["ruta_staging"]),
            ruta_diff=Path(data["ruta_diff"]) if data.get("ruta_diff") else None,
            ruta_meta=Path(data["ruta_meta"]),
            coste_usd=data.get("coste_usd", 0.0),
            tokens_in=data.get("tokens_in", 0),
            tokens_out=data.get("tokens_out", 0),
            tokens_reasoning=data.get("tokens_reasoning", 0),
            aceptado=data.get("aceptado"),
        )


@dataclass
class CostSnapshot:
    """Instantánea de costes y tokens de una sesión o llamada."""

    tokens_entrada: int = 0
    tokens_salida: int = 0
    tokens_razonamiento: int = 0
    dinero_quemado_usd: float = 0.0
    iteraciones: int = 0
    presupuesto_usd: float | None = None

    @property
    def tokens_total(self) -> int:
        return self.tokens_entrada + self.tokens_salida

    def agregar(
        self,
        tokens_in: int,
        tokens_out: int,
        coste_usd: float,
        tokens_reasoning: int = 0,
    ) -> None:
        self.tokens_entrada += tokens_in
        self.tokens_salida += tokens_out
        self.tokens_razonamiento += tokens_reasoning
        self.dinero_quemado_usd += coste_usd
        self.iteraciones += 1

    def porcentaje_presupuesto(self) -> float:
        if not self.presupuesto_usd or self.presupuesto_usd <= 0:
            return 0.0
        return min(100.0, (self.dinero_quemado_usd / self.presupuesto_usd) * 100)


class HumanConfirmationRequiredError(Exception):
    """El agente necesita aprobación humana antes de continuar.

    Se lanza desde una tool cuando va a realizar una acción destructiva o de
    escritura (p. ej. crear un artefacto). La UI captura la excepción y pide
    confirmación al usuario sin bloquear el bucle de eventos.
    """

    def __init__(
        self,
        tool_name: str,
        task_id: str,
        preview: str,
        cost_snapshot: CostSnapshot | None = None,
        arguments: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(f"Se requiere confirmación para '{tool_name}' sobre '{task_id}'")
        self.tool_name = tool_name
        self.task_id = task_id
        self.preview = preview
        self.cost_snapshot = cost_snapshot or CostSnapshot()
        self.arguments = arguments or {}


@dataclass
class Chunk:
    """Fragmento indexable de un documento del proyecto."""

    ruta: str
    seccion: str
    offset: int
    texto: str
    hash_sha256: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "ruta": self.ruta,
            "seccion": self.seccion,
            "offset": self.offset,
            "texto": self.texto,
            "hash_sha256": self.hash_sha256,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Chunk:
        return cls(
            ruta=data["ruta"],
            seccion=data.get("seccion", ""),
            offset=data.get("offset", 0),
            texto=data["texto"],
            hash_sha256=data.get("hash_sha256", ""),
        )


@dataclass
class EmbeddingIndex:
    """Índice de embeddings persistente para recuperación semántica."""

    modelo: str
    chunks: list[Chunk]
    embeddings: list[list[float]]
    creado: datetime = field(default_factory=lambda: datetime.now(UTC))

    def to_dict(self) -> dict[str, Any]:
        return {
            "modelo": self.modelo,
            "chunks": [c.to_dict() for c in self.chunks],
            "embeddings": self.embeddings,
            "creado": self.creado.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EmbeddingIndex:
        return cls(
            modelo=data["modelo"],
            chunks=[Chunk.from_dict(c) for c in data.get("chunks", [])],
            embeddings=data.get("embeddings", []),
            creado=datetime.fromisoformat(data["creado"]),
        )


@dataclass
class ValidationResult:
    """Resultado estructurado de una validación de capítulo."""

    ok: bool
    fallos: list[str] = field(default_factory=list)
    estado: dict[str, Any] = field(default_factory=dict)

    def __bool__(self) -> bool:
        return self.ok


@dataclass
class DistributionManifest:
    """Manifiesto de hashes para exportación incremental."""

    hash_por_nivel: dict[str, str]
    hash_audio: str | None = None
    hash_video: str | None = None
    hash_epub: str | None = None
    grafo_dependencias: dict[str, list[str]] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))
    hash_archivo_epub: str | None = None

    @property
    def hash_por_capitulo(self) -> dict[str, str]:
        """Alias de compatibilidad para consumidores legacy."""
        return self.hash_por_nivel

    def to_dict(self) -> dict[str, Any]:
        return {
            "hash_por_nivel": self.hash_por_nivel,
            "hash_audio": self.hash_audio,
            "hash_video": self.hash_video,
            "hash_epub": self.hash_epub,
            "hash_archivo_epub": self.hash_archivo_epub,
            "grafo_dependencias": self.grafo_dependencias,
            "timestamp": self.timestamp.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DistributionManifest:
        hash_nivel = data.get("hash_por_nivel") or data.get("hash_por_capitulo", {})
        return cls(
            hash_por_nivel=dict(hash_nivel),
            hash_audio=data.get("hash_audio"),
            hash_video=data.get("hash_video"),
            hash_epub=data.get("hash_epub"),
            hash_archivo_epub=data.get("hash_archivo_epub"),
            grafo_dependencias=dict(data.get("grafo_dependencias", {})),
            timestamp=datetime.fromisoformat(data.get("timestamp", datetime.now(UTC).isoformat())),
        )
