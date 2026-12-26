// Pernas da múltipla guardadas no aparelho (o "boletim"). A conta da chance com correlação fica em metrics/multipla.py.
import { useEffect, useState } from "react";
import { NavLink, useLocation } from "react-router-dom";
import { tn } from "./i18n";

export type Perna = { player_id: number; jogador: string; mercado: string; lado: "over" | "under"; linha: number; odd?: number | null };
type Boletim = { data: string | null; pernas: Perna[] };

const KEY = "multipla";
const EVENTO = "multipla-mudou";

function ler(): Boletim {
  try { const b = JSON.parse(localStorage.getItem(KEY) ?? "null"); if (b && Array.isArray(b.pernas)) return b; } catch { /* sem storage */ }
  return { data: null, pernas: [] };
}

function gravar(b: Boletim) {
  try { localStorage.setItem(KEY, JSON.stringify(b)); } catch { /* sem storage */ }
  window.dispatchEvent(new Event(EVENTO));
}

const mesma = (a: Perna, b: Perna) => a.player_id === b.player_id && a.mercado === b.mercado;

/** Boletim compartilhado entre as telas (e entre abas, pelo evento storage). */
export function useMultipla() {
  const [b, setB] = useState(ler);
  useEffect(() => {
    const atualiza = () => setB(ler());
    window.addEventListener(EVENTO, atualiza);
    window.addEventListener("storage", atualiza);
    return () => { window.removeEventListener(EVENTO, atualiza); window.removeEventListener("storage", atualiza); };
  }, []);
  return {
    data: b.data, pernas: b.pernas,
    /** Outro dia limpa as pernas antigas; o mesmo jogador e mercado troca a perna. */
    adicionar: (p: Perna, data: string) => {
      const atual = ler();
      const pernas = atual.data === data ? atual.pernas.filter((x) => !mesma(x, p)) : [];
      gravar({ data, pernas: [...pernas, p] });
    },
    tirar: (i: number) => { const atual = ler(); gravar({ ...atual, pernas: atual.pernas.filter((_, j) => j !== i) }); },
    trocar: (i: number, p: Partial<Perna>) => { const atual = ler(); gravar({ ...atual, pernas: atual.pernas.map((x, j) => (j === i ? { ...x, ...p } : x)) }); },
    limpar: () => gravar({ data: null, pernas: [] }),
  };
}

/** Atalho fixo para a múltipla quando há pernas (some na própria página). */
export function BarraMultipla() {
  const { pernas } = useMultipla();
  const { pathname } = useLocation();
  if (!pernas.length || pathname === "/multipla") return null;
  return <NavLink to="/multipla" className="barra-multipla">{tn(pernas.length, "mu.barraUm", "mu.barraVarias")}</NavLink>;
}
