"""Tests de auditoría: fixes menores de robustez (state machine, registry, etc.)."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

from herramientas import paths as paths_mod
from herramientas.services import (
    ContextRetriever,
    DashboardService,
    FlightMode,
    StateMachine,
    TaskRegistry,
    TaskStatus,
)
from herramientas.services.models import Task
from herramientas.services.vector_store import (
    VectorStore,
    VectorStoreError,
    vector_store_disponible,
)


@pytest.fixture
def root_tmp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    return tmp_path


def test_state_machine_modo_desconocido_degrada_a_manual(
    root_tmp: Path, caplog: pytest.LogCaptureFixture
) -> None:
    ruta = paths_mod.ruta_estado_vuelo("test_ip")
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps({"modo": "VOLANDO"}), encoding="utf-8")
    with caplog.at_level(logging.WARNING, logger="morgenstern.state_machine"):
        sm = StateMachine(proyecto="test_ip")
    assert sm.modo == FlightMode.MANUAL
    assert any("desconocido" in rec.message for rec in caplog.records)


def test_task_registry_recarga_antes_de_mutar(root_tmp: Path) -> None:
    reg = TaskRegistry(proyecto="test_ip")
    tarea = reg.agregar("test_ip", "001_arco", "001_cap", modo="escritura")

    # Otro proceso añade una tarea directamente en disco.
    otra = Task(
        id="externa_1",
        proyecto="test_ip",
        slugs=("001_arco", "002_cap"),
        modo="escritura",
        status=TaskStatus.PENDING,
    )
    ruta = paths_mod.ruta_tareas("test_ip")
    with ruta.open("a", encoding="utf-8") as f:
        f.write(json.dumps(otra.to_dict(), ensure_ascii=False) + "\n")

    assert "externa_1" not in reg.tareas
    reg.aprobar(tarea.id)
    assert reg.tareas[tarea.id].status == TaskStatus.APPROVED
    # La escritura externa no se pierde al mutar.
    assert "externa_1" in reg.tareas

    reg2 = TaskRegistry(proyecto="test_ip")
    reg2.cargar()
    assert reg2.tareas[tarea.id].status == TaskStatus.APPROVED
    assert "externa_1" in reg2.tareas


def test_task_registry_no_marca_running_viva_como_interrumpida(root_tmp: Path) -> None:
    reg = TaskRegistry(proyecto="test_ip")
    tarea = reg.agregar("test_ip", "001_arco", "001_cap", modo="escritura")
    reg.aprobar(tarea.id)
    tomada = reg.tomar_siguiente_tarea_aprobada()
    assert tomada is not None
    assert tomada.status == TaskStatus.RUNNING
    # La recarga interna de _cambiar_estado no debe degradar la tarea viva.
    completada = reg.marcar_completada(tarea.id)
    assert completada.status == TaskStatus.COMPLETED


def test_dashboard_contenedor_sin_falsos_positivos_de_prefijo(root_tmp: Path) -> None:
    base = root_tmp / "proyectos" / "test_ip" / "arcos"
    for arco in ("001_arco", "001_arco_extra"):
        cap = base / arco / "capitulos" / "001_cap"
        cap.mkdir(parents=True)
        (cap / "texto_v001.md").write_text("Texto.", encoding="utf-8")
    estado = DashboardService("test_ip").estado_proyecto()
    detalles = {d["nombre"]: d for d in estado["detalle_arcos"]}
    assert detalles["001_arco"]["total"] == 1
    assert detalles["001_arco_extra"]["total"] == 1


@pytest.mark.skipif(not vector_store_disponible(), reason="sqlite-vec no está instalado")
def test_vector_store_indexar_longitudes_desiguales_lanza_error(tmp_path: Path) -> None:
    from herramientas.services import Chunk

    store = VectorStore(tmp_path / "vectores.db", dimension=2)
    chunk = Chunk(ruta="a.md", seccion="", offset=0, texto="x", hash_sha256="h1")
    with pytest.raises(VectorStoreError):
        store.indexar([chunk], [])
    with pytest.raises(VectorStoreError):
        store.indexar([], [[1.0, 2.0]])
    store.close()


@pytest.mark.skipif(not vector_store_disponible(), reason="sqlite-vec no está instalado")
def test_vector_store_limpiar_ciclo_de_vida_consistente(tmp_path: Path) -> None:
    from herramientas.services import Chunk

    store = VectorStore(tmp_path / "vectores.db", dimension=2)
    store.indexar([], [])
    store.limpiar()
    # limpiar() ya no cierra la conexión: el ciclo de vida es de close().
    assert store._db is not None
    assert store._tabla_existe(store._conectar(), "chunks") is False
    # Tras limpiar se puede seguir indexando con la misma instancia.
    chunk = Chunk(ruta="a.md", seccion="", offset=0, texto="x", hash_sha256="h1")
    store.indexar([chunk], [[1.0, 0.0]])
    assert store.hashes_almacenados() == {"a.md": "h1"}
    store.close()
    assert store._db is None


@pytest.mark.asyncio
async def test_recuperar_tolera_documento_ausente_del_tfidf(
    root_tmp: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    proyecto = root_tmp / "proyectos" / "test_ip"
    proyecto.mkdir(parents=True)
    (proyecto / "doc_valido.md").write_text(
        "# Capítulo\n\nBatalla épica de dragones y fuego.", encoding="utf-8"
    )
    # Documento sin tokens válidos: entra en embeddings pero no en el TF-IDF.
    (proyecto / "doc_vacio.md").write_text("y o a", encoding="utf-8")

    retriever = ContextRetriever("test_ip")
    retriever._embedding_client = object()  # activa la rama de embeddings

    async def _emb_fake(query: str, top_k: int) -> dict[str, float]:
        return {"doc_vacio.md": 0.9, "doc_valido.md": 0.5}

    monkeypatch.setattr(retriever, "_recuperar_por_embeddings", _emb_fake)
    monkeypatch.setattr(retriever, "_embedding_index_desfasado", lambda: False)

    resultados = await retriever.recuperar("batalla dragones", top_k=2)
    por_ruta = {r.ruta: r for r in resultados}
    assert "doc_vacio.md" in por_ruta
    assert por_ruta["doc_vacio.md"].fragmento == ""
    assert por_ruta["doc_vacio.md"].titulo == ""
    retriever.close()
