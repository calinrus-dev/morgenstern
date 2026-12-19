"""Lectura editorial con contexto acotado y citas verificables."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock

import pytest

from herramientas.desktop import bridge, editorial_review
from herramientas.providers.base import RespuestaLLM


async def request(action: str, **data: Any) -> dict[str, Any]:
    return await bridge.dispatch({"action": action, **data})


async def test_review_uses_saved_context_and_caches_per_profile(monkeypatch: pytest.MonkeyPatch):
    work = await request("create_project", title="El reloj", schema="novela")
    project = work["slug"]
    await request("create_node", project=project, title="El viaje")
    arcos = (await request("project", project=project))["nodes"]
    for title in ("La partida", "El puerto"):
        await request("create_node", project=project, title=title, slugs=arcos[0]["slugs"])
    leaves = (await request("project", project=project))["nodes"][0]["children"]
    quotes = ("El barco salió a las seis.", "El barco seguía amarrado a las seis.")
    documents = []
    for leaf, sentence in zip(leaves, quotes, strict=True):
        doc = await request("read", project=project, path=leaf["document"])
        documents.append(
            await request(
                "save",
                project=project,
                path=doc["path"],
                revision=doc["revision"],
                content=(sentence + "\n") * 15,
            )
        )
    chapter = documents[1]
    payload = {
        "project": project,
        "path": chapter["path"],
        "revision": chapter["revision"],
        "slugs": leaves[1]["slugs"],
        "profile": "guided",
    }

    async def provider(_system: str, prompt: str) -> RespuestaLLM:
        sources = json.loads(prompt)
        assert sources[1]["path"] == documents[0]["path"]
        assert "Early-stage writer" in _system
        proof = [{"source": "1", "quote": quotes[1]}]
        return RespuestaLLM(
            texto=json.dumps(
                {
                    "axes": {
                        "projection": {
                            "score": 50,
                            "explanation": "Promesa.",
                            "evidence": proof,
                            "contradiction": False,
                        },
                        "progress": {
                            "score": 50,
                            "explanation": "Sin cita.",
                            "evidence": [{"source": "1", "quote": "Frase inventada."}],
                            "contradiction": False,
                        },
                        "coherence": {
                            "score": 0,
                            "explanation": "Horario incompatible.",
                            "evidence": [*proof, {"source": "2", "quote": quotes[0]}],
                            "contradiction": True,
                        },
                    },
                    "nextStep": "Revisa el horario.",
                }
            ),
            modelo="test",
            tokens_entrada=50,
            tokens_salida=20,
        )

    monkeypatch.setenv("OPENAI_API_KEY", "solo-ejemplo")
    generate = AsyncMock(side_effect=provider)
    monkeypatch.setattr(editorial_review.OpenAIClient, "generate", generate)
    assert (await request("review_status", **payload))["review"] is None
    briefing = await request("review", **payload)
    report = briefing["review"]
    assert report["overall"] == 1.9
    assert report["axes"]["progress"]["score"] is None
    assert report["axes"]["coherence"]["contradiction"] is True
    assert report["axes"]["coherence"]["evidence"][1]["path"] == documents[0]["path"]
    assert await request("review_status", **payload) == briefing
    assert await request("review", **payload) == briefing
    overview = await request("review_overview", project=project, profile="guided")
    assert overview == {
        "scores": {"overall": 1.9, "projection": 5.0, "progress": None, "coherence": 0.0},
        "reviewed": 1,
        "chapters": 2,
    }
    assert (await request("review_status", **{**payload, "profile": "demanding"}))["review"] is None
    assert generate.await_count == 1

    await request(
        "save",
        project=project,
        path=chapter["path"],
        revision=chapter["revision"],
        latest=chapter["path"],
        content="Una nueva versión breve.",
    )
    with pytest.raises(ValueError, match="versión más reciente"):
        await request("review_status", **payload)
    overview = await request("review_overview", project=project, profile="guided")
    assert overview["reviewed"] == 0
