// Movimento da linha (abertura × agora) e alvos ("me avise quando..."). A regra fica em metrics/movimento.py e metrics/alvos.py.
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Alvo, alvos, apagarAlvo, criarAlvo, Movimento, movimento, nomeCasa } from "./api";
import { Recolhe } from "./components";
import { t, locale, nomeMk } from "./i18n";

const hora = (iso: string) => new Date(iso).toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit" });
const v = (x: number) => String(x);

/** Selo "a linha mexeu": ▼1 (casa baixou a linha) ou "over +5pp" (a odd do over caiu). */
export function Mexeu({ m }: { m?: Movimento | null }) {
  if (!m?.mexeu) return null;
  const a = m.abertura, b = m.atual;
  const txt = m.dif_linha ? `${m.dif_linha > 0 ? "▲" : "▼"}${v(Math.abs(m.dif_linha))}`
    : `over ${m.dif_pp! > 0 ? "+" : ""}${Math.round(m.dif_pp!)}pp`;
  const dica = t("mv.abriu", { casa: nomeCasa(m.casa), l1: a.linha, o1: a.odd_over.toFixed(2), u1: a.odd_under.toFixed(2), h1: hora(a.visto_em),
    l2: b.linha, o2: b.odd_over.toFixed(2), u2: b.odd_under.toFixed(2) });
  return <span className="chip mexeu" title={dica}>{txt}</span>;
}

/** Todas as versões da linha no dia, por casa. */
export function HistoricoLinha({ playerId, mercado, data }: { playerId: number; mercado: string; data: string }) {
  const q = useQuery({ queryKey: ["movimento", playerId, mercado, data], queryFn: () => movimento(playerId, mercado, data) });
  const casas = q.data?.casas ?? [];
  if (!casas.length) return null;
  const m = casas[0];
  return (
    <Recolhe className="o-extra" titulo={t("mv.titulo")}
      extra={m.mexeu ? `${nomeCasa(m.casa)}: ${m.abertura.linha} → ${m.atual.linha}` : t("mv.semMudanca")}>
      <p className="muted small" style={{ marginTop: 0 }}>{t("mv.expl")}</p>
      {casas.map((c) => (
        <div key={c.casa} style={{ marginBottom: 10 }}>
          <b className="small">{nomeCasa(c.casa)}</b>
          <div className="tw"><table className="t">
            <thead><tr><th>{t("mv.hora")}</th><th>{t("mv.linha")}</th><th>Over</th><th>Under</th><th>Over %</th></tr></thead>
            <tbody>{c.pontos.map((p, i) => (
              <tr key={p.visto_em}><td>{hora(p.visto_em)}{i === 0 ? t("mv.abertura") : ""}</td><td>{p.linha}</td>
                <td>{p.odd_over.toFixed(2)}</td><td>{p.odd_under.toFixed(2)}</td><td>{p.p_over == null ? "—" : `${Math.round(100 * p.p_over)}%`}</td></tr>))}
            </tbody></table></div>
        </div>))}
    </Recolhe>
  );
}

const TIPOS = { odd: t("al.odd"), linha: t("al.linha"), ev: t("al.ev") };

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
  const trocar = (tp: keyof typeof TIPOS, l: "over" | "under") => { setTipo(tp); setLado(l); setValor(String(Math.round(sugestao(tp, l) * 100) / 100)); };
  return (
    <Recolhe className="o-extra" titulo={t("al.titulo")} extra={meus.filter((a) => a.active).length ? t("al.ativos", { n: meus.filter((a) => a.active).length }) : t("al.telegram")}>
      <div className="row" style={{ alignItems: "flex-end" }}>
        <div className="seg">{(["over", "under"] as const).map((l) =>
          <button key={l} className={l === lado ? "on" : ""} onClick={() => trocar(tipo, l)}>{l === "over" ? "Over" : "Under"}</button>)}</div>
        <select className="input" value={tipo} onChange={(e) => trocar(e.target.value as keyof typeof TIPOS, lado)}>
          {Object.entries(TIPOS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <label className="field">{tipo === "ev" ? t("al.pctMais") : tipo === "odd" ? t("al.ouMais") : lado === "over" ? t("al.ouMenos") : t("al.ouMais")}
          <input className="input" type="number" step={tipo === "linha" ? 0.5 : tipo === "odd" ? 0.05 : 1} value={valor} onChange={(e) => setValor(e.target.value)} /></label>
        <button className="btn primary" disabled={criar.isPending || valor === ""} onClick={() => criar.mutate()}>{t("al.criar")}</button>
      </div>
      <div className="muted small" style={{ marginTop: 6 }}>{t("al.expl")}</div>
      {criar.error && <div className="err small">{String((criar.error as Error).message)}</div>}
      {meus.length > 0 && <div style={{ marginTop: 8 }}>{meus.map((a) => <LinhaAlvo key={a.id} a={a} apagar={() => apagar.mutate(a.id)} />)}</div>}
    </Recolhe>
  );
}

function LinhaAlvo({ a, apagar, comJogador }: { a: Alvo; apagar: () => void; comJogador?: boolean }) {
  const agora = a.agora;
  const atual = !agora ? t("al.semLinha")
    : t("al.agoraNa", { casa: nomeCasa(agora.casa), x: a.kind === "ev" ? (agora.ev == null ? "—" : `${agora.ev > 0 ? "+" : ""}${Math.round(100 * agora.ev)}%`)
      : a.kind === "odd" ? (agora.odd?.toFixed(2) ?? "—") : String(agora.linha) });
  return (
    <div className="alvo row">
      <span style={{ flex: 1, minWidth: 0 }}>
        {comJogador && <><Link to={`/jogador/${a.player_id}?mercado=${a.market}`}><b>{a.jogador}</b></Link> · {nomeMk(a.market)} · </>}
        {a.descricao}
        <span className="muted small"> · {a.active ? atual : t("al.avisado", { q: a.triggered_at ? new Date(a.triggered_at).toLocaleString(locale, { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "" })}</span>
      </span>
      <button className="btn" title={t("al.apagar")} onClick={apagar}>×</button>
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
      <h2>{t("al.alvos")}</h2>
      {!lista.length ? <p className="muted small">{t("al.nenhum1")}</p>
        : <div className="panel">{lista.map((a) => <LinhaAlvo key={a.id} a={a} comJogador apagar={() => apagar.mutate(a.id)} />)}</div>}
    </>
  );
}
