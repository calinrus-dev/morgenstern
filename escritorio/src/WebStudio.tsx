import { useCallback, useEffect, useRef, useState } from "react";
import App from "./App";
import AccountAccess from "./AccountAccess";
import { accountRequest, type AccountSession } from "./account-api";
import { setWebAccount } from "./api";
import { accountStoragePrefix } from "./editor";
import "./accounts.css";

const sessionSignal = "morgenstern:account-change";

export default function WebStudio() {
  const [session, setSession] = useState<AccountSession>();
  const [notice, setNotice] = useState("");
  const generation = useRef(0);
  const channel = useRef<BroadcastChannel | null>(null);

  const adopt = useCallback((next: AccountSession) => {
    setWebAccount(next.user?.id ?? null);
    setSession(next);
    setNotice("");
  }, []);

  const refresh = useCallback(async () => {
    const version = ++generation.current;
    try {
      const next = await accountRequest("session");
      if (version === generation.current) adopt(next);
    } catch {
      if (version === generation.current) setNotice("No se pudo conectar con el estudio.");
    }
  }, [adopt]);

  useEffect(() => {
    void refresh();
    const recheck = () => { if (document.visibilityState === "visible") void refresh(); };
    const onStorage = (event: StorageEvent) => { if (event.key === sessionSignal) void refresh(); };
    if ("BroadcastChannel" in window) {
      channel.current = new BroadcastChannel(sessionSignal);
      channel.current.onmessage = () => void refresh();
    }
    window.addEventListener("storage", onStorage);
    window.addEventListener("morgenstern-session-changed", refresh);
    document.addEventListener("visibilitychange", recheck);
    return () => {
      ++generation.current;
      channel.current?.close();
      channel.current = null;
      window.removeEventListener("storage", onStorage);
      window.removeEventListener("morgenstern-session-changed", refresh);
      document.removeEventListener("visibilitychange", recheck);
    };
  }, [refresh]);

  function access(next: AccountSession) {
    ++generation.current;
    adopt(next);
    if (channel.current) channel.current.postMessage("changed");
    else {
      try { localStorage.setItem(sessionSignal, String(Date.now())); } catch { /* Tab aislada. */ }
    }
  }

  async function signOut() {
    try {
      const next = await accountRequest("logout", {});
      if (session?.user) {
        const prefix = accountStoragePrefix(session.user.id);
        for (const storage of [sessionStorage, localStorage]) {
          try {
            for (const key of Object.keys(storage)) {
              if (key.startsWith(prefix)) storage.removeItem(key);
            }
          } catch {
            // El cierre en el servidor ya se completó.
          }
        }
      }
      access(next);
    }
    catch { setNotice("No se pudo cerrar la sesión. Comprueba la conexión y vuelve a intentarlo."); }
  }

  if (!session) return (
    <main className="account-status">
      <img src="./brand.svg" alt="Morgenstern" width="48" height="48" />
      <p role="status">{notice || "Abriendo tu estudio…"}</p>
      {notice && <button className="account-submit" onClick={refresh}>Volver a intentar</button>}
    </main>
  );
  return <>
    {session.user
      ? <App key={session.user.id} account={session.user} onSignOut={signOut} chatEnabled={session.capabilities.chat} />
      : <AccountAccess onAccess={access} firstAccount={session.capabilities.firstAccount} />}
    {notice && <div className="account-notice" role="alert">{notice} <button onClick={refresh}>Reintentar</button></div>}
  </>;
}
