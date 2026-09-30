"""El runner debe aislar las escrituras y recogerlas incluso tras tests fallidos."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from herramientas import bricks, paths
from herramientas.services import session_state

SOURCE_ROOT = Path(__file__).resolve().parents[1]


def test_relative_paths_and_imported_roots_are_isolated(tmp_path: Path) -> None:
    assert Path.cwd() == tmp_path
    assert paths.ROOT_DIR == bricks.ROOT_DIR == session_state.paths_mod.ROOT_DIR == tmp_path
    assert tmp_path / "proyectos" == paths.PROYECTOS_DIR
    assert Path(os.environ["MORGENSTERN_ROOT"]) == tmp_path
    artifact = Path("proyectos") / "demo" / "resultado.txt"
    artifact.parent.mkdir(parents=True)
    artifact.write_text("Solo dentro del sandbox", encoding="utf-8")
    assert (tmp_path / artifact).exists()


@pytest.mark.parametrize("failure", [False, True], ids=["success", "failure"])
def test_runner_cleans_parallel_workers_after_exit(tmp_path: Path, failure: bool) -> None:
    suite = tmp_path / "suite"
    suite.mkdir()
    shutil.copy2(SOURCE_ROOT / "tests" / "conftest.py", suite / "conftest.py")
    temporary = tmp_path / "temporary"
    temporary.mkdir()
    reports = tmp_path / "reports"
    reports.mkdir()
    (suite / "test_probe.py").write_text(
        '''import json
import os
from pathlib import Path
import pytest
from herramientas import paths

IMPORT_ROOT = paths.ROOT_DIR

@pytest.mark.parametrize("number", range(4))
def test_probe(tmp_path, number):
    assert Path.cwd() == paths.ROOT_DIR == tmp_path
    artifact = Path("proyectos/demo/resultado.txt")
    artifact.parent.mkdir(parents=True)
    artifact.write_text("sandbox", encoding="utf-8")
    report = Path(os.environ["RUNNER_PROBE_REPORTS"]) / f"{number}.json"
    report.write_text(json.dumps({
        "root": str(tmp_path), "import_root": str(IMPORT_ROOT), "pid": os.getpid()
    }), encoding="utf-8")
    assert not (number == 0 and os.environ["RUNNER_PROBE_FAILURE"] == "1")
''',
        encoding="utf-8",
    )
    environment = {
        **os.environ,
        "TMP": str(temporary),
        "TEMP": str(temporary),
        "TMPDIR": str(temporary),
        "PYTEST_DEBUG_TEMPROOT": str(temporary),
        "PYTHONPATH": str(SOURCE_ROOT),
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "PYTEST_ADDOPTS": "",
        "RUNNER_PROBE_REPORTS": str(reports),
        "RUNNER_PROBE_FAILURE": "1" if failure else "0",
    }
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-p",
            "xdist.plugin",
            "-n",
            "2",
            "--dist=worksteal",
            "-o",
            "addopts=",
            "-o",
            "tmp_path_retention_count=0",
            "-o",
            "tmp_path_retention_policy=none",
            "-q",
        ],
        cwd=suite,
        env=environment,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert completed.returncode == int(failure), completed.stdout + completed.stderr
    records = [json.loads(path.read_text(encoding="utf-8")) for path in reports.glob("*.json")]
    assert len(records) == 4
    assert len({record["pid"] for record in records}) == 2
    for record in records:
        assert not Path(record["root"]).exists()
        assert not Path(record["import_root"]).exists()
    assert not list(temporary.glob("morgenstern-pytest-*"))
    assert not list(temporary.glob("pytest-of-*/pytest-[0-9]*"))
