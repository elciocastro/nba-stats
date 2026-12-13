// Registro rápido de aposta, direto das listas (Início, Valor, Props), sem abrir a página do jogador.
import { Aviso } from "./icones";
// A chance e a projeção do momento são calculadas no servidor, como no registro completo.
import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api2, LimiteError, nomeCasa } from "./api";
import { useMultipla } from "./multipla";

export type Prop = { player_id: number; jogador: string; mercado: string; lado: string | null; linha: number | null;
  linha_ref?: boolean; odd?: number | null; odd_over?: number | null; odd_under?: number | null; casa?: string | null };

const NOME: Record<string, string> = { pts: "Pontos", reb: "Rebotes", ast: "Assist.", pra: "PRA", fg3m: "3FM", pr: "PR", pa: "PA",
  ra: "RA", fg3a: "3FA", fg2m: "2FM", fg2a: "2FA", ftm: "FTM", fta: "FTA", stl: "Roubos", blk: "Tocos", turnover: "Turnovers" };

const ler = (k: string, padrao: string) => { try { return localStorage.getItem(k) ?? padrao; } catch { return padrao; } };
const gravar = (k: string, v: string) => { try { localStorage.setItem(k, v); } catch { /* sem storage */ } };

/** Botão "+ apostar" que abre o registro já preenchido. Não deixa o clique abrir a linha de baixo. */
export function Registrar({ p, data, rotulo = "+ apostar" }: { p: Prop; data: string; rotulo?: string }) {
  const [aberto, setAberto] = useState(false);
  if (p.linha == null) return null;
  return (
    <>
      <button className="btn apostar" title="Registrar esta aposta" onClick={(e) => { e.stopPropagation(); setAberto(true); }}>{rotulo}</button>
      {/* no body: dentro de um card com animação o "fixed" ficaria preso a ele, atrás da barra de baixo */}
      {aberto && createPortal(<Janela p={p} data={data} fechar={() => setAberto(false)} />, document.body)}
    </>
  );
}

function Janela({ p, data, fechar }: { p: Prop; data: string; fechar: () => void }) {
  const [lado, setLado] = useState<"over" | "under">(p.lado === "under" ? "under" : "over");
  const oddDe = (l: string) => (l === p.lado && p.odd) || (l === "over" ? p.odd_over : p.odd_under) || null;
  const [linha, setLinha] = useState(String(p.linha ?? ""));
  const [odd, setOdd] = useState(() => String(oddDe(lado) ?? ""));
  const [un, setUn] = useState(() => Number(ler("unidades", "1")) || 1);
  const [casa, setCasa] = useState(() => (p.casa && p.casa !== "manual" ? nomeCasa(p.casa) : ler("casa", "")));
  const qc = useQueryClient();
  const mult = useMultipla();
  const [naMultipla, setNaMultipla] = useState(false);
  const paraMultipla = () => {
    mult.adicionar({ player_id: p.player_id, jogador: p.jogador, mercado: p.mercado, lado, linha: Number(linha),
      odd: Number(odd) > 1 ? Number(odd) : null }, data);
    setNaMultipla(true); setTimeout(fechar, 700);
  };
  const corpo = (confirmar = false) => ({ data, player_id: p.player_id, mercado: p.mercado, lado, linha: Number(linha),
    odd: Number(odd), unidades: un, casa: casa || undefined, confirmar });
  const m = useMutation({
    mutationFn: async () => {
      try { return await api2.apostar(corpo()); } catch (e) {
        if (e instanceof LimiteError && confirm(`${e.avisos.join("\n")}\n\nRegistrar mesmo assim?`)) return api2.apostar(corpo(true));
        throw e;
      }
    },
    onSuccess: () => {
      gravar("casa", casa); gravar("unidades", String(un));
      qc.invalidateQueries({ queryKey: ["apostas"] }); qc.invalidateQueries({ queryKey: ["apostasVivas"] });
      setTimeout(fechar, 900);
    },
  });
  useEffect(() => {
    const esc = (e: KeyboardEvent) => e.key === "Escape" && fechar();
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [fechar]);
  const ok = Number(odd) > 1 && linha !== "" && !Number.isNaN(Number(linha));
  const trocar = (l: "over" | "under") => { setLado(l); setOdd(String(oddDe(l) ?? "")); };
  return (
    <div className="janela-fundo" onClick={(e) => { e.stopPropagation(); fechar(); }} onKeyDown={(e) => e.stopPropagation()}>
      <form className="janela panel" onClick={(e) => e.stopPropagation()}
        onSubmit={(e) => { e.preventDefault(); if (ok && !m.isPending && !m.isSuccess) m.mutate(); }}>
        <div className="row" style={{ justifyContent: "space-between" }}>
          <b>{p.jogador}</b><button type="button" className="btn" onClick={fechar} aria-label="Fechar">×</button>
        </div>
        <div className="muted small">{NOME[p.mercado] ?? p.mercado}{p.linha_ref ? " · linha de referência (L10): confira a da casa" : ""}</div>
        <div className="row" style={{ marginTop: 10 }}>
          <div className="seg">{(["over", "under"] as const).map((l) =>
            <button type="button" key={l} className={l === lado ? "on" : ""} onClick={() => trocar(l)}>{l === "over" ? "Over" : "Under"}</button>)}</div>
          <div className="seg">{[0.5, 1, 2].map((u) =>
            <button type="button" key={u} className={u === un ? "on" : ""} onClick={() => setUn(u)}>{u}u</button>)}</div>
        </div>
        <div className="row" style={{ marginTop: 10, alignItems: "flex-end" }}>
          <label className="field">Linha<input className="input" type="number" step={0.5} value={linha} onChange={(e) => setLinha(e.target.value)} /></label>
          <label className="field">Odd<input className="input" type="number" step={0.01} value={odd} autoFocus={!odd}
            onChange={(e) => setOdd(e.target.value)} /></label>
          <label className="field">Casa<input className="input" value={casa} placeholder="opcional" onChange={(e) => setCasa(e.target.value)} /></label>
        </div>
        <button className="btn primary" style={{ marginTop: 12, width: "100%" }} disabled={!ok || m.isPending || m.isSuccess} autoFocus={!!odd}>
          {m.isSuccess ? `Registrada ✓${m.data?.chance != null ? ` · chance ${Math.round(100 * m.data.chance)}%` : ""}`
            : `Registrar ${lado} ${linha} · ${un}u`}</button>
        <button type="button" className="btn" style={{ marginTop: 8, width: "100%" }} disabled={linha === "" || naMultipla}
          onClick={paraMultipla}>{naMultipla ? `Na múltipla ✓ (${mult.pernas.length})` : "+ Adicionar à múltipla"}</button>
        {m.error && !(m.error instanceof LimiteError) && <div className="err small">{String((m.error as Error).message)}</div>}
        {m.data?.avisos?.length ? <div className="small" style={{ color: "var(--warn-t)", marginTop: 6 }}><Aviso /> {m.data.avisos.join(" ")}</div> : null}
      </form>
    </div>
  );
}
