"""Máquina de estados de la TUI para los modos de vuelo."""

from __future__ import annotations

import json
from enum import Enum, auto

from herramientas.paths import ruta_estado_vuelo


class FlightMode(Enum):
    """Modos de operación del agente en la TUI."""

    MANUAL = auto()
    PLANNING = auto()
    AUTO_RUNNING = auto()
    AUTO_HALTED = auto()
    WAITING_HUMAN = auto()


class StateMachine:
    """Mantiene y notifica cambios de modo de vuelo."""

    MAX_FALLOS_AUTOVALIDACION = 3

    def __init__(
        self,
        modo_inicial: FlightMode = FlightMode.MANUAL,
        *,
        proyecto: str | None = None,
    ) -> None:
        self._proyecto = proyecto
        self._ruta_persistencia = ruta_estado_vuelo(proyecto) if proyecto else None
        self._fallos_autovalidacion_consecutivos = 0
        self._razon_halt: str | None = None
        self._modo = modo_inicial
        if self._ruta_persistencia and not self._cargar():
            self._guardar()

    @property
    def modo(self) -> FlightMode:
        return self._modo

    @property
    def modo_actual(self) -> FlightMode:
        """Alias explícito para compatibilidad con tests y consumidores externos."""
        return self._modo

    def es(self, modo: FlightMode) -> bool:
        return self._modo == modo

    def transicionar(self, modo: FlightMode) -> None:
        """Cambia el modo de vuelo y persiste el estado."""
        self._modo = modo
        if modo != FlightMode.AUTO_RUNNING:
            self._fallos_autovalidacion_consecutivos = 0
        self._guardar()

    def cambiar_modo(self, modo: FlightMode) -> None:
        """Alias explícito para cambiar el modo de vuelo."""
        self.transicionar(modo)

    def registrar_fallo_autovalidacion(self) -> None:
        """
        Incrementa el contador de fallos de autovalidación.

        Si se supera el umbral consecutivo en modo AUTO_RUNNING, el sistema
        se auto-protege transicionando a AUTO_HALTED para evitar gasto descontrolado.
        """
        if self._modo != FlightMode.AUTO_RUNNING:
            return

        self._fallos_autovalidacion_consecutivos += 1
        if self._fallos_autovalidacion_consecutivos >= self.MAX_FALLOS_AUTOVALIDACION:
            self._modo = FlightMode.AUTO_HALTED
            self._razon_halt = "Máximo de fallos de autovalidación alcanzado"
        self._guardar()

    def mutar_a_auto_halted(self, razon: str = "") -> None:
        """Freno de emergencia del piloto automático. Guarda la razón del halt."""
        self._modo = FlightMode.AUTO_HALTED
        self._razon_halt = razon
        self._guardar()

    @property
    def razon_halt(self) -> str | None:
        """Razón del último freno de emergencia, si existe."""
        return self._razon_halt

    def _guardar(self) -> None:
        if not self._ruta_persistencia:
            return
        self._ruta_persistencia.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "modo": self._modo.name,
            "fallos_autovalidacion_consecutivos": self._fallos_autovalidacion_consecutivos,
            "razon_halt": self._razon_halt,
        }
        tmp = self._ruta_persistencia.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self._ruta_persistencia)

    def _cargar(self) -> bool:
        if not self._ruta_persistencia or not self._ruta_persistencia.exists():
            return False
        try:
            data = json.loads(self._ruta_persistencia.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return False
        modo = FlightMode[data.get("modo", "MANUAL")]
        # Nunca reanudar AUTO_RUNNING tras reinicio para evitar bucles desatendidos.
        if modo == FlightMode.AUTO_RUNNING:
            self._modo = FlightMode.AUTO_HALTED
            self._razon_halt = "reinicio"
        else:
            self._modo = modo
            self._razon_halt = data.get("razon_halt")
        self._fallos_autovalidacion_consecutivos = data.get("fallos_autovalidacion_consecutivos", 0)
        return True

    def __str__(self) -> str:
        return self._modo.name
