// Movimento da linha (abertura × agora) e alvos ("me avise quando..."). A regra fica em metrics/movimento.py e metrics/alvos.py.
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Alvo, alvos, apagarAlvo, criarAlvo, Movimento, movimento, nomeCasa } from "./api";
import { Recolhe } from "./components";

const MK: Record<string, string> = { pts: "Pontos", reb: "Rebotes", ast: "Assist.", pra: "PRA", fg3m: "3FM", pr: "PR", pa: "PA",
  ra: "RA", fg3a: "3FA", fg2m: "2FM", fg2a: "2FA", ftm: "FTM", fta: "FTA", stl: "Roubos", blk: "Tocos", turnover: "Turnovers" };
const hora = (iso: string) => new Date(iso).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
const v = (x: number) => String(x).replace(".", ",");

/** Selo "a linha mexeu": ▼1 (casa baixou a linha) ou "over +5pp" (a odd do over caiu). */
export function Mexeu({ m }: { m?: Movimento | null }) {
  if (!m?.mexeu) return null;
  const a = m.abertura, b = m.atual;
  const txt = m.dif_linha ? `${m.dif_linha > 0 ? "▲" : "▼"}${v(Math.abs(m.dif_linha))}`
    : `over ${m.dif_pp! > 0 ? "+" : ""}${Math.round(m.dif_pp!)}pp`;
  const dica = `${nomeCasa(m.casa)}: abriu ${a.linha} (over ${a.odd_over.toFixed(2)} / under ${a.odd_under.toFixed(2)}) às ${hora(a.visto_em)};`
    + ` agora ${b.linha} (over ${b.odd_over.toFixed(2)} / under ${b.odd_under.toFixed(2)})`;
  return <span className="chip mexeu" title={dica}>{txt}</span>;
}

/** Todas as versões da linha no dia, por casa. */
export function HistoricoLinha({ playerId, mercado, data }: { playerId: number; mercado: string; data: string }) {
  const q = useQuery({ queryKey: ["movimento", playerId, mercado, data], queryFn: () => movimento(playerId, mercado, data) });
  const casas = q.data?.casas ?? [];
  if (!casas.length) return null;
  const m = casas[0];
  return (
    <Recolhe className="o-extra" titulo="Movimento da linha"
      extra={m.mexeu ? `${nomeCasa(m.casa)}: ${m.abertura.linha} → ${m.atual.linha}` : "sem mudança relevante"}>
      <p className="muted small" style={{ marginTop: 0 }}>Cada linha é uma mudança que a carga viu (a cada 15 min). A primeira é a abertura.
        "Over %" é a chance que a casa dá ao over sem a margem.</p>
      {casas.map((c) => (
        <div key={c.casa} style={{ marginBottom: 10 }}>
          <b className="small">{nomeCasa(c.casa)}</b>
          <div className="tw"><table className="t">
            <thead><tr><th>Hora</th><th>Linha</th><th>Over</th><th>Under</th><th>Over %</th></tr></thead>
            <tbody>{c.pontos.map((p, i) => (
              <tr key={p.visto_em}><td>{hora(p.visto_em)}{i === 0 ? " · abertura" : ""}</td><td>{p.linha}</td>
                <td>{p.odd_over.toFixed(2)}</td><td>{p.odd_under.toFixed(2)}</td><td>{p.p_over == null ? "—" : `${Math.round(100 * p.p_over)}%`}</td></tr>))}
            </tbody></table></div>
        </div>))}
    </Recolhe>
  );
}

const TIPOS = { odd: "Odd chegar a", linha: "Linha chegar a", ev: "Valor esperado chegar a" } as const;

/** "Me avise quando...": cria alvos do jogador neste mercado e lista os que já existem. */
export function MeAvise({ playerId, mercado, linha, oo, ou }: { playerId: number; mercado: string; linha: number; oo: number; ou: number }) {
  const [lado, setLado] = useState<"over" | "under">("over");
  const [tipo, setTipo] = useState<keyof typeof TIPOS>("odd");
  const sugestao = (t: string, l: string) => t === "odd" ? ((l === "over" ? oo : ou) || 1.9) + 0.1 : t === "linha" ? linha + (l === "over" ? -1 : 1) : 5;
  const [valor, setValor] = useState(() => String(Math.round(sugestao("odd", "over") * 100) / 100));
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["alvos", playerId], queryFn: () => alvos(playerId) });
  const meus = (q.data?.alvos ?? []).filter((a) => a.market === mercado);
  const atualiza = () => { qc.invalidateQueries({ queryKey: ["alvos"] }); };
  const criar = useMutation({ mutationFn: () => criarAlvo({ player_id: playerId, mercado, lado, tipo,
    valor: tipo === "ev" ? Number(valor) / 100 : Number(valor) }), onSuccess: atualiza });
  const apagar = useMutation({ mutationFn: apagarAlvo, onSuccess: atualiza });
  const trocar = (t: keyof typeof TIPOS, l: "over" | "under") => { setTipo(t); setLado(l); setValor(String(Math.round(sugestao(t, l) * 100) / 100)); };
  return (
    <Recolhe className="o-extra" titulo="Me avise quando…" extra={meus.filter((a) => a.active).length ? `${meus.filter((a) => a.active).length} alvo(s) ativo(s)` : "aviso no Telegram"}>
      <div className="row" style={{ alignItems: "flex-end" }}>
        <div className="seg">{(["over", "under"] as const).map((l) =>
          <button key={l} className={l === lado ? "on" : ""} onClick={() => trocar(tipo, l)}>{l === "over" ? "Over" : "Under"}</button>)}</div>
        <select className="input" value={tipo} onChange={(e) => trocar(e.target.value as keyof typeof TIPOS, lado)}>
          {Object.entries(TIPOS).map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select>
        <label className="field">{tipo === "ev" ? "% ou mais" : tipo === "odd" ? "ou mais" : lado === "over" ? "ou menos" : "ou mais"}
          <input className="input" type="number" step={tipo === "linha" ? 0.5 : tipo === "odd" ? 0.05 : 1} value={valor} onChange={(e) => setValor(e.target.value)} /></label>
        <button className="btn primary" disabled={criar.isPending || valor === ""} onClick={() => criar.mutate()}>Criar alvo</button>
      </div>
      <div className="muted small" style={{ marginTop: 6 }}>Olha todas as casas a cada 5 minutos e avisa uma vez na sua conversa com o bot.</div>
      {criar.error && <div className="err small">{String((criar.error as Error).message)}</div>}
      {meus.length > 0 && <div style={{ marginTop: 8 }}>{meus.map((a) => <LinhaAlvo key={a.id} a={a} apagar={() => apagar.mutate(a.id)} />)}</div>}
    </Recolhe>
  );
}

function LinhaAlvo({ a, apagar, comJogador }: { a: Alvo; apagar: () => void; comJogador?: boolean }) {
  const agora = a.agora;
  const atual = !agora ? "sem linha das casas agora"
    : a.kind === "ev" ? `agora ${agora.ev == null ? "—" : `${agora.ev > 0 ? "+" : ""}${Math.round(100 * agora.ev)}%`} na ${nomeCasa(agora.casa)}`
    : a.kind === "odd" ? `agora ${agora.odd?.toFixed(2)} na ${nomeCasa(agora.casa)}` : `agora ${agora.linha} na ${nomeCasa(agora.casa)}`;
  return (
    <div className="alvo row">
      <span style={{ flex: 1, minWidth: 0 }}>
        {comJogador && <><Link to={`/jogador/${a.player_id}?mercado=${a.market}`}><b>{a.jogador}</b></Link> · {MK[a.market] ?? a.market} · </>}
        {a.descricao}
        <span className="muted small"> · {a.active ? atual : `✓ avisado ${a.triggered_at ? new Date(a.triggered_at).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : ""}`}</span>
      </span>
      <button className="btn" title="Apagar alvo" onClick={apagar}>×</button>
    </div>
  );
}

/** Todos os alvos da pessoa (página Apostas). */
export function ListaAlvos() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["alvos", "todos"], queryFn: () => alvos() });
  const apagar = useMutation({ mutationFn: apagarAlvo, onSuccess: () => qc.invalidateQueries({ queryKey: ["alvos"] }) });
  const lista = q.data?.alvos ?? [];
  return (
    <>
      <h2>Alvos</h2>
      {!lista.length ? <p className="muted small">Nenhum alvo. Na página do jogador, abra “Me avise quando…” para receber no Telegram quando a odd,
        a linha ou o valor esperado chegar no que você quer.</p>
        : <div className="panel">{lista.map((a) => <LinhaAlvo key={a.id} a={a} comJogador apagar={() => apagar.mutate(a.id)} />)}</div>}
    </>
  );
}
