import { createRoot } from "react-dom/client";
import { lazy, Suspense } from "react";
import App from "./App";
import { nativeDesktop } from "./api";
import "@fontsource/dm-sans/latin-400.css";
import "@fontsource/dm-sans/latin-500.css";
import "@fontsource/dm-sans/latin-600.css";
import "@fontsource/literata/latin-400.css";
import "@fontsource/literata/latin-500.css";
import "./styles.css";

const hosted = !nativeDesktop && !import.meta.env.DEV;
const WebStudio = lazy(() => import("./WebStudio"));

createRoot(document.getElementById("root")!).render(hosted
  ? <Suspense fallback={<p role="status">Abriendo el estudio…</p>}><WebStudio /></Suspense>
  : <App />);

if (hosted && "serviceWorker" in navigator && window.isSecureContext) {
  void navigator.serviceWorker.register("./studio-worker.js").catch(() => {
    // La edición en el navegador funciona también sin instalación.
  });
}
