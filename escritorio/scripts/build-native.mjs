import { spawnSync } from "node:child_process";
import { mkdirSync, copyFileSync, chmodSync } from "node:fs";
import { resolve } from "node:path";
const root = resolve("..");
const info = spawnSync("rustc", ["-vV"], { encoding: "utf8" });
if (info.status !== 0)
  throw new Error("Se necesita Rust para compilar el motor nativo.");
const target =
  process.env.TAURI_ENV_TARGET_TRIPLE || info.stdout.match(/^host: (.+)$/m)[1];
const result = spawnSync(
  "cargo",
  [
    "build",
    "--release",
    "--manifest-path",
    resolve(root, "herramientas/native/Cargo.toml"),
    "--target",
    target,
  ],
  { stdio: "inherit" },
);
if (result.status !== 0)
  throw new Error("Falló la compilación del núcleo nativo.");
const suffix = target.includes("windows") ? ".exe" : "";
const binary = resolve(
  root,
  `herramientas/native/target/${target}/release/morgenstern-native${suffix}`,
);
mkdirSync(resolve("src-tauri/binaries"), { recursive: true });
copyFileSync(
  binary,
  resolve(`src-tauri/binaries/morgenstern-native-${target}${suffix}`),
);
mkdirSync(resolve(root, "bin"), { recursive: true });
copyFileSync(binary, resolve(root, `bin/morgenstern-native${suffix}`));

if (process.platform !== "win32") {
  chmodSync(
    resolve(`src-tauri/binaries/morgenstern-native-${target}${suffix}`),
    0o755,
  );
  chmodSync(resolve(root, `bin/morgenstern-native${suffix}`), 0o755);
}
