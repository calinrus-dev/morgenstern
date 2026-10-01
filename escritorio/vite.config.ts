import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react";
import { resolve } from "node:path";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const { engineCommand, requestEngine } = require(resolve("scripts/engine.cjs"));

// Puente solo en desarrollo. La aplicación instalada usa IPC de Tauri.
function localEngine(): Plugin {
  return {
    name: "morgenstern-local-engine",
    configureServer(server) {
      server.middlewares.use("/api/engine", (req, res) => {
        const origin = req.headers.origin;
        if (
          req.method !== "POST" ||
          !["http://127.0.0.1:1477", "http://localhost:1477"].includes(
            origin ?? "",
          )
        ) {
          res.writeHead(403).end("Origen o método no permitido");
          return;
        }
        req.setEncoding("utf8");
        let input = "";
        let tooLarge = false;
        req.on("data", (chunk: string) => {
          if (tooLarge) return;
          input += chunk;
          if (Buffer.byteLength(input) > 2_000_000) {
            tooLarge = true;
            res.writeHead(413).end("Petición demasiado grande");
          }
        });
        req.on("end", async () => {
          if (tooLarge) return;
          try {
            const sourceRoot = resolve("..");
            const command = engineCommand({
              packaged: false,
              sourceRoot,
              python: process.env.MORGENSTERN_PYTHON,
            });
            const response = await requestEngine(JSON.parse(input), {
              command,
              cwd: sourceRoot,
            });
            res
              .writeHead(200, {
                "Content-Type": "application/json; charset=utf-8",
              })
              .end(JSON.stringify(response));
          } catch (error) {
            const message =
              error instanceof Error ? error.message : String(error);
            res
              .writeHead(500, {
                "Content-Type": "application/json; charset=utf-8",
              })
              .end(JSON.stringify({ ok: false, error: message }));
          }
        });
      });
    },
  };
}

export default defineConfig({
  plugins: [react(), localEngine()],
  server: { host: "127.0.0.1", port: 1477, strictPort: true },
  base: "./",
  clearScreen: false,
});
