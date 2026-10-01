import { invoke, isTauri } from "@tauri-apps/api/core";

export const nativeDesktop = isTauri();
export async function configureRuntime(
  root: string,
  python: string,
): Promise<void> {
  await invoke("configure_engine", { root, python });
}

export async function engine<T>(
  action: string,
  data: Record<string, unknown> = {},
): Promise<T> {
  const request = { action, ...data };
  let response: { ok: boolean; data: T; error?: string };
  if (nativeDesktop) {
    response = await invoke("engine_request", { request });
  } else {
    const http = await fetch("/api/engine", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(request),
    });
    try {
      response = await http.json();
    } catch {
      throw new Error(
        "No se puede conectar con el motor. Inicia npm run dev o la aplicación de escritorio.",
      );
    }
  }
  if (!response.ok)
    throw new Error(response.error || "La operación no se completó.");
  return response.data;
}
