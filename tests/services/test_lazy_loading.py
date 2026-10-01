"""El escritorio puede consultar documentos sin cargar SDKs ni multimedia."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def test_fresh_bridge_keeps_heavy_dependencies_lazy() -> None:
    source = Path(__file__).resolve().parents[2]
    code = """
import sys
from herramientas.desktop import bridge
from herramientas.services import ArtifactService, WorkSchema
from herramientas.services.artifact_service import ArtifactService as implementation
assert ArtifactService is implementation
assert 'numpy' not in sys.modules
assert 'herramientas.providers' not in sys.modules
assert 'herramientas.audio_pipeline' not in sys.modules
import herramientas.services as services
assert 'WorkSchema' in dir(services)
try:
    services.not_a_service
except AttributeError:
    pass
else:
    raise AssertionError('Unknown export accepted')
"""
    result = subprocess.run(
        [sys.executable, "-c", code],
        env={**os.environ, "PYTHONPATH": str(source)},
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert result.returncode == 0, result.stderr
