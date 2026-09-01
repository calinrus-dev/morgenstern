"""Tests de la jaula semántica de herramientas del agente."""

from __future__ import annotations

from pathlib import Path

import pytest

from herramientas import paths as paths_mod
from herramientas.services import ArtifactService, TaskRegistry, ToolRegistry


@pytest.fixture
def tmp_proyecto(tmp_path: Path, monkeypatch):
    """Crea un proyecto temporal y parchea paths_mod."""
    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    from herramientas import compilador as comp_mod

    monkeypatch.setattr(comp_mod, "ROOT_DIR", tmp_path)
    proyecto = "test_ip"
    ruta_proyecto = paths_mod.ruta_proyecto(proyecto)
    (ruta_proyecto / "arcos" / "acto_1" / "capitulos" / "01").mkdir(parents=True)
    return proyecto


@pytest.fixture
def registry(tmp_proyecto):
    return ToolRegistry(
        proyecto=tmp_proyecto,
        task_registry=TaskRegistry(),
    )


class TestRead:
    def test_read_archivo_existente(self, registry, tmp_proyecto):
        ruta_proyecto = paths_mod.ruta_proyecto(tmp_proyecto)
        ruta_archivo = ruta_proyecto / "notas.md"
        ruta_archivo.write_text("# Notas\n\nHola", encoding="utf-8")

        resultado = registry._tool_read("notas.md")
        assert resultado == "# Notas\n\nHola"

    @pytest.mark.asyncio
    async def test_read_denegado_fuera_de_proyecto(self, registry):
        resultado = await registry.execute("read", {"ruta": "../fuera.md"})
        assert not resultado["ok"]
        assert "fuera del proyecto" in resultado["error"]

    def test_read_archivo_no_existe(self, registry):
        resultado = registry._tool_read("inexistente.md")
        assert "no existe" in resultado

    @pytest.mark.asyncio
    async def test_read_archivo_prohibido(self, registry, tmp_proyecto):
        ruta_proyecto = paths_mod.ruta_proyecto(tmp_proyecto)
        (ruta_proyecto / "secrets.env").write_text("KEY=123", encoding="utf-8")

        resultado = await registry.execute("read", {"ruta": "secrets.env"})
        assert not resultado["ok"]
        assert "prohibido" in resultado["error"]


class TestEditStaging:
    @pytest.mark.asyncio
    async def test_edit_staging_actualiza_artefacto(self, registry, tmp_proyecto):
        servicio = ArtifactService(tmp_proyecto)
        artifact = servicio.crear_artefacto(
            "acto_1",
            "01",
            tipo="redaccion",
            contenido="Borrador inicial",
        )

        resultado = await registry.execute(
            "edit_staging",
            {"task_id": artifact.task_id, "contenido": "Borrador refinado"},
        )
        assert resultado["ok"]
        assert "actualizado" in resultado["resultado"]

        texto = (artifact.ruta_staging / "texto.md").read_text(encoding="utf-8")
        assert texto == "Borrador refinado"

    @pytest.mark.asyncio
    async def test_edit_staging_task_id_inexistente(self, registry):
        resultado = await registry.execute(
            "edit_staging",
            {"task_id": "no_existe", "contenido": "x"},
        )
        assert not resultado["ok"]
        assert "No se encontró" in resultado["error"]


class TestPlan:
    @pytest.mark.asyncio
    async def test_plan_agregar(self, registry):
        resultado = await registry.execute(
            "plan",
            {
                "accion": "agregar",
                "parametros": {
                    "proyecto": "test_ip",
                    "arco": "acto_1",
                    "capitulo": "01",
                    "modo": "escritura",
                    "descripcion": "Escribir escena inicial",
                },
            },
        )
        assert resultado["ok"]
        assert "Tarea agregada" in resultado["resultado"]

    @pytest.mark.asyncio
    async def test_plan_aprobar(self, registry):
        tarea = registry.task_registry.agregar(
            "test_ip",
            "acto_1",
            "01",
            modo="escritura",
            descripcion="x",
        )
        resultado = await registry.execute(
            "plan",
            {"accion": "aprobar", "parametros": {"task_id": tarea.id}},
        )
        assert resultado["ok"]
        assert "aprobada" in resultado["resultado"]


class TestAudit:
    @pytest.mark.asyncio
    async def test_audit_devuelve_estructura(self, registry, tmp_proyecto, monkeypatch, tmp_path):
        from herramientas.services import ValidationResult

        def fake_validar(self, proyecto, *slugs):
            return ValidationResult(ok=True, fallos=[], estado={})

        ruta_cap = tmp_path / "cap"
        ruta_cap.mkdir()
        (ruta_cap / "texto_v001.md").write_text("test", encoding="utf-8")

        monkeypatch.setattr(
            "herramientas.validadores.ValidadorMorgenstern.validar_nivel",
            fake_validar,
        )
        monkeypatch.setattr(
            "herramientas.services.tooling.executor_audit.paths_mod.ruta_nivel_hoja",
            lambda _p, *slugs: ruta_cap,
        )
        monkeypatch.setattr(
            "herramientas.services.tooling.executor_audit.paths_mod.ruta_checkpoints",
            lambda _p: tmp_path / "checkpoints",
        )

        resultado = await registry.execute(
            "audit",
            {"proyecto": tmp_proyecto, "slugs": ["acto_1", "01"]},
        )
        assert resultado["ok"]
        assert resultado["resultado"]["valido"] is True
        assert "versiones" in resultado["resultado"]["estado"]

    @pytest.mark.asyncio
    async def test_audit_parametros_faltantes(self, registry):
        resultado = await registry.execute("audit", {"proyecto": "test_ip"})
        assert not resultado["ok"]
        assert "obligatorio" in resultado["error"]

    @pytest.mark.asyncio
    async def test_audit_acepta_slugs_multinivel(
        self, registry, tmp_proyecto, monkeypatch, tmp_path
    ):
        from herramientas.services import ValidationResult

        def fake_validar(self, proyecto, *slugs):
            return ValidationResult(ok=True, fallos=[], estado={})

        ruta_sec = tmp_path / "sec"
        ruta_sec.mkdir()
        (ruta_sec / "texto_v001.md").write_text("test", encoding="utf-8")

        monkeypatch.setattr(
            "herramientas.validadores.ValidadorMorgenstern.validar_nivel",
            fake_validar,
        )
        monkeypatch.setattr(
            "herramientas.services.tooling.executor_audit.paths_mod.ruta_nivel_hoja",
            lambda _p, *slugs: ruta_sec,
        )
        monkeypatch.setattr(
            "herramientas.services.tooling.executor_audit.paths_mod.ruta_checkpoints",
            lambda _p: tmp_path / "checkpoints",
        )

        resultado = await registry.execute(
            "audit",
            {"proyecto": tmp_proyecto, "slugs": ["parte_1", "cap_1", "sec_1"]},
        )
        assert resultado["ok"]
        assert resultado["resultado"]["valido"] is True
        assert "versiones" in resultado["resultado"]["estado"]


class TestSearchLore:
    @pytest.mark.asyncio
    async def test_search_lore_recupera_documentos_relevantes(self, registry, tmp_proyecto):
        ruta_proyecto = paths_mod.ruta_proyecto(tmp_proyecto)
        (ruta_proyecto / "mundo").mkdir(parents=True)
        (ruta_proyecto / "mundo" / "magia.md").write_text(
            "# Magia\n\nLa magia de sangre consume vitalidad.", encoding="utf-8"
        )

        resultado = await registry._tool_search_lore("magia de sangre", top_k=3)
        assert len(resultado) >= 1
        assert any("magia" in r["ruta"] for r in resultado)

    @pytest.mark.asyncio
    async def test_search_lore_rechaza_consulta_vacia(self, registry):
        with pytest.raises(Exception) as exc:
            await registry._tool_search_lore("", top_k=3)
        assert "consulta" in str(exc.value).lower()


class TestCoercionTipos:
    def test_coerce_valor_entero(self, registry):
        assert registry._coerce_valor("3", "integer") == 3
        assert registry._coerce_valor(3, "integer") == 3

    def test_coerce_valor_objeto_desde_json(self, registry):
        assert registry._coerce_valor('{"task_id": "abc"}', "object") == {"task_id": "abc"}

    def test_coerce_argumentos_convierte_top_k(self, registry):
        coaccionados = registry._coerce_argumentos(
            {"consulta": "magia", "top_k": "5"},
            {"consulta": {"tipo": "string"}, "top_k": {"tipo": "integer"}},
        )
        assert coaccionados["top_k"] == 5
        assert coaccionados["consulta"] == "magia"

    @pytest.mark.asyncio
    async def test_execute_search_lore_coerce_top_k(self, registry, tmp_proyecto):
        ruta_proyecto = paths_mod.ruta_proyecto(tmp_proyecto)
        (ruta_proyecto / "mundo").mkdir(parents=True)
        (ruta_proyecto / "mundo" / "magia.md").write_text(
            "# Magia\n\nLa magia de sangre consume vitalidad.", encoding="utf-8"
        )

        resultado = await registry.execute("search_lore", {"consulta": "magia", "top_k": "3"})
        assert resultado["ok"]
        assert any("magia" in r["ruta"] for r in resultado["resultado"])


class TestEditStagingSandbox:
    def test_edit_staging_contenido_muy_grande(self, registry, tmp_proyecto):
        artifact_service = ArtifactService(tmp_proyecto)
        artifact = artifact_service.crear_artefacto(
            "acto_1",
            "01",
            tipo="redaccion",
            contenido="hola"
        )
        contenido_grande = "x" * (ToolRegistry.MAX_STAGING_BYTES + 1)
        with pytest.raises(Exception) as exc:
            registry._tool_edit_staging(artifact.task_id, contenido_grande)
        assert "tamaño" in str(exc.value).lower()


class TestCompileVerify:
    @pytest.mark.asyncio
    async def test_compile_verify_fallo_no_capitulos(self, registry):
        # Al no tener capítulos procesados, la compilación fallará
        resultado = await registry.execute("compile_verify", {})
        assert resultado["ok"]
        assert not resultado["resultado"]["valido"]
        assert "Fallo al compilar" in resultado["resultado"]["error"]

    @pytest.mark.asyncio
    async def test_compile_verify_exito(self, registry, tmp_proyecto):
        # Crear un capítulo simulado con contenido
        ruta_proyecto = paths_mod.ruta_proyecto(tmp_proyecto)
        ruta_cap = ruta_proyecto / "arcos" / "acto_1" / "capitulos" / "01"
        ruta_cap.mkdir(parents=True, exist_ok=True)
        (ruta_cap / "texto_v001.md").write_text(
            "# Capítulo 1\nVlad caminó por el bosque.", encoding="utf-8"
        )

        resultado = await registry.execute(
            "compile_verify", {"slugs": ["acto_1", "01"]}
        )
        assert resultado["ok"]
        assert resultado["resultado"]["valido"]
        assert "mensaje" in resultado["resultado"]


class TestValidacionParametros:
    @pytest.mark.asyncio
    async def test_tool_registry_rejects_missing_required_param(
        self, registry: ToolRegistry
    ) -> None:
        resultado = await registry.execute("read", {})
        assert resultado["ok"] is False
        assert "Falta parámetro obligatorio: ruta" in resultado["error"]

    @pytest.mark.asyncio
    async def test_tool_registry_rejects_none_required_param(
        self, registry: ToolRegistry
    ) -> None:
        resultado = await registry.execute("read", {"ruta": None})
        assert resultado["ok"] is False
        assert "Falta parámetro obligatorio: ruta" in resultado["error"]

    @pytest.mark.asyncio
    async def test_tool_registry_accepts_optional_params(self, registry: ToolRegistry) -> None:
        resultado = await registry.execute(
            "compile_verify",
            {"slugs": ["001_genesis"]},
        )
        assert resultado["ok"] is True
