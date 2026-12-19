"""Contratos del escritorio: obras reales, esquemas arbitrarios, versiones y aislamiento."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest

from herramientas.desktop import bridge


async def request(action: str, **data: Any) -> dict[str, Any]:
    return await bridge.dispatch({"action": action, **data})


async def create_book(schema: str = "novela") -> tuple[str, dict[str, Any]]:
    work = await request("create_project", title="La última luz", schema=schema)
    slug = work["slug"]
    project = await request("project", project=slug)
    parents: list[str] = []
    for level in project["levels"]:
        await request("create_node", project=slug, title=f"Inicio {level['slug']}", slugs=parents)
        project = await request("project", project=slug)
        nodes = project["nodes"]
        for _ in parents:
            nodes = nodes[0]["children"]
        parents = nodes[0]["slugs"]
    return slug, await request("project", project=slug)


@pytest.mark.parametrize("schema", ["novela", "manual_tecnico", "saga"])
async def test_full_write_flow_uses_schema_and_sequential_versions(schema: str) -> None:
    slug, project = await create_book(schema)
    node = project["nodes"][0]
    while node["children"]:
        node = node["children"][0]
    assert node["leaf"]
    assert len(node["slugs"]) == len(project["levels"])
    original = await request("read", project=slug, path=node["document"])
    first = await request(
        "save",
        project=slug,
        path=original["path"],
        revision=original["revision"],
        content="# El comienzo\n\nLa mañana olía a lluvia.",
        latest=None,
    )
    assert first["path"].endswith("texto_v001.md")
    assert original["content"] != first["content"]
    second = await request(
        "save",
        project=slug,
        path=first["path"],
        revision=first["revision"],
        content="# El comienzo\n\nLa mañana olía a lluvia y a sal.",
        latest=first["path"],
    )
    assert second["path"].endswith("texto_v002.md")
    assert len(second["versions"]) == 2
    assert (await request("read", project=slug, path=first["path"]))["content"] == first["content"]
    refreshed = await request("project", project=slug)
    assert refreshed["produced"] == 1
    assert refreshed["words"] == len(second["content"].split())
    assert not any(d["path"] == first["path"] for d in refreshed["documents"])


async def test_save_rejects_external_changes_and_newer_versions() -> None:
    slug, project = await create_book()
    path = project["nodes"][0]["children"][0]["document"]
    doc = await request("read", project=slug, path=path)
    (bridge.paths.ruta_proyecto(slug) / path).write_text("Cambio externo", encoding="utf-8")
    with pytest.raises(ValueError, match="cambió fuera"):
        await request("save", project=slug, path=path, revision=doc["revision"], content="Borrador")
    doc = await request("read", project=slug, path=path)
    newer = await request("save", project=slug, path=path, revision=doc["revision"], content="Uno")
    with pytest.raises(ValueError, match="más reciente"):
        await request("save", project=slug, path=path, revision=doc["revision"], content="Dos")
    assert (await request("read", project=slug, path=newer["path"]))["content"] == "Uno"


async def test_save_reference_creates_snapshot(tmp_path: Path) -> None:
    slug, _ = await create_book()
    doc = await request("read", project=slug, path="config_proyecto.md")
    saved = await request(
        "save",
        project=slug,
        path=doc["path"],
        revision=doc["revision"],
        content=doc["content"] + "\nNueva nota",
    )
    assert saved["path"] == doc["path"]
    snapshots = list(
        (tmp_path / "proyectos" / slug / ".agentes/memoria/desktop_history").glob("*.md")
    )
    assert len(snapshots) == 1
    assert snapshots[0].read_text(encoding="utf-8") == doc["content"]


@pytest.mark.parametrize(
    "path",
    ["../fuera.md", ".env", ".agentes/secreto.md", "distribucion/output.md", "C:\\secret.md"],
)
async def test_read_rejects_private_and_escape_paths(path: str) -> None:
    slug, _ = await create_book()
    with pytest.raises(ValueError):
        await request("read", project=slug, path=path)


async def test_symlink_cannot_escape_workspace(tmp_path: Path) -> None:
    slug, _ = await create_book()
    external = tmp_path / "externo.md"
    external.write_text("IP externa", encoding="utf-8")
    link = bridge.paths.ruta_proyecto(slug) / "link.md"
    try:
        link.symlink_to(external)
    except OSError:
        pytest.skip("El sistema no permite crear enlaces simbólicos")
    with pytest.raises(ValueError):
        await request("read", project=slug, path="link.md")


async def test_template_protected_and_unknown_operations() -> None:
    with pytest.raises(ValueError, match="protegidas"):
        await request("read", project="_plantilla_ip", path="config_proyecto.md")
    with pytest.raises(ValueError):
        await request("create_project", title="Obra", schema="inventado")
    slug, _ = await create_book()
    with pytest.raises(ValueError, match="no soportada"):
        await request("exec", project=slug)
    with pytest.raises(FileExistsError):
        await request("create_project", title="La última luz", schema="novela")


async def test_chat_persists_canonical_history_and_leaf_isolation() -> None:
    slug, project = await create_book()
    slugs = project["nodes"][0]["children"][0]["slugs"]
    await request("settings", provider="mock", model="")
    result = await request(
        "chat",
        project=slug,
        slugs=slugs,
        message="Revisa esta idea",
        context="Una casa junto al mar",
    )
    assert result["messages"][0] == {"role": "user", "content": "Revisa esta idea"}
    assert result["messages"][1]["role"] == "assistant"
    status = await request("factory_status", project=slug)
    assert status["costs"]["tokens_salida"] > 0
    assert (await request("history", project=slug, slugs=slugs))["messages"] == result["messages"]
    assert (await request("history", project=slug))["messages"] == []
    with pytest.raises(ValueError):
        await request("history", project=slug, slugs=["../otro"])


async def test_chat_failure_does_not_persist_false_response() -> None:
    slug, _ = await create_book()
    with (
        patch(
            "herramientas.providers.MockLLMClient.generate",
            new=AsyncMock(side_effect=RuntimeError("Sin conexión")),
        ),
        pytest.raises(RuntimeError, match="Sin conexión"),
    ):
        await request("chat", project=slug, message="Hola")
    assert (await request("history", project=slug))["messages"] == []


async def test_characters_and_offline_diagnosis() -> None:
    slug, _ = await create_book()
    await request("create_character", project=slug, title="Ada")
    project = await request("project", project=slug)
    assert any(d["group"] == "characters" for d in project["documents"])
    assert any(d["group"] == "lore" for d in project["documents"])
    diagnosis = await request("doctor")
    assert any(c["componente"] == "api" and c["estado"] == "SKIP" for c in diagnosis["checks"])
    await request("create_project", title="Manual", schema="manual_tecnico")
    with pytest.raises(ValueError, match="no admite"):
        await request("create_character", project="manual", title="Ada")


async def test_character_appearances_use_current_versions_and_unambiguous_names() -> None:
    slug, project = await create_book("saga")
    node = project["nodes"][0]["children"][0]["children"][0]
    person = await request("create_character", project=slug, title="Ada Alba")
    await request("create_character", project=slug, title="Ada Ávila")
    character = person["path"].split("/")[-1]
    profile = bridge.paths.ruta_proyecto(slug) / person["path"] / "ficha.md"
    original_profile = (
        "---\naliases: [La Brújula]\n---\n\n"
        + profile.read_text(encoding="utf-8")
        + "\n- **Alias:** Lumbre\n"
    )
    profile.write_text(original_profile, encoding="utf-8")
    initial = await request("character_appearances", project=slug, character=character)
    assert initial["documents"] == []

    doc = await request("read", project=slug, path=node["document"])
    first = await request(
        "save", project=slug, path=doc["path"], revision=doc["revision"],
        content="Lumbre llegó temprano.",
    )
    current = await request(
        "save", project=slug, path=first["path"], revision=first["revision"], latest=first["path"],
        content=(
            "Ada y Ada Ávila estaban en la estación.\n"
            "ADA ALBA llamó a la puerta.\n"
            "La Bru\u0301jula salió y ada alba no miró atrás.\n"
            "Ada Albatros y alumbre."
        ),
    )
    result = await request("character_appearances", project=slug, character=character)
    assert result["names"] == ["Ada Alba", "La Brújula", "Lumbre"]
    assert result["ambiguous"] == ["Ada"]
    assert result["documents"] == [{
        "path": current["path"],
        "revision": current["revision"],
        "line": 2,
        "excerpt": "ADA ALBA llamó a la puerta.",
        "mentions": 3,
        "slugs": tuple(node["slugs"]),
        "title": node["title"],
    }]
    assert profile.read_text(encoding="utf-8") == original_profile


async def test_character_appearances_read_legacy_text_and_skip_template_draft() -> None:
    slug, project = await create_book()
    character = (await request("create_character", project=slug, title="Inés Moro"))["path"]
    character = character.rsplit("/", 1)[-1]
    base = bridge.paths.ruta_proyecto(slug)
    draft = base / project["nodes"][0]["children"][0]["document"]
    draft.write_text("Inés Moro no debe aparecer en los borradores.", encoding="utf-8")
    found = await request("character_appearances", project=slug, character=character)
    assert found["documents"] == []

    legacy = draft.with_name("texto.md")
    legacy.write_bytes("# La despedida\r\n\r\nInés salió al amanecer.".encode())
    found = await request("character_appearances", project=slug, character=character)
    assert found["documents"][0]["line"] == 3
    assert found["documents"][0]["path"] == legacy.relative_to(base).as_posix()
    saved = await request("read", project=slug, path=found["documents"][0]["path"])
    assert found["documents"][0]["revision"] == saved["revision"]


async def test_export_uses_unique_deliveries(tmp_path: Path) -> None:
    slug, project = await create_book()
    path = project["nodes"][0]["children"][0]["document"]
    doc = await request("read", project=slug, path=path)
    await request(
        "save",
        project=slug,
        path=path,
        revision=doc["revision"],
        content="# Capítulo\n\nUn texto para exportar.",
    )
    first = await request("export", project=slug)
    second = await request("export", project=slug)
    assert first["ok"] and second["ok"]
    assert first["epub"]["ruta"] != second["epub"]["ruta"]
    assert (
        len(list((tmp_path / "proyectos" / slug / "distribucion").glob("entrega_*/epub/*.epub")))
        == 2
    )


def test_stdio_reports_errors_as_json(monkeypatch: pytest.MonkeyPatch, capsys: Any) -> None:
    from io import StringIO

    monkeypatch.setattr(bridge.sys, "stdin", StringIO('{"action":"no_existe"}'))
    bridge.main()
    response = json.loads(capsys.readouterr().out)
    assert response["ok"] is False
    assert response["error"]


def test_stdio_export_serializes_real_delivery_paths(
    monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    import asyncio
    from io import StringIO

    slug, project = asyncio.run(create_book())
    path = project["nodes"][0]["children"][0]["document"]
    doc = asyncio.run(request("read", project=slug, path=path))
    asyncio.run(
        request(
            "save",
            project=slug,
            path=path,
            revision=doc["revision"],
            content="# Prueba\n\nUn texto exportable.",
        )
    )
    monkeypatch.setattr(
        bridge.sys, "stdin", StringIO(json.dumps({"action": "export", "project": slug}))
    )
    bridge.main()
    response = json.loads(capsys.readouterr().out)
    assert response["ok"]
    assert Path(response["data"]["epub"]["ruta"]).is_file()


async def test_external_workspace_uses_packaged_domain_prompts(tmp_path: Path) -> None:
    from herramientas.providers import cargar_system_prompt

    slug, _ = await create_book("manual_tecnico")
    expected = Path(bridge.__file__).resolve().parents[1] / "prompts" / "redactor_manual_tecnico.md"
    assert cargar_system_prompt("redactor", proyecto=slug, root_dir=tmp_path) == expected.read_text(
        encoding="utf-8"
    )


@pytest.mark.parametrize("schema", ["novela", "manual_tecnico"])
async def test_titulos_editoriales_conservan_grafia_entre_versiones(schema):
    work = await request("create_project", title="La memoria de Irene", schema=schema)
    slug = work["slug"]
    project = await request("project", project=slug)
    names = ["Río de la Plata", "La estación de Inés", "Qué pasó en París"][:len(project["levels"])]
    slugs = []
    for depth, name in enumerate(names):
        await request("create_node", project=slug, title=name, slugs=slugs)
        project = await request("project", project=slug)
        node = project["nodes"][0]
        for _ in range(depth):
            node = node["children"][0]
        assert node["title"] == name
        slugs = node["slugs"]
    document = await request("read", project=slug, path=node["document"])
    assert document["title"] == names[-1]
    version = await request(
        "save", project=slug, path=document["path"], content="La lluvia golpeaba el andén.",
        revision=document["revision"], latest=None,
    )
    assert version["title"] == names[-1]
    listed = await request("project", project=slug)
    entry = next(d for d in listed["documents"] if d["path"] == version["path"])
    assert entry["title"] == names[-1]


async def test_titulo_legacy_con_fuente_versionada():
    slug, project = await create_book()
    node = project["nodes"][0]["children"][0]
    base = bridge.paths.ruta_proyecto(slug)
    parent = (base / node["document"]).parent
    (parent / "resumen_capitulo.md").unlink()
    (parent / "borrador.md").unlink()
    (parent / "texto_v001.md").write_text("# Año cero\n\nTexto", encoding="utf-8")
    listed = await request("project", project=slug)
    recovered = listed["nodes"][0]["children"][0]
    assert recovered["title"] == "Año cero"
    assert (await request("read", project=slug, path=recovered["document"]))["title"] == "Año cero"
