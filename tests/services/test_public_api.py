"""Contrato de API pública de `herramientas.services`.

Cada símbolo exportado debe ser importable y no `None`. Este test evita que
un refactor interno rompa accidentalmente la fachada pública.
"""

from __future__ import annotations

import pytest

from herramientas import services

# Símbolos que la API pública garantiza. Se actualiza cuando se añaden
# nuevas capacidades al motor.
PUBLIC_SYMBOLS: list[str] = [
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


def test_all_exports_present() -> None:
    """Cada símbolo público existe en services.__all__."""
    for name in PUBLIC_SYMBOLS:
        assert name in services.__all__, f"{name} no está en services.__all__"


@pytest.mark.parametrize("name", PUBLIC_SYMBOLS)
def test_public_symbol_importable(name: str) -> None:
    """Cada símbolo público es importable y no es None."""
    obj = getattr(services, name, None)
    assert obj is not None, f"services.{name} es None o no existe"


def test_all_matches_public_symbols() -> None:
    """services.__all__ no contiene símbolos no documentados en este test."""
    extra = set(services.__all__) - set(PUBLIC_SYMBOLS)
    assert not extra, (
        f"services.__all__ tiene símbolos no verificados por este test: {extra}. "
        "Actualiza PUBLIC_SYMBOLS en tests/services/test_public_api.py"
    )
