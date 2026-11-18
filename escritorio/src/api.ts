import { invoke, isTauri } from "@tauri-apps/api/core";

export const nativeDesktop = isTauri();
let webAccount: string | null = null;
export function setWebAccount(id: string | null) {
  webAccount = id;
}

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
      credentials: "same-origin",
      cache: "no-store",
      headers: {
        "Content-Type": "application/json",
        ...(webAccount ? { "X-Morgenstern-Account": webAccount } : {}),
      },
      body: JSON.stringify(request),
    });
    try {
      response = await http.json();
      if (webAccount && (http.status === 401 || (response as { code?: string }).code === "SESSION_CHANGED")) {
        window.dispatchEvent(new Event("morgenstern-session-changed"));
      }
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

export async function downloadAccountEpub(project: string): Promise<void> {
  const owner = webAccount;
  if (!owner) throw new Error("Abre tu biblioteca para descargar el libro.");
  const response = await fetch("/api/epub", {
    method: "POST",
    cache: "no-store",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", "X-Morgenstern-Account": owner },
    body: JSON.stringify({ project }),
  });
  if (!response.ok) {
    const detail = await response.json().catch(() => ({}));
    if (response.status === 401 || detail.code === "SESSION_CHANGED") {
      window.dispatchEvent(new Event("morgenstern-session-changed"));
    }
    throw new Error(detail.error || "No se pudo preparar el EPUB.");
  }
  if (response.headers.get("Content-Type")?.split(";")[0] !== "application/epub+zip") {
    throw new Error("El servidor no ha entregado un libro EPUB.");
  }
  const book = await response.blob();
  if (webAccount !== owner) throw new Error("La cuenta activa ha cambiado.");
  const url = URL.createObjectURL(book);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${project}.epub`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
}
