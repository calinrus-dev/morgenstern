"""
Worker asíncrono del piloto automático de MORGENSTERN.

Desacopla la lógica de vuelo automático de la TUI. Consume tareas aprobadas
 del TaskRegistry, genera borradores, audita y aplica artefactos mientras el
modo de vuelo sea AUTO_RUNNING.
"""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from herramientas.api_client import MockLLMClient, crear_cliente_llm
from herramientas.services.artifact_service import ArtifactService
from herramientas.services.budget_guard import BudgetExceededError
from herramientas.services.canon_guard import preauditar_capitulo
from herramientas.services.models import Task
from herramientas.services.multi_agent_audit import MultiAgentAuditor
from herramientas.services.notification_service import NotificationService
from herramientas.services.patch_agent import PatchAgent, PatchAgentError
from herramientas.services.state_machine import FlightMode, StateMachine
from herramientas.services.task_registry import TaskRegistry
from herramientas.services.tool_registry import ToolRegistry

logger = logging.getLogger("morgenstern.autopilot")


class AutopilotHaltedError(Exception):
    """El worker se detuvo por freno de emergencia o por fallos de autovalidación."""


class AutopilotWorker:
    """Bucle consumidor desatendido para producción automática de capítulos."""

    def __init__(
        self,
        state_machine: StateMachine,
        task_registry: TaskRegistry,
        artifact_service: ArtifactService,
        tool_registry: ToolRegistry,
        generar_borrador: Callable[[Task], Awaitable[Any]],
        *,
        max_intentos: int = 3,
        max_tareas: int | None = None,
        on_log: Callable[[str], None] | None = None,
        on_notify: Callable[[str, str], None] | None = None,
        notification_service: NotificationService | None = None,
        patch_agent: PatchAgent | None = None,
    ) -> None:
        self.state_machine = state_machine
        self.task_registry = task_registry
        self.artifact_service = artifact_service
        self.tool_registry = tool_registry
        self.generar_borrador = generar_borrador
        self.max_intentos = max(1, max_intentos)
        self.max_tareas = max_tareas
        self._on_log = on_log
        self._on_notify = on_notify
        self.notification_service = notification_service or NotificationService()
        self.patch_agent = patch_agent or self._crear_patch_agent_por_defecto()
        self._detener_suave: bool = False

    @staticmethod
    def _crear_patch_agent_por_defecto() -> PatchAgent:
        """Crea un PatchAgent con un cliente real si es posible; si no, con mock."""
        try:
            return PatchAgent(crear_cliente_llm())
        except Exception as exc:
            logger.warning("No se pudo crear cliente LLM para PatchAgent: %s", exc)
            return PatchAgent(MockLLMClient())

    async def run(self) -> None:
        """Bucle que consume la cola de tareas hasta que se detenga o se agote el límite."""
        self._detener_suave = False
        tareas_procesadas = 0
        while self.state_machine.modo_actual == FlightMode.AUTO_RUNNING and not self._detener_suave:
            if self.max_tareas is not None and tareas_procesadas >= self.max_tareas:
                self._log(f"Límite de {self.max_tareas} tareas alcanzado. Finalizando auto.")
                self.state_machine.cambiar_modo(FlightMode.MANUAL)
                break

            tarea = self.task_registry.obtener_siguiente_tarea_aprobada()
            if tarea is None:
                self._log("Cola de tareas vacía. Finalizando piloto automático.")
                self.state_machine.cambiar_modo(FlightMode.MANUAL)
                break

            await self._procesar_tarea(tarea)
            tareas_procesadas += 1

    def detener(self) -> None:
        """Solicita la parada suave del worker en la siguiente iteración."""
        self._detener_suave = True

    async def _procesar_tarea(self, tarea: Task) -> None:
        """Ejecuta una tarea con reintentos, auditoría y aplicación automática."""
        self.task_registry.marcar_corriendo(tarea.id)
        self._log(f"[Auto] Iniciando {tarea.id}")

        for intento in range(1, self.max_intentos + 1):
            try:
                artefacto = await self._generar_y_staging(tarea)
                ruta_texto = Path(artefacto.ruta_staging) / "texto.md"
                contenido = ruta_texto.read_text(encoding="utf-8")

                # Pre-auditoría canónica rápida y offline.
                if os.getenv("MORGENSTERN_USE_CANON_GUARD", "").lower() == "true":
                    canon_report = preauditar_capitulo(
                        tarea.proyecto, tarea.arco, tarea.capitulo, contenido
                    )
                    if not canon_report.ok:
                        fallos_canon = [
                            f"[{f.tipo}] {f.descripcion} (fuente: {f.fuente})"
                            for f in canon_report.fallos
                        ]
                        tarea.metadata["ultimos_fallos"] = fallos_canon
                        tarea.metadata["canon_faults"] = canon_report.to_dict()["fallos"]
                        self._log(f"[Auto] Canon Guard rechazó {tarea.id}: {fallos_canon}")
                        audit_ok = False
                    else:
                        audit_ok = await self._auditar_tarea(tarea, contenido)
                else:
                    audit_ok = await self._auditar_tarea(tarea, contenido)

                if audit_ok:
                    self.artifact_service.aplicar(artefacto.task_id)
                    self.task_registry.marcar_completada(tarea.id)
                    self._notify(f"Tarea {tarea.id} completada.", "Auto")
                    self._log(f"[Auto] {tarea.id} completada y aplicada.")
                    return

                fallos = tarea.metadata.get("ultimos_fallos", []) or []
                self._log(
                    f"[Auto] Auditoría rechazó {tarea.id} (intento {intento}/{self.max_intentos})."
                )

                # Primer rechazo: intentar corrección quirúrgica con PatchAgent.
                if intento == 1:
                    parcheado = await self._intentar_parche(tarea, artefacto, contenido, fallos)
                    if parcheado:
                        self.artifact_service.aplicar(artefacto.task_id)
                        self.task_registry.marcar_completada(tarea.id)
                        self._notify(f"Tarea {tarea.id} completada con parche.", "Auto")
                        self._log(f"[Auto] {tarea.id} curado con parche y aplicado.")
                        return

                # Segundo rechazo: ajustar temperatura y constraints negativos.
                if intento == 2:
                    self._ajustar_parametros_tras_rechazo(tarea, fallos)

                self.state_machine.registrar_fallo_autovalidacion()
                if self.state_machine.modo_actual == FlightMode.AUTO_HALTED:
                    self.task_registry.marcar_fallida(tarea.id)
                    razon = f"{tarea.id} falló autovalidación {self.max_intentos} veces."
                    await self._notify_halt("AUTO_HALTED", razon, tarea)
                    raise AutopilotHaltedError(razon)

            except AutopilotHaltedError:
                raise
            except BudgetExceededError as exc:
                self.task_registry.marcar_fallida(tarea.id)
                self.state_machine.mutar_a_auto_halted(str(exc))
                await self._notify_halt("AUTO_HALTED", str(exc), tarea)
                raise AutopilotHaltedError(str(exc)) from exc
            except Exception as exc:
                self._log(f"[Auto] Error en {tarea.id} intento {intento}: {exc}")
                if intento == self.max_intentos:
                    self.task_registry.marcar_fallida(tarea.id)
                    self.state_machine.mutar_a_auto_halted(str(exc))
                    razon = f"{tarea.id} falló tras {self.max_intentos} intentos: {exc}"
                    await self._notify_halt("AUTO_HALTED", razon, tarea)
                    raise AutopilotHaltedError(razon) from exc

            await asyncio.sleep(0.1)

    async def _notify_halt(self, evento: str, razon: str, tarea: Task | None = None) -> None:
        """Envía una alerta de freno de emergencia sin bloquear el worker."""
        await self.notification_service.notify(
            evento=evento,
            razon=razon,
            proyecto=tarea.proyecto if tarea else None,
            arco=tarea.arco if tarea else None,
            capitulo=tarea.capitulo if tarea else None,
            modo="auto",
        )

    async def _intentar_parche(
        self, tarea: Task, artefacto: Any, contenido: str, fallos: list[str]
    ) -> bool:
        """Intenta corregir el borrador mediante un parche quirúrgico y re-audita."""
        if not fallos:
            self._log(f"[Auto] No hay fallos registrados para parchear {tarea.id}.")
            return False

        try:
            parche = await self.patch_agent.generar_parche(
                contenido,
                fallos,
                contexto_canon=tarea.metadata.get("contexto_canon"),
            )
            texto_parcheado = self.patch_agent.aplicar_parche(contenido, parche)
        except PatchAgentError as exc:
            self._log(f"[Auto] PatchAgent no pudo generar/aplicar parche: {exc}")
            return False

        ruta_texto = Path(artefacto.ruta_staging) / "texto.md"
        ruta_texto.write_text(texto_parcheado, encoding="utf-8")
        self._log(
            f"[Auto] Parche aplicado a {tarea.id}: {parche.get('justificacion', '')}"
        )

        reaudit_ok = await self._auditar_tarea(tarea, texto_parcheado)
        if reaudit_ok:
            return True

        self._log(f"[Auto] Re-auditoría rechazó el parche en {tarea.id}.")
        return False

    def _ajustar_parametros_tras_rechazo(self, tarea: Task, fallos: list[str]) -> None:
        """Baja la creatividad y fija constraints negativos para el siguiente intento."""
        tarea.temperatura = min(tarea.temperatura or 1.0, 0.5)
        for fallo in fallos:
            if fallo and fallo not in tarea.negative_constraints:
                tarea.negative_constraints.append(fallo)
        self._log(
            f"[Auto] Ajustando {tarea.id}: temperatura={tarea.temperatura}, "
            f"constraints={tarea.negative_constraints}"
        )

    async def _generar_y_staging(self, tarea: Task) -> Any:
        """Genera el borrador y lo deposita en staging como artefacto."""
        respuesta = await self.generar_borrador(tarea)
        contenido = respuesta.texto if hasattr(respuesta, "texto") else str(respuesta)
        tokens_in = getattr(respuesta, "tokens_entrada", 0)
        tokens_out = getattr(respuesta, "tokens_salida", 0)

        artefacto = self.artifact_service.crear_artefacto(
            arco=tarea.arco,
            capitulo=tarea.capitulo,
            tipo="redaccion",
            contenido=contenido,
            coste_usd=0.0,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
        )
        return artefacto

    async def _auditar_tarea(self, tarea: Task, contenido: str) -> bool:
        """Audita el capítulo usando auditoría clásica o panel multi-agente."""
        if os.getenv("MORGENSTERN_USE_MULTI_AGENT_AUDIT", "").lower() == "true":
            return await self._auditar_tarea_multi_agente(tarea, contenido)

        resultado = await self.tool_registry.execute(
            "audit",
            {"proyecto": tarea.proyecto, "arco": tarea.arco, "capitulo": tarea.capitulo},
        )
        if not resultado.get("ok"):
            self._log(f"[Auto] Auditoría devolvió error: {resultado.get('error')}")
            tarea.metadata["ultimos_fallos"] = [resultado.get("error", "error de auditoría")]
            return False

        audit_data = resultado.get("resultado", {})
        valido = bool(audit_data.get("valido", False))
        tarea.metadata["ultimos_fallos"] = list(audit_data.get("fallos", [])) if not valido else []
        return valido

    async def _auditar_tarea_multi_agente(self, tarea: Task, contenido: str) -> bool:
        """Ejecuta el panel de especialistas y registra el veredicto."""
        try:
            llm_client = crear_cliente_llm()
        except Exception as exc:
            self._log(f"[Auto] No se pudo crear cliente LLM para auditoría: {exc}")
            return False

        auditor = MultiAgentAuditor(
            llm_client=llm_client,
            proyecto=tarea.proyecto,
            arco=tarea.arco,
            capitulo=tarea.capitulo,
        )
        try:
            resultado = await auditor.auditar(contenido)
        except Exception as exc:
            self._log(f"[Auto] Auditoría multi-agente falló: {exc}")
            return False

        tarea.metadata["multi_agent_audit"] = resultado.metadata
        if not resultado.aprobado:
            tarea.metadata["ultimos_fallos"] = list(resultado.fallos)
            fallos = " | ".join(resultado.fallos) or "fallos registrados en metadata"
            self._log(f"[Auto] Panel rechazó {tarea.id}: {fallos}")
            return False

        tarea.metadata["ultimos_fallos"] = []
        self._log(f"[Auto] Panel aprobó {tarea.id}.")
        return True

    def _log(self, mensaje: str) -> None:
        logger.info(mensaje)
        if self._on_log:
            self._on_log(mensaje)

    def _notify(self, mensaje: str, titulo: str) -> None:
        if self._on_notify:
            self._on_notify(mensaje, titulo)
