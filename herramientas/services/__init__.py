"""Capa de servicios de aplicación de MORGENSTERN.

Este paquete es la API pública del motor. El código cliente debe importar
desde aquí en lugar de desde submódulos internos, para que los refactors de
la capa de servicios no rompan callers externos.
"""

from herramientas.services.agent_loop import (
    AgentLoop,
    AgentLoopError,
    AgentResult,
    extraer_comando_jaula,
)
from herramientas.services.application_service import ApplicationService, ApplicationServiceError
from herramientas.services.artifact_service import (
    ArtifactService,
    ArtifactServiceError,
    siguiente_version_texto,
    ultima_version_texto,
    versiones_texto,
)
from herramientas.services.autopilot_planner import AutopilotPlanner, AutopilotPlannerMock
from herramientas.services.autopilot_worker import AutopilotHaltedError, AutopilotWorker
from herramientas.services.budget_guard import BudgetExceededError, BudgetGuard
from herramientas.services.canon_guard import (
    CanonGuard,
    CanonIndex,
    preauditar_capitulo,
    preauditar_nivel,
)
from herramientas.services.context_builder import ContextBuilder
from herramientas.services.context_retriever import ContextRetriever, RetrievalResult
from herramientas.services.context_shield import ContextShield
from herramientas.services.cost_matrix import (
    MATRIZ_COSTES_LLM,
    calcular_coste_exacto,
    listar_modelos_con_costes,
)
from herramientas.services.dashboard_service import (
    DashboardService,
    DashboardServiceError,
)
from herramientas.services.delivery_pipeline import DeliveryPipeline, DeliveryPipelineError
from herramientas.services.embedding_client import EmbeddingClient, EmbeddingClientError
from herramientas.services.git_checkpoint import (
    GitCheckpointError,
    GitCheckpointService,
)
from herramientas.services.lock_manager import (
    ProjectLock,
    ProjectLockError,
    lock_estado_vuelo,
    lock_manifest,
    lock_nivel,
    lock_proyecto,
    lock_tareas,
)
from herramientas.services.manifest_manager import ManifestManager
from herramientas.services.memory_compactor import CompactResult, MemoryCompactor
from herramientas.services.models import (
    Artifact,
    Chunk,
    CostSnapshot,
    DistributionManifest,
    EmbeddingIndex,
    HumanConfirmationRequiredError,
    Task,
    TaskStatus,
    ValidationResult,
)
from herramientas.services.multi_agent_audit import (
    MultiAgentAuditError,
    MultiAgentAuditor,
    MultiAgentAuditResult,
    SpecialistVerdict,
)
from herramientas.services.notification_service import (
    DiscordBackend,
    NoopBackend,
    NotificationBackend,
    NotificationError,
    NotificationService,
    SlackBackend,
    TelegramBackend,
    WebhookBackend,
)
from herramientas.services.patch_agent import PatchAgent, PatchAgentError
from herramientas.services.rate_limiter import RateLimiter
from herramientas.services.reasoning_cost_tracker import ReasoningCostTracker
from herramientas.services.slash_command_dispatcher import SlashCommandDispatcher
from herramientas.services.state_machine import FlightMode, StateMachine
from herramientas.services.streaming_circuit_breaker import (
    StreamingBudgetExceededError,
    StreamingCircuitBreaker,
)
from herramientas.services.structure_service import StructureService
from herramientas.services.task_registry import TaskRegistry, TaskRegistryError
from herramientas.services.telemetry import (
    JsonFormatter,
    TelemetryCollector,
    configurar_logging_json,
    get_collector,
)
from herramientas.services.tooling import ToolRegistry, ToolRegistryError, ToolSecurityError
from herramientas.services.vector_store import (
    VectorStore,
    VectorStoreError,
    vector_store_disponible,
)
from herramientas.services.work_schema import (
    DEFAULT_SCHEMA,
    WORK_SCHEMAS,
    WorkSchema,
    cargar_esquema_proyecto,
    listar_esquemas,
    prompt_key_para_esquema,
)

__all__ = [
    "AgentLoop",
    "AgentLoopError",
    "AgentResult",
    "ApplicationService",
    "ApplicationServiceError",
    "Artifact",
    "ArtifactService",
    "ArtifactServiceError",
    "AutopilotHaltedError",
    "AutopilotPlanner",
    "AutopilotPlannerMock",
    "AutopilotWorker",
    "BudgetExceededError",
    "BudgetGuard",
    "CanonGuard",
    "CanonIndex",
    "Chunk",
    "CompactResult",
    "ContextBuilder",
    "ContextRetriever",
    "ContextShield",
    "CostSnapshot",
    "DashboardService",
    "DashboardServiceError",
    "DEFAULT_SCHEMA",
    "DeliveryPipeline",
    "DeliveryPipelineError",
    "DiscordBackend",
    "DistributionManifest",
    "EmbeddingClient",
    "EmbeddingClientError",
    "EmbeddingIndex",
    "FlightMode",
    "GitCheckpointError",
    "GitCheckpointService",
    "HumanConfirmationRequiredError",
    "JsonFormatter",
    "MATRIZ_COSTES_LLM",
    "ManifestManager",
    "MemoryCompactor",
    "MultiAgentAuditError",
    "MultiAgentAuditResult",
    "MultiAgentAuditor",
    "NoopBackend",
    "NotificationBackend",
    "NotificationError",
    "NotificationService",
    "PatchAgent",
    "PatchAgentError",
    "preauditar_capitulo",
    "preauditar_nivel",
    "ProjectLock",
    "ProjectLockError",
    "prompt_key_para_esquema",
    "RateLimiter",
    "ReasoningCostTracker",
    "RetrievalResult",
    "SlashCommandDispatcher",
    "SlackBackend",
    "SpecialistVerdict",
    "StateMachine",
    "StreamingBudgetExceededError",
    "StreamingCircuitBreaker",
    "StructureService",
    "Task",
    "TaskRegistry",
    "TaskRegistryError",
    "TaskStatus",
    "TelemetryCollector",
    "ValidationResult",
    "TelegramBackend",
    "ToolRegistry",
    "ToolRegistryError",
    "ToolSecurityError",
    "VectorStore",
    "VectorStoreError",
    "WORK_SCHEMAS",
    "WebhookBackend",
    "WorkSchema",
    "calcular_coste_exacto",
    "cargar_esquema_proyecto",
    "configurar_logging_json",
    "extraer_comando_jaula",
    "get_collector",
    "listar_esquemas",
    "listar_modelos_con_costes",
    "lock_estado_vuelo",
    "lock_manifest",
    "lock_nivel",
    "lock_proyecto",
    "lock_tareas",
    "siguiente_version_texto",
    "ultima_version_texto",
    "vector_store_disponible",
    "versiones_texto",
]
