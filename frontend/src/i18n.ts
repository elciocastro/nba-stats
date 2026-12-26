// Idioma do site: pt-BR ou inglês. Cada texto fica com as duas versões lado a
// lado em textos.ts ([português, inglês]); faltar uma quebra o build.
// O Telegram continua só em português (é montado no servidor).
import { TEXTOS } from "./textos";

export type Idioma = "pt" | "en";
export type Chave = keyof typeof TEXTOS;

const inicial = (): Idioma => {
  try {
    const s = localStorage.getItem("idioma");
    if (s === "pt" || s === "en") return s;
  } catch { /* sem storage */ }
  return (navigator.language || "pt").toLowerCase().startsWith("pt") ? "pt" : "en";
};

export const idioma: Idioma = inicial();
/** Locale para datas e números (os decimais já usam ponto nos dois). */
export const locale = idioma === "pt" ? "pt-BR" : "en-US";
document.documentElement.lang = locale;

/** Troca o idioma e recarrega a página (tudo é montado de novo no idioma novo). */
export function trocarIdioma(i: Idioma) {
  try { localStorage.setItem("idioma", i); } catch { /* sem storage */ }
  window.location.reload();
}

/** Texto no idioma atual; ``{nome}`` no texto é trocado por ``vars.nome``. */
export function t(chave: Chave, vars?: Record<string, string | number>): string {
  let s: string = TEXTOS[chave][idioma === "pt" ? 0 : 1];
  if (vars) for (const [k, v] of Object.entries(vars)) s = s.split(`{${k}}`).join(String(v));
  return s;
}

/** Singular ou plural: n(3, "jogo.um", "jogo.varios") com {n} no texto. */
export function tn(n: number, um: Chave, varios: Chave, vars?: Record<string, string | number>): string {
  return t(n === 1 ? um : varios, { n, ...vars });
}

/** Nome curto do mercado (Pontos, Rebotes…); siglas como PRA ficam como estão. */
export function nomeMk(m: string): string {
  const k = `mk.${m}`;
  return k in TEXTOS ? t(k as Chave) : ({ fg3m: "3FM", fg3a: "3FA", fg2m: "2FM", fg2a: "2FA" } as Record<string, string>)[m] ?? m.toUpperCase();
}
