export interface Account {
  id: string;
  email: string;
}

export interface AccountSession {
  user: Account | null;
  capabilities: { chat: boolean; firstAccount: boolean };
}

export async function accountRequest(
  operation: "session" | "login" | "register" | "logout",
  fields?: Record<string, string>,
): Promise<AccountSession> {
  const response = await fetch(`/api/${operation}`, {
    method: fields ? "POST" : "GET",
    credentials: "same-origin",
    cache: "no-store",
    headers: fields ? { "Content-Type": "application/json" } : undefined,
    body: fields ? JSON.stringify(fields) : undefined,
  });
  if (!response.headers.get("content-type")?.includes("application/json")) {
    throw new Error("El estudio no responde. Comprueba tu conexión e inténtalo de nuevo.");
  }
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || "No se pudo acceder a tu cuenta.");
  if (payload.user !== null && (!payload.user?.id || !payload.user?.email)) {
    throw new Error("El servidor no pudo verificar la sesión.");
  }
  return {
    user: payload.user,
    capabilities: {
      chat: payload.capabilities?.chat === true,
      firstAccount: payload.capabilities?.firstAccount === true,
    },
  };
}
