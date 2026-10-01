"""API pública de servicios, cargada bajo demanda.

Importar rutas, esquemas o artefactos no debe iniciar los SDKs de proveedores,
NumPy ni los pipelines multimedia. Los símbolos públicos conservan su contrato.
"""

from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from herramientas.services.agent_loop import (
        AgentLoop,
        AgentLoopError,
        AgentResult,
        extraer_comando_jaula,
    )
    from herramientas.services.application_service import (
        ApplicationService,
        ApplicationServiceError,
    )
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

_EXPORTS = {
    "AgentLoop": "herramientas.services.agent_loop",
    "AgentLoopError": "herramientas.services.agent_loop",
    "AgentResult": "herramientas.services.agent_loop",
    "ApplicationService": "herramientas.services.application_service",
    "ApplicationServiceError": "herramientas.services.application_service",
    "Artifact": "herramientas.services.models",
    "ArtifactService": "herramientas.services.artifact_service",
    "ArtifactServiceError": "herramientas.services.artifact_service",
    "AutopilotHaltedError": "herramientas.services.autopilot_worker",
    "AutopilotPlanner": "herramientas.services.autopilot_planner",
    "AutopilotPlannerMock": "herramientas.services.autopilot_planner",
    "AutopilotWorker": "herramientas.services.autopilot_worker",
    "BudgetExceededError": "herramientas.services.budget_guard",
    "BudgetGuard": "herramientas.services.budget_guard",
    "CanonGuard": "herramientas.services.canon_guard",
    "CanonIndex": "herramientas.services.canon_guard",
    "Chunk": "herramientas.services.models",
    "CompactResult": "herramientas.services.memory_compactor",
    "ContextBuilder": "herramientas.services.context_builder",
    "ContextRetriever": "herramientas.services.context_retriever",
    "ContextShield": "herramientas.services.context_shield",
    "CostSnapshot": "herramientas.services.models",
    "DEFAULT_SCHEMA": "herramientas.services.work_schema",
    "DashboardService": "herramientas.services.dashboard_service",
    "DashboardServiceError": "herramientas.services.dashboard_service",
    "DeliveryPipeline": "herramientas.services.delivery_pipeline",
    "DeliveryPipelineError": "herramientas.services.delivery_pipeline",
    "DiscordBackend": "herramientas.services.notification_service",
    "DistributionManifest": "herramientas.services.models",
    "EmbeddingClient": "herramientas.services.embedding_client",
    "EmbeddingClientError": "herramientas.services.embedding_client",
    "EmbeddingIndex": "herramientas.services.models",
    "FlightMode": "herramientas.services.state_machine",
    "GitCheckpointError": "herramientas.services.git_checkpoint",
    "GitCheckpointService": "herramientas.services.git_checkpoint",
    "HumanConfirmationRequiredError": "herramientas.services.models",
    "JsonFormatter": "herramientas.services.telemetry",
    "MATRIZ_COSTES_LLM": "herramientas.services.cost_matrix",
    "ManifestManager": "herramientas.services.manifest_manager",
    "MemoryCompactor": "herramientas.services.memory_compactor",
    "MultiAgentAuditError": "herramientas.services.multi_agent_audit",
    "MultiAgentAuditResult": "herramientas.services.multi_agent_audit",
    "MultiAgentAuditor": "herramientas.services.multi_agent_audit",
    "NoopBackend": "herramientas.services.notification_service",
    "NotificationBackend": "herramientas.services.notification_service",
    "NotificationError": "herramientas.services.notification_service",
    "NotificationService": "herramientas.services.notification_service",
    "PatchAgent": "herramientas.services.patch_agent",
    "PatchAgentError": "herramientas.services.patch_agent",
    "ProjectLock": "herramientas.services.lock_manager",
    "ProjectLockError": "herramientas.services.lock_manager",
    "RateLimiter": "herramientas.services.rate_limiter",
    "ReasoningCostTracker": "herramientas.services.reasoning_cost_tracker",
    "RetrievalResult": "herramientas.services.context_retriever",
    "SlackBackend": "herramientas.services.notification_service",
    "SlashCommandDispatcher": "herramientas.services.slash_command_dispatcher",
    "SpecialistVerdict": "herramientas.services.multi_agent_audit",
    "StateMachine": "herramientas.services.state_machine",
    "StreamingBudgetExceededError": "herramientas.services.streaming_circuit_breaker",
    "StreamingCircuitBreaker": "herramientas.services.streaming_circuit_breaker",
    "StructureService": "herramientas.services.structure_service",
    "Task": "herramientas.services.models",
    "TaskRegistry": "herramientas.services.task_registry",
    "TaskRegistryError": "herramientas.services.task_registry",
    "TaskStatus": "herramientas.services.models",
    "TelegramBackend": "herramientas.services.notification_service",
    "TelemetryCollector": "herramientas.services.telemetry",
    "ToolRegistry": "herramientas.services.tooling",
    "ToolRegistryError": "herramientas.services.tooling",
    "ToolSecurityError": "herramientas.services.tooling",
    "ValidationResult": "herramientas.services.models",
    "VectorStore": "herramientas.services.vector_store",
    "VectorStoreError": "herramientas.services.vector_store",
    "WORK_SCHEMAS": "herramientas.services.work_schema",
    "WebhookBackend": "herramientas.services.notification_service",
    "WorkSchema": "herramientas.services.work_schema",
    "calcular_coste_exacto": "herramientas.services.cost_matrix",
    "cargar_esquema_proyecto": "herramientas.services.work_schema",
    "configurar_logging_json": "herramientas.services.telemetry",
    "extraer_comando_jaula": "herramientas.services.agent_loop",
    "get_collector": "herramientas.services.telemetry",
    "listar_esquemas": "herramientas.services.work_schema",
    "listar_modelos_con_costes": "herramientas.services.cost_matrix",
    "lock_estado_vuelo": "herramientas.services.lock_manager",
    "lock_manifest": "herramientas.services.lock_manager",
    "lock_nivel": "herramientas.services.lock_manager",
    "lock_proyecto": "herramientas.services.lock_manager",
    "lock_tareas": "herramientas.services.lock_manager",
    "preauditar_capitulo": "herramientas.services.canon_guard",
    "preauditar_nivel": "herramientas.services.canon_guard",
    "prompt_key_para_esquema": "herramientas.services.work_schema",
    "siguiente_version_texto": "herramientas.services.artifact_service",
    "ultima_version_texto": "herramientas.services.artifact_service",
    "vector_store_disponible": "herramientas.services.vector_store",
    "versiones_texto": "herramientas.services.artifact_service",
}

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


def __getattr__(name: str) -> Any:
    """Carga una exportación una sola vez sin alterar su identidad pública."""
    module = _EXPORTS.get(name)
    if module is None:
        raise AttributeError(f"{__name__} no exporta {name!r}")
    value = getattr(import_module(module), name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    """Expone los símbolos diferidos a introspección y autocompletado."""
    return sorted(set(globals()) | set(__all__))
