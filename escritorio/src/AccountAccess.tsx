import { useState, type FormEvent } from "react";
import { ArrowRight, Eye, EyeOff, LoaderCircle } from "lucide-react";
import { accountRequest, type AccountSession } from "./account-api";

export default function AccountAccess({ onAccess, firstAccount }: {
  onAccess: (session: AccountSession) => void;
  firstAccount: boolean;
}) {
  const [register, setRegister] = useState(firstAccount);
  const [visible, setVisible] = useState(false);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (working) return;
    const data = new FormData(event.currentTarget);
    const fields: Record<string, string> = {
      email: String(data.get("email") || "").trim(),
      password: String(data.get("password") || ""),
    };
    if (register && !firstAccount) fields.invite = String(data.get("invite") || "").trim();
    setError("");
    setWorking(true);
    try {
      onAccess(await accountRequest(register ? "register" : "login", fields));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo abrir tu biblioteca.");
    } finally {
      setWorking(false);
    }
  }

  return (
    <main className="account-entry">
      <section className="account-picture" aria-label="Morgenstern, estudio de escritura">
        <div className="account-wordmark"><img src="./brand.svg" alt="" width="39" height="39" />Morgenstern</div>
        <div className="account-cover-title"><span>Estudio de escritura</span></div>
      </section>
      <section className="account-form-panel" aria-labelledby="entry-title">
        <div className="account-form-card">
          <h1 id="entry-title">{register ? "Crea tu cuenta" : "Abre tu estudio"}</h1>
          <p>{register ? (firstAccount ? "Crea tu biblioteca personal en este equipo." : "Usa tu invitación para crear una biblioteca de obras.") : "Entra para retomar tus obras desde este dispositivo."}</p>
          <form onSubmit={submit} key={String(register)}>
            <label htmlFor="account-email">Correo electrónico</label>
            <input id="account-email" name="email" type="email" autoComplete="email" required maxLength={254} inputMode="email" autoCapitalize="none" />
            <label htmlFor="account-password">Contraseña</label>
            <div className="account-password">
              <input id="account-password" name="password" type={visible ? "text" : "password"} autoComplete={register ? "new-password" : "current-password"} required minLength={register ? 12 : undefined} aria-describedby={register ? "password-help" : undefined} />
              <button type="button" aria-label={visible ? "Ocultar contraseña" : "Mostrar contraseña"} aria-pressed={visible} onClick={() => setVisible(!visible)}>{visible ? <EyeOff size={18} /> : <Eye size={18} />}</button>
            </div>
            {register && <>
              <small id="password-help">Utiliza al menos 12 caracteres.</small>
              {!firstAccount && <><label htmlFor="account-invite">Código de invitación</label>
              <input id="account-invite" name="invite" autoComplete="off" autoCapitalize="none" required spellCheck={false} /></>}
            </>}
            {error && <p className="account-error" role="alert">{error}</p>}
            <button className="account-submit" type="submit" disabled={working}>
              {working ? "Abriendo…" : register ? "Crear mi biblioteca" : "Entrar"}
              {working ? <LoaderCircle size={17}/> : <ArrowRight size={17}/>}
            </button>
          </form>
          <button type="button" className="account-mode" disabled={working} onClick={() => { setRegister(!register); setVisible(false); setError(""); }}>
            {register ? "Ya tengo una cuenta" : firstAccount ? "Crear mi cuenta" : "Tengo una invitación"}
          </button>
        </div>
      </section>
    </main>
  );
}
