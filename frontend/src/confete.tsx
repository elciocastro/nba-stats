// Confete curto, uma vez só, quando uma aposta do diário bate. Só visual.
const CORES = ["#f59e0b", "#22c55e", "#3b82f6", "#ef4444", "#e6edf3", "#a855f7"];

export function confete(qtd = 90) {
  try {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const caixa = document.createElement("div");
    caixa.className = "confete";
    caixa.setAttribute("aria-hidden", "true");
    for (let i = 0; i < qtd; i++) {
      const p = document.createElement("i");
      const tam = 5 + Math.random() * 6;
      p.style.left = `${Math.random() * 100}%`;
      p.style.width = `${tam}px`;
      p.style.height = `${tam * (Math.random() < 0.5 ? 1 : 0.55)}px`;
      p.style.background = CORES[i % CORES.length];
      p.style.setProperty("--dx", `${(Math.random() * 2 - 1) * 120}px`);
      p.style.setProperty("--giro", `${(Math.random() * 2 - 1) * 900}deg`);
      p.style.animationDuration = `${1.6 + Math.random() * 1.4}s`;
      p.style.animationDelay = `${Math.random() * 0.5}s`;
      caixa.appendChild(p);
    }
    document.body.appendChild(caixa);
    window.setTimeout(() => caixa.remove(), 3600);
  } catch {
    /* sem DOM: ignora */
  }
}
