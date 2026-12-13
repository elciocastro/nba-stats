// Apostas: registro, conferência automática e desempenho (acerto real x chance).
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api2, apagarMultipla, Bet, MultiplaReg, multiplas, Resumo } from "../api";
import { baixarCsv, ddmm, Num } from "../components";
import { Esqueleto } from "../App";
import { StickyNote, Trash2 } from "lucide-react";
import { Aviso, StatusIcon } from "../icones";
import { ListaAlvos } from "../movimento";
import { confete } from "../confete";

const MK: Record<string, string> = { pts: "Pontos", reb: "Rebotes", ast: "Assist.", pra: "PRA", pr: "PR", pa: "PA", ra: "RA",
  fg3m: "3FM", fg3a: "3FA", fg2m: "2FM", fg2a: "2FA", ftm: "FTM", fta: "FTA", stl: "Roubos", blk: "Tocos", turnover: "Turnovers" };
const STATUS = ["pendente", "ganha", "perdida", "devolvida", "anulada"];

export default function Apostas() {
  const [status, setStatus] = useState<string | undefined>();
  const [todas, setTodas] = useState(false);
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["apostas", status, todas], queryFn: () => api2.apostas(status, todas) });
  const conferir = useMutation({ mutationFn: api2.conferir, onSuccess: (r) => {
    qc.invalidateQueries({ queryKey: ["apostas"] });
    const ganhas = (r.conferidas["ganha"] ?? 0) + (r.conferidas["múltipla ganha"] ?? 0);
    if (ganhas > 0) confete(Math.min(70 + ganhas * 25, 200));
  } });
  const apagar = useMutation({ mutationFn: api2.apagarAposta, onSuccess: () => qc.invalidateQueries({ queryKey: ["apostas"] }) });

  if (q.isLoading) return <Esqueleto />;
  if (q.error) return <div className="err">{String((q.error as Error).message)}</div>;
  const { apostas, desempenho: d, config, limites: lim, por_usuario } = q.data!;
  const g = d.geral;
  const cls = g.lucro_unidades > 0 ? "over" : g.lucro_unidades < 0 ? "under" : "";

  return (
    <>
      <div className="row" style={{ justifyContent: "space-between" }}>
        <h1>Apostas</h1>
        <span className="sp" style={{ flex: 1 }} />
        {por_usuario && <div className="seg">{([[false, "Minhas"], [true, "Todas"]] as const).map(([v, l]) =>
          <button key={l} className={v === todas ? "on" : ""} onClick={() => setTodas(v)}>{l}</button>)}</div>}
        <button className="btn" disabled={!apostas.length} onClick={() => baixarCsv("apostas", apostas.map((b) => ({ ...b, etiquetas: b.etiquetas.join(" | ") })),
          [["date", "Data"], ["jogador", "Jogador"], ["market", "Mercado"], ["side", "Lado"], ["line", "Linha"], ["odd", "Odd"],
           ["units", "Unidades"], ["bookmaker", "Casa"], ["prob", "Chance"], ["proj", "Projeção"], ["status", "Status"],
           ["actual", "Real"], ["profit_units", "Lucro (u)"], ["etiquetas", "Motivos"], ["note", "Nota"], ["usuario", "Quem"]])}>⤓ CSV</button>
        <button className="btn" disabled={conferir.isPending} onClick={() => conferir.mutate()}>
          {conferir.isPending ? "Conferindo…" : conferir.data ? `Conferidas: ${Object.values(conferir.data.conferidas).reduce((a, b) => a + b, 0)}` : "Conferir resultados"}</button>
      </div>
      <Limites l={lim} />
      {!g.apostas ? (
        <p className="muted">Nenhuma aposta simples registrada. Registre pela página do jogador ou pelo “+” das listas; múltiplas ficam mais abaixo.</p>
      ) : (
        <>
          <div className="kpis" style={{ marginTop: 12 }}>
            <div className="kpi"><div className="l">Apostas</div><div className="v"><Num v={g.apostas} /></div><div className="s">{g.pendentes} pendentes</div></div>
            <div className="kpi"><div className="l">Acerto</div><div className="v"><Num v={g.acerto_pct == null ? null : Math.round(g.acerto_pct)} suffix="%" /></div>
              <div className="s">{g.chance_media_pct == null ? "" : `chance média ${Math.round(g.chance_media_pct)}%`}</div></div>
            <div className="kpi"><div className="l">Lucro</div><div className={`v ${cls}`}><Num v={g.lucro_unidades} decimals={2} prefix={g.lucro_unidades > 0 ? "+" : ""} suffix=" u" /></div>
              <div className="s">{config.valor_unidade ? `${config.moeda} ${(g.lucro_unidades * config.valor_unidade).toFixed(2)}` : ""}</div></div>
            <div className="kpi"><div className="l">ROI</div><div className={`v ${cls}`}><Num v={g.roi_pct} decimals={1} prefix={(g.roi_pct ?? 0) > 0 ? "+" : ""} suffix="%" /></div>
              <div className="s">{g.unidades_apostadas} u apostadas</div></div>
            <div className="kpi" title="Retorno esperado de cada aposta pela odd justa (sem a margem) da casa no início do jogo"><div className="l">CLV</div>
              <div className={`v ${(g.clv_medio_pct ?? 0) > 0 ? "over" : (g.clv_medio_pct ?? 0) < 0 ? "under" : ""}`}><Num v={g.clv_medio_pct} decimals={1} prefix={(g.clv_medio_pct ?? 0) > 0 ? "+" : ""} suffix="%" /></div>
              <div className="s">{g.clv_n ? `${g.clv_positivo_pct}% bateram o fechamento (${g.clv_n})` : "sem odd de fechamento"}</div></div>
          </div>
          <p className="muted small">Acerto real × chance média calculada: se o acerto fica abaixo da chance por muitas apostas, o método está otimista. ROI só ganha significado depois de dezenas de apostas. CLV positivo (odd ou linha melhor que a do fechamento) é o sinal mais rápido de que as apostas têm valor.</p>
          {d.curva.length >= 2 && (
            <div className="chart"><ResponsiveContainer width="100%" height={200}>
              <AreaChart data={d.curva.map((c) => ({ ...c, x: ddmm(c.data) }))} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                <CartesianGrid vertical={false} stroke="var(--grid)" />
                <XAxis dataKey="x" tick={{ fill: "var(--muted)", fontSize: 11 }} /><YAxis tick={{ fill: "var(--muted)", fontSize: 11 }} />
                <Tooltip contentStyle={{ background: "var(--panel)", border: "1px solid var(--line)", color: "var(--text)" }} formatter={(v) => [`${v} u`, "lucro acumulado"]} />
                <Area dataKey="lucro_acumulado" stroke="#22c55e" fill="#22c55e" fillOpacity={0.12} />
              </AreaChart></ResponsiveContainer></div>
          )}
        </>
      )}

      <ListaAlvos />

      <h2>Registro</h2>
      <div className="tabs" style={{ marginBottom: 8 }}>
        <button className={`tab ${!status ? "on" : ""}`} onClick={() => setStatus(undefined)}>Todas</button>
        {STATUS.map((s) => <button key={s} className={`tab ${s === status ? "on" : ""}`} onClick={() => setStatus(s)}><StatusIcon s={s} /> {s}</button>)}
      </div>
      <div className="tw"><table className="t">
        <thead><tr><th>Jogador</th><th>Aposta</th><th>Odd</th><th>Unid.</th><th>Chance</th><th>Real</th><th>Lucro</th><th title="Contra a odd da casa no início do jogo">CLV</th><th>Data</th><th>Casa</th><th>Motivo</th>{todas && <th>Quem</th>}<th></th></tr></thead>
        <tbody>{apostas.map((b: Bet) => (
          <tr key={b.id}>
            <td><StatusIcon s={b.status} /> <b>{b.jogador}</b></td>
            <td>{b.side === "over" ? "Over" : "Under"} {b.line} {MK[b.market] ?? b.market}</td>
            <td>{b.odd.toFixed(2)}</td><td>{b.units}</td>
            <td>{b.prob == null ? "—" : `${Math.round(100 * b.prob)}%`}</td>
            <td>{b.actual ?? "—"}</td>
            <td className={b.profit_units == null ? "" : b.profit_units > 0 ? "over" : b.profit_units < 0 ? "under" : ""}>
              {b.profit_units == null ? "—" : `${b.profit_units > 0 ? "+" : ""}${b.profit_units.toFixed(2)}`}</td>
            <td><ClvCell c={b.clv} /></td>
            <td>{ddmm(b.date)}</td><td>{b.bookmaker ?? ""}</td>
            <td className="small" style={{ whiteSpace: "normal", minWidth: 120 }} title={b.note ?? ""}>{b.etiquetas.join(", ")}{b.note ? <> <StickyNote className="ico" size={13} aria-label="tem nota" /></> : null}</td>
            {todas && <td className="small">{b.usuario ?? "—"}</td>}
            <td><button className="star" title="Apagar" onClick={() => confirm(`Apagar a aposta em ${b.jogador}?`) && apagar.mutate(b.id)}><Trash2 size={15} /></button></td>
          </tr>))}
        </tbody></table>
        {!apostas.length && <div className="muted" style={{ padding: 12 }}>Nada aqui.</div>}
      </div>

      <Multiplas todas={todas} resumo={d.multiplas} />

      {g.conferidas > 0 && (
        <>
          <h2>Desempenho por grupo</h2>
          <div className="grid2">
            {([["etiqueta", "Por motivo (diário)"], ["mercado", "Por mercado"], ["unidades", "Por unidades"], ["faixa_chance", "Por faixa de chance calculada"], ["lado", "Over × under"]] as const).map(([k, title]) => (
              <div key={k}><div className="small muted" style={{ marginBottom: 4 }}>{title}</div><Group rows={d[k]} label={k === "mercado" ? (x) => MK[x] ?? x : (x) => x} /></div>))}
          </div>
        </>
      )}
    </>
  );
}

function Group({ rows, label }: { rows: Record<string, Resumo>; label: (k: string) => string }) {
  return (
    <div className="tw"><table className="t">
      <thead><tr><th>Grupo</th><th>Apostas</th><th>Acerto</th><th>Chance méd.</th><th>Lucro</th><th>ROI</th><th>CLV</th></tr></thead>
      <tbody>{Object.entries(rows).map(([k, v]) => (
        <tr key={k}><td>{label(k)}</td><td>{v.conferidas}</td><td>{v.acerto_pct == null ? "—" : `${v.acerto_pct}%`}</td>
          <td>{v.chance_media_pct == null ? "—" : `${v.chance_media_pct}%`}</td>
          <td className={v.lucro_unidades > 0 ? "over" : v.lucro_unidades < 0 ? "under" : ""}>{v.lucro_unidades}</td>
          <td>{v.roi_pct == null ? "—" : `${v.roi_pct}%`}</td>
          <td className={(v.clv_medio_pct ?? 0) > 0 ? "over" : (v.clv_medio_pct ?? 0) < 0 ? "under" : ""}>{v.clv_medio_pct == null ? "—" : `${v.clv_medio_pct > 0 ? "+" : ""}${v.clv_medio_pct}%`}</td></tr>))}
      </tbody></table></div>
  );
}

function ClvCell({ c }: { c: import("../api").Clv | null }) {
  if (!c) return <>—</>;
  const dica = `${c.fechada ? "Fechamento" : "Agora (o jogo não começou)"} na ${c.casa}: linha ${c.linha}, odd ${c.odd.toFixed(2)}`
    + ` · chance justa ${Math.round(100 * c.chance_justa)}%` + (c.linha_dif ? ` · ${c.linha_dif > 0 ? "+" : ""}${c.linha_dif} pt a favor` : "");
  return <span title={dica} className={c.clv_pct > 0 ? "over" : c.clv_pct < 0 ? "under" : ""} style={{ opacity: c.fechada ? 1 : 0.6 }}>
    {c.clv_pct > 0 ? "+" : ""}{c.clv_pct.toFixed(1)}%{c.fechada ? "" : "*"}</span>;
}

function Limites({ l }: { l: import("../api").Limites }) {
  const bar = (v: number, lim: number | null) => lim ? Math.min(100, Math.round(100 * v / lim)) : 0;
  const item = (label: string, v: number, lim: number | null) => (
    <div style={{ flex: 1, minWidth: 140 }}>
      <div className="small muted">{label}: <b style={{ color: lim && v > lim ? "var(--under)" : "var(--text)" }}>{v}</b>{lim ? ` de ${lim} u` : " u"}</div>
      {lim ? <div style={{ height: 6, background: "var(--panel2)", borderRadius: 3, marginTop: 4 }}>
        <div style={{ width: `${bar(v, lim)}%`, height: 6, borderRadius: 3, background: v > lim ? "var(--under)" : bar(v, lim) >= 80 ? "#f59e0b" : "var(--over)" }} /></div> : null}
    </div>);
  return (
    <div className="panel" style={{ margin: "12px 0" }}>
      <div className="row" style={{ gap: 18 }}>
        <b className="small">Jogo responsável</b>
        {item("Hoje", l.dia.unidades, l.dia.limite)}
        {item("Últimos 7 dias", l.semana.unidades, l.semana.limite)}
        <div className="small muted">Derrotas seguidas: <b style={{ color: l.limite_sequencia && l.sequencia_perdas >= l.limite_sequencia ? "var(--under)" : "var(--text)" }}>{l.sequencia_perdas}</b></div>
      </div>
      {l.avisos.length > 0 && <div className="small" style={{ color: "var(--warn-t)", marginTop: 6 }}><Aviso /> {l.avisos.join(" ")}</div>}
      <div className="muted small" style={{ marginTop: 4 }}>Limites em config/apostas.yaml. Ao passar, o site pede confirmação antes de registrar.</div>
    </div>
  );
}

/** Múltiplas registradas (página Criar aposta), com as pernas e o resumo à parte. */
function Multiplas({ todas, resumo }: { todas: boolean; resumo?: Resumo }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["multiplas", todas], queryFn: () => multiplas(todas) });
  const apagar = useMutation({ mutationFn: apagarMultipla, onSuccess: () => { qc.invalidateQueries({ queryKey: ["multiplas"] }); qc.invalidateQueries({ queryKey: ["apostas"] }); } });
  const lista = q.data?.multiplas ?? [];
  if (!lista.length) return null;
  const r = resumo;
  return (
    <>
      <h2>Múltiplas</h2>
      {r && r.conferidas > 0 && <p className="small" style={{ marginTop: 0 }}>{r.conferidas} conferidas · {r.ganhas} ganhas
        {r.acerto_pct != null ? ` (${String(r.acerto_pct)}%)` : ""}{r.chance_media_pct != null ? ` · chance média calculada ${String(r.chance_media_pct)}%` : ""}
        {" · lucro "}<b className={r.lucro_unidades > 0 ? "over" : r.lucro_unidades < 0 ? "under" : ""}>{r.lucro_unidades > 0 ? "+" : ""}{r.lucro_unidades} u</b>
        {r.roi_pct != null ? ` · ROI ${r.roi_pct > 0 ? "+" : ""}${String(r.roi_pct)}%` : ""}</p>}
      <div className="tw"><table className="t">
        <thead><tr><th style={{ textAlign: "left" }}>Pernas</th><th>Odd</th><th>Unid.</th><th title="Com a correlação, no registro">Chance</th><th>EV</th><th>Lucro</th><th>Data</th><th>Casa</th>{todas && <th>Quem</th>}<th></th></tr></thead>
        <tbody>{lista.map((m: MultiplaReg) => (
          <tr key={m.id}>
            <td style={{ textAlign: "left", whiteSpace: "normal", minWidth: 260 }}><StatusIcon s={m.status} /> <b>{m.pernas.length} pernas</b>
              {m.pernas.map((p) => <div key={p.id} className="small"><StatusIcon s={p.status} /> {p.jogador} {p.side === "over" ? "over" : "under"} {p.line} {MK[p.market] ?? p.market}
                {p.actual != null ? <span className="muted"> · fez {p.actual}</span> : null}</div>)}</td>
            <td>{m.odd.toFixed(2)}{m.odd_final != null && m.odd_final !== m.odd && m.status === "ganha" ? <div className="small muted">paga {m.odd_final.toFixed(2)}</div> : null}</td>
            <td>{m.units}</td>
            <td>{m.prob == null ? "—" : `${Math.round(100 * m.prob)}%`}{m.prob_ind != null && <div className="small muted">indep. {Math.round(100 * m.prob_ind)}%</div>}</td>
            <td className={m.ev == null ? "" : m.ev > 0 ? "over" : "under"}>{m.ev == null ? "—" : `${m.ev > 0 ? "+" : ""}${Math.round(100 * m.ev)}%`}</td>
            <td className={m.profit_units == null ? "" : m.profit_units > 0 ? "over" : m.profit_units < 0 ? "under" : ""}>
              {m.profit_units == null ? "—" : `${m.profit_units > 0 ? "+" : ""}${m.profit_units.toFixed(2)}`}</td>
            <td>{ddmm(m.date)}</td><td>{m.bookmaker ?? ""}</td>
            {todas && <td className="small">{m.usuario ?? "—"}</td>}
            <td><button className="star" title="Apagar" onClick={() => confirm("Apagar esta múltipla?") && apagar.mutate(m.id)}><Trash2 size={15} /></button></td>
          </tr>))}
        </tbody></table></div>
    </>
  );
}
