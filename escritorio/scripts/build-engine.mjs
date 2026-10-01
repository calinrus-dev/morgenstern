import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { resolve } from "node:path";
const root = resolve("..");
const venv = resolve(
  root,
  process.platform === "win32"
    ? ".venv/Scripts/python.exe"
    : ".venv/bin/python",
);
const python =
  process.env.MORGENSTERN_PYTHON ||
  (existsSync(venv)
    ? venv
    : process.platform === "win32"
      ? "python"
      : "python3");
const args = [
  "-m",
  "PyInstaller",
  "--noconfirm",
  "--clean",
  "--onedir",
  "--name",
  "morgenstern-engine",
  "--distpath",
  resolve("engine-build"),
  "--workpath",
  resolve("build/engine"),
  "--specpath",
  resolve("build"),
  "--paths",
  root,
  "--collect-submodules",
  "herramientas.services",
  "--add-data",
  `${resolve(root, "herramientas/bricks_templates")}:herramientas/bricks_templates`,
  "--add-data",
  `${resolve(root, "herramientas/prompts")}:herramientas/prompts`,
  "--add-data",
  `${resolve(root, "herramientas/conversational_cli/app.tcss")}:herramientas/conversational_cli`,
  "--collect-data",
  "tiktoken",
  "--hidden-import",
  "tiktoken_ext.openai_public",
  "--hidden-import",
  "sqlite_vec",
  "--copy-metadata",
  "morgenstern",
  "--exclude-module",
  "pytest",
  "--exclude-module",
  "mypy",
  "--exclude-module",
  "torch",
  "--exclude-module",
  "torchaudio",
  "--exclude-module",
  "transformers",
  "--exclude-module",
  "sentence_transformers",
  "--exclude-module",
  "TTS",
  "--exclude-module",
  "f5_tts",
  "--exclude-module",
  "scipy",
  "--exclude-module",
  "matplotlib",
  "--exclude-module",
  "pandas",
  "--exclude-module",
  "sklearn",
  "--exclude-module",
  "onnxruntime",
  "--exclude-module",
  "kokoro_onnx",
  resolve("scripts/engine-entry.py"),
];
// sqlite-vec carga su extensión por ruta; no es un módulo Python importable.
const vector = spawnSync(python, ["-c", "import json,pathlib,sqlite_vec; print(json.dumps([str(p) for p in pathlib.Path(sqlite_vec.__file__).parent.glob('vec0.*')]))"], {encoding: "utf8", cwd: root});
if (vector.status !== 0) throw new Error("Falta sqlite-vec en el entorno Python seleccionado.");
for (const file of JSON.parse(vector.stdout)) args.push("--add-binary", `${file}:sqlite_vec`);
const result = spawnSync(python, args, { stdio: "inherit", cwd: root });
if (result.error) throw result.error;
if (result.status !== 0)
  throw new Error(
    "No se pudo empaquetar el motor. Instala el extra Python [desktop].",
  );
