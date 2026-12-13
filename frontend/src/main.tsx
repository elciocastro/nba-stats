import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/instrument-sans";
import "@fontsource/barlow-condensed/700.css";
import "@fontsource/barlow-condensed/800.css";
import App from "./App";
import "./styles.css";
import { ligarIndicadores } from "./indicador";
import { recarregarUmaVez } from "./recarregar";

ligarIndicadores();

// arquivo de uma versão antiga do site (404 depois de atualizar): recarrega uma vez
window.addEventListener("vite:preloadError", (e) => { if (recarregarUmaVez()) e.preventDefault(); });

createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);

// PWA: instala no celular e abre sem conexão (só o casco; os dados vêm da API)
if ("serviceWorker" in navigator && import.meta.env.PROD) {
  window.addEventListener("load", () => { navigator.serviceWorker.register("/sw.js").catch(() => null); });
}
