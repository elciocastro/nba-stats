import { type CSSProperties, useEffect, useMemo, useState } from "react";
import { corTime } from "../cores";
import { Aviso } from "../icones";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import {
  Bar, BarChart, CartesianGrid, Cell, ComposedChart, LabelList, Line, ReferenceLine, ResponsiveContainer,
  Tooltip, XAxis, YAxis,
} from "recharts";
import { createColumnHelper, flexRender, getCoreRowModel, getSortedRowModel, SortingState, useReactTable } from "@tanstack/react-table";
import { api, api2, CasaOdd, Degrau, Detalhe, JogoLog, LimiteError, LinhasJogo, nomeCasa } from "../api";
import { usePrefs, Esqueleto } from "../App";
import { HistoricoLinha, MeAvise, Mexeu } from "../movimento";
import { ddmm, heat, num, pct, Photo, Recolhe, SealBadge, Star, useCelular, useFavs } from "../components";
import { t } from "../i18n";

const MARKETS: Record<string, string> = {
  pts: t("mk.pts"), reb: t("mk.reb"), ast: t("mk.ast"), pra: "PRA", pr: "PR", pa: "PA", ra: "RA", fg3m: "3FM",
  fg3a: "3FA", fg2m: "2FM", fg2a: "2FA", ftm: "FTM", fta: "FTA", stl: t("mk.stl"), blk: t("mk.blk"), turnover: t("mk.turnover"),
};
/** V/D do servidor vira W/L em inglês. */
const resultado = (r: string) => (r === "V" ? t("ini.cV") : r === "D" ? t("ini.cD") : r);
// "Sem lavada" usa a margem de config/projecao.yaml (lavada.margem, vem em /api/meta)
let LAVADA = 20;
const SPLITS: Record<string, (g: JogoLog) => boolean> = {
  [t("jg.casaS")]: (g) => g.em_casa, [t("jg.foraS")]: (g) => !g.em_casa, [t("jg.vitoria")]: (g) => g.resultado === "V",
  [t("jg.derrota")]: (g) => g.resultado === "D", [t("jg.semDescanso")]: (g) => g.descanso === 0,
  [t("jg.semLavada")]: (g) => g.margem == null || Math.abs(g.margem) < LAVADA,
};
const LOG_COLS: [string, string][] = [["minutes", "Min"], ["pts", "PTS"], ["reb", "REB"], ["ast", "AST"],
  ["pra", "PRA"], ["fg3m", "3PM"], ["stl", t("jg.rou")], ["blk", t("jg.toc")]];

export default function JogadorPage() {
  const { id } = useParams();
  const [sp, setSp] = useSearchParams();
  const mercado = sp.get("mercado") ?? "pts";
  const { data, betaniag } = usePrefs();
  const meta = useQuery({ queryKey: ["meta"], queryFn: api.meta });
  if (meta.data?.lavada) LAVADA = meta.data.lavada;
  const q = useQuery({ queryKey: ["jogador", id, data, mercado, betaniag],
                       queryFn: () => api.jogador(Number(id), data, mercado, betaniag) });
  const nav = useNavigate();

  return (
    <>
      <a href="#" className="muted small" onClick={(e) => { e.preventDefault(); if (window.history.length > 1) nav(-1); else nav("/props"); }}>{t("jg.voltar")}</a>
      <a href="/glossario" className="muted small" style={{ float: "right" }} onClick={(e) => { e.preventDefault(); nav("/glossario"); }}>{t("jg.siglas")}</a>
      <div className="tabs" style={{ margin: "10px 0" }}>
        {Object.entries(MARKETS).map(([k, v]) => (
          <button key={k} className={`tab ${k === mercado ? "on" : ""}`} onClick={() => setSp({ mercado: k })}>{v}</button>
        ))}
      </div>
      {q.isLoading && <Esqueleto />}
      {q.error && <div className="err">{String((q.error as Error).message)}</div>}
      {q.data && <Body d={q.data} mercado={mercado} data={data} />}
    </>
  );
}

function SemJogo({ d, data }: { d: Detalhe; data: string }) {
  const { setData } = usePrefs();
  const px = d.proximo_jogo;
  const tx = d.ultima_transacao;
  const motivo = d.sem_time ? t("jg.dispensado", { d: ddmm(tx!.data) })
    : px && px.data === data ? (tx ? t("jg.chegou", { time: d.time ?? "", d: ddmm(tx.data) })
      : t("jg.foraLista"))
    : t("jg.semJogo", { d: ddmm(data) });
  return (
    <div className="panel" style={{ borderColor: "var(--hover-line)" }}>
      <b>{t("jg.semProj")}</b>
      <div className="small" style={{ marginTop: 6 }}>{motivo}</div>
      {px && px.data !== data && (
        <div className="row" style={{ marginTop: 8 }}>
          <span className="small">{t("jg.proximo")} <b>{ddmm(px.data)} {px.em_casa ? "vs" : "@"} {px.adversario}</b> <span className="muted">{px.status}</span></span>
          <button className="btn primary" onClick={() => setData(px.data)}>{t("jg.verProj")}</button>
        </div>)}
    </div>
  );
}

function Body({ d, mercado, data }: { d: Detalhe; mercado: string; data: string }) {
  const fav = useFavs();
  const sj = !!d.sem_jogo;
  const cel = useCelular();
  const { atual, anterior } = d.rotulos;
  const [win, setWin] = useState("L10");
  const [split, setSplit] = useState<string | null>(null);
  const [line, setLine] = useState(d.linha ?? 0.5);
  const [oo, setOo] = useState(d.odd_over ?? 0);
  const [ou, setOu] = useState(d.odd_under ?? 0);
  const expMin = d.proj_detalhe?.minutos ?? null;
  const [mins, setMins] = useState(expMin ? Math.round(expMin) : 30);
  useEffect(() => { setLine(d.linha ?? 0.5); setOo(d.odd_over ?? 0); setOu(d.odd_under ?? 0); }, [d.player_id, mercado, d.linha]);

  const proj = d.proj != null && expMin ? (d.proj * mins) / expMin : d.proj;
  const ch = useQuery({ queryKey: ["chance", mercado, proj?.toFixed(2), line, oo, ou], enabled: proj != null,
                        queryFn: () => api.chance(mercado, proj!, line, oo, ou) });
  const mod = ch.data?.p_over_modelo ?? null, mkt = ch.data?.p_over_mercado ?? null;
  const fonte = (lado: "over" | "under") => mkt == null || mod == null ? null
    : t("jg.fonte", { m: Math.round(100 * (lado === "over" ? mod : 1 - mod)), c: Math.round(100 * (lado === "over" ? mkt : 1 - mkt)) });
  const po = ch.data?.p_over ?? null;
  const push = ch.data?.p_push ?? 0;  // linha inteira: o empate devolve a aposta
  const qc = useQueryClient();
  const save = useMutation({
    mutationFn: () => api.salvarLinha({ data, player_id: d.player_id, mercado, linha: line,
                                        odd_over: oo || null, odd_under: ou || null }),
    onSuccess: () => qc.invalidateQueries(),
  });

  const games = useMemo(() => {
    let pool = d.log.filter((g) => !split || SPLITS[split](g));
    if (win === "H2H") return pool.filter((g) => g.opp_id === d.adversario_id).slice(0, 20);
    if (win === "PO") return (d.playoffs ?? []).filter((g) => !split || SPLITS[split](g));
    if (win === anterior) return pool.filter((g) => g.season === d.temporada_atual - 1).slice(0, 41);
    pool = pool.filter((g) => g.season === d.temporada_atual);
    return win === atual ? pool : pool.slice(0, Number(win.slice(1)));
  }, [d, win, split, atual, anterior]);

  const over = games.filter((g) => (g[mercado] as number) > line).length;
  const avg = games.length ? games.reduce((a, g) => a + (g[mercado] as number), 0) / games.length : 0;
  const ev = [["over", po, oo], ["under", po == null ? null : 1 - po, ou]]
    .filter(([, p, o]) => p != null && o)
    .map(([l, p, o]) => [l, (1 - push) * ((p as number) * (o as number) - 1)] as const)
    .sort((a, b) => b[1] - a[1])[0];

  const chartData = [...games].reverse().map((g) => ({
    x: `${ddmm(g.data)} ${g.em_casa ? "vs" : "@"}${g.adv}`, v: g[mercado] as number,
    min: Math.round(g.minutes), usadas: g.usadas, res: g.resultado,
  }));

  return (
    <>
      <div className="hero" style={{ "--cor-time": corTime(d.time) } as CSSProperties}>
        <Photo id={d.player_id} big />
        <div>
          <div className="n">{d.jogador} <SealBadge s={d.selo} />
            <Star on={fav.has("jogador", d.player_id)} onClick={() => fav.toggle("jogador", d.player_id, d.jogador)} /></div>
          {d.jogo ? <div className="muted">{d.time} x {d.adversario} · {MARKETS[mercado]} · {d.grupo ?? "?"} / {d.posicao_est ?? "?"} {t("jg.estimada")} · {d.jogo.status}
            {d.jogo.validacao && <span className={`chip ${d.jogo.validacao.status === "validada" ? "ok" : "hot"}`} style={{ marginLeft: 8 }}
              title={d.jogo.validacao.motivo}>{d.jogo.validacao.status}</span>}</div>
            : <div className="muted">{d.time ?? t("jg.semTime")} · {MARKETS[mercado]} · {d.grupo ?? "?"} · {t("jg.jogosEm", { n: d.jogos, t: atual })}</div>}
          {d.lesao && <div style={{ marginTop: 6 }}><span className="tag">{d.lesao}</span> <span className="muted small">{d.lesao_motivo}</span></div>}
        </div>
      </div>

      <div className="split jog">
        <div className="col" style={{ display: "flex", flexDirection: "column", gap: 14, minWidth: 0 }}>
          <div className="heat o-heat">
            {Object.entries(d.janelas).map(([k, w], i) => (
              <div key={k} style={{ ...heat(w.pct), "--i": i } as CSSProperties} onClick={() => setWin(k)}>
                <div className="l">{k}</div><div className="v">{w.pct == null ? "—" : `${w.pct}%`}</div>
                <div className="s">{w.jogos ? `${w.over}/${w.jogos - (w.empates ?? 0)}${w.empates ? ` · ${t("jg.emp", { n: w.empates })}` : ""} · ${t("jg.med", { v: w.media ?? "—" })}` : t("jg.semJogos")}</div>
              </div>
            ))}
          </div>
          <div className="row o-janelas">
            <div className="seg">{["L5", "L10", "L20", atual, "H2H", anterior, ...(d.playoffs?.length ? ["PO"] : [])].map((w) => (
              <button key={w} className={w === win ? "on" : ""} onClick={() => setWin(w)}>{w}</button>))}</div>
            <div className="tabs">{Object.keys(SPLITS).map((s) => (
              <button key={s} className={`tab ${s === split ? "on" : ""}`} onClick={() => setSplit(s === split ? null : s)}>{s}</button>))}</div>
          </div>
          <div className="o-conta"><b>{t("jg.acimaDe", { k: over, n: games.length, l: line })}</b> <span className="muted">{t("jg.media", { v: avg.toFixed(1) })}{split ? ` · ${split}` : ""}</span></div>
          <div className="chart o-graf">
            <ResponsiveContainer width="100%" height={cel ? 220 : 300}>
              <BarChart data={chartData} margin={{ top: 18, right: 8, left: -18, bottom: 4 }}>
                <CartesianGrid vertical={false} stroke="var(--grid)" />
                <XAxis dataKey="x" tick={{ fill: "var(--muted)", fontSize: 10 }} angle={-45} textAnchor="end" height={58} interval={cel ? "preserveStartEnd" : 0} />
                <YAxis tick={{ fill: "var(--muted)", fontSize: 11 }} />
                <Tooltip contentStyle={{ background: "var(--panel)", border: "1px solid var(--line)", color: "var(--text)" }}
                  formatter={(v, _n, p) => [`${v} · ${p.payload.min} min · ${p.payload.res ?? ""}`, MARKETS[mercado]]} />
                <ReferenceLine y={line} stroke="var(--text)" strokeDasharray="5 3" />
                <Bar dataKey="v" radius={[3, 3, 0, 0]} isAnimationActive>
                  {chartData.map((c, i) => <Cell key={i} fill={c.v > line ? "var(--over)" : "var(--under)"} />)}
                  <LabelList dataKey="v" position="top" fill="var(--text)" fontSize={11} fontWeight={700} />
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="chart o-min">
            <div className="small muted" style={{ padding: "0 8px 4px" }}>{t("jg.minPosses")}{expMin ? t("jg.esperadoMin", { n: expMin }) : ""}</div>
            <ResponsiveContainer width="100%" height={cel ? 140 : 180}>
              <ComposedChart data={chartData} margin={{ top: 6, right: 0, left: -18, bottom: 0 }}>
                <CartesianGrid vertical={false} stroke="var(--grid)" />
                <XAxis dataKey="x" hide />
                <YAxis yAxisId="m" tick={{ fill: "var(--muted)", fontSize: 11 }} />
                <YAxis yAxisId="u" orientation="right" tick={{ fill: "var(--muted)", fontSize: 11 }} />
                <Tooltip contentStyle={{ background: "var(--panel)", border: "1px solid var(--line)", color: "var(--text)" }} />
                <Bar yAxisId="m" dataKey="min" name={t("jg.minutos")} fill="#3b82f6" opacity={0.75} radius={[2, 2, 0, 0]} />
                {expMin && <ReferenceLine yAxisId="m" y={expMin} stroke="#93c5fd" strokeDasharray="4 3" />}
                <Line yAxisId="u" dataKey="usadas" name={t("jg.posses")} stroke="#f59e0b" dot={{ r: 2 }} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
          <h2 className="o-tab" style={{ margin: "4px 0 0" }}>{t("jg.jogoAJogo")}</h2>
          <div className="o-tab"><LogTable rows={games} d={d} mercado={mercado} /></div>
          <p className="muted small o-tab" style={{ margin: 0 }}>{t("jg.legendaLog", { m: MARKETS[mercado] })}</p>
        </div>

        <div className="col" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          {sj && <div className="o-resumo"><SemJogo d={d} data={data} /></div>}
          {sj && (
            <div className="kpis o-resumo">
              {([["pts", t("mk.pts")], ["reb", t("mk.reb")], ["ast", t("mk.ast")], ["pra", "PRA"], ["minutes", t("jg.minutos")]] as const).map(([k, l]) =>
                <div key={k} className="kpi"><div className="l">{l}</div><div className="v">{num(d.medias[k])}</div><div className="s">{atual}</div></div>)}
            </div>)}
          {sj ? (
            <div className="panel o-linha">
              <b>{t("jg.linhaComparar")}</b>
              <div className="row" style={{ marginTop: 8, alignItems: "flex-end" }}>
                <label className="field">{t("jg.linha")}<input className="input" type="number" step={0.5} value={line} onChange={(e) => setLine(Number(e.target.value))} /></label>
                <span className="muted small">{t("jg.comecaL10")}</span>
              </div>
            </div>
          ) : <>
          <div className="panel o-linha">
            <b>{t("jg.linhaCasa")}</b>
            <div className="row" style={{ marginTop: 8, alignItems: "flex-end" }}>
              <label className="field">{t("jg.linha")}<input className="input" type="number" step={0.5} value={line} onChange={(e) => setLine(Number(e.target.value))} /></label>
              <label className="field">{t("pr.oddOver")}<input className="input" type="number" step={0.01} value={oo} onChange={(e) => setOo(Number(e.target.value))} /></label>
              <label className="field">{t("pr.oddUnder")}<input className="input" type="number" step={0.01} value={ou} onChange={(e) => setOu(Number(e.target.value))} /></label>
              <button className="btn primary" disabled={save.isPending} onClick={() => save.mutate()}>{save.isSuccess ? t("jg.salva") : t("geral.salvar")}</button>
            </div>
            {d.linha_ref && <div className="muted small" style={{ marginTop: 6 }}>{t("jg.refNota")}</div>}
            {d.movimento?.mexeu && <div className="small" style={{ marginTop: 6 }}>{t("jg.mexeu")} <Mexeu m={d.movimento} /> {t("jg.mexeu2", { casa: nomeCasa(d.movimento.casa), l: d.movimento.abertura.linha })}</div>}
            {(d.casas?.length ?? 0) > 1 && <Casas casas={d.casas!} usar={(c) => { setLine(c.linha); setOo(c.odd_over); setOu(c.odd_under); }}
              atual={(c) => c.linha === line && c.odd_over === oo && c.odd_under === ou} />}
          </div>
          {expMin && (
            <div className="panel o-mins">
              <div className="row" style={{ justifyContent: "space-between" }}><b>{t("jg.eSeJogar", { n: mins })}</b><span className="muted small">{t("jg.esperado", { n: expMin })}</span></div>
              <input type="range" min={10} max={44} value={mins} onChange={(e) => setMins(Number(e.target.value))} />
            </div>
          )}
          <div className="kpis o-resumo">
            <div className="kpi"><div className="l">{t("jg.projecao")}</div><div className={`v ${proj != null && proj > line ? "over" : "under"}`}>{num(proj)}</div>
              <div className="s">{proj != null ? t("jg.vsLinha", { d: `${(proj - line > 0 ? "+" : "")}${(proj - line).toFixed(1)}` }) : ""}</div></div>
            <div className="kpi" title={t("jg.misturaDica")}><div className="l">Over</div><div className="v">{pct(po)}</div>
              <div className="s">{fonte("over") ?? t("jg.oddJusta", { o: po ? (1 / po).toFixed(2) : "—" })}</div></div>
            <div className="kpi" title={t("jg.misturaDica")}><div className="l">Under</div><div className="v">{pct(po == null ? null : 1 - po)}</div>
              <div className="s">{fonte("under") ?? t("jg.oddJusta", { o: po != null && po < 1 ? (1 / (1 - po)).toFixed(2) : "—" })}</div></div>
            {push > 0 && <div className="kpi"><div className="l">{t("jg.empate")}</div><div className="v">{pct(push)}</div><div className="s">{t("jg.devolve")}</div></div>}
            {ev && <div className="kpi"><div className="l">{t("jg.valorEsp")}</div><div className={`v ${ev[1] > 0 ? "over" : "under"}`}>{ev[1] > 0 ? "+" : ""}{(100 * ev[1]).toFixed(1)}%</div><div className="s">{t("jg.no", { l: String(ev[0]) })}</div></div>}
            <div className="kpi"><div className="l">DvP</div><div className={`v ${(d.dvp_rank ?? 15) >= 21 ? "over" : (d.dvp_rank ?? 15) <= 10 ? "under" : ""}`}>{d.dvp_rank ?? "—"}º</div><div className="s">{t("jg.cedeMais")}</div></div>
          </div>
          {(d.escada?.length ?? 0) > 0 && <Escada degraus={d.escada!} linha={line}
            usar={(g) => { setLine(g.linha); if (g.casa) { setOo(g.casa.odd_over); setOu(g.casa.odd_under); } }} />}
          <div className="o-extra"><BetForm d={d} mercado={mercado} data={data} line={line} oo={oo} ou={ou} po={po} /></div>
          <MeAvise playerId={d.player_id} mercado={mercado} linha={line} oo={oo} ou={ou} />
          <HistoricoLinha playerId={d.player_id} mercado={mercado} data={data} />
          {d.checklist && (
            <Recolhe className="o-extra" titulo="Checklist BetânIAG">
              <table className="ck"><tbody>
                {d.checklist.map((c) => (
                  <tr key={c.item}><td>{c.ok ? <span className="over">✓</span> : c.ok === false ? <span className="under">✗</span> : <span className="muted">•</span>}</td>
                    <td>{c.item}</td><td className="v">{c.valor}</td><td className="n">{c.nota}</td></tr>))}
              </tbody></table>
            </Recolhe>
          )}
          {d.jogo && <Recolhe className="o-extra" titulo={t("jg.desfalques")}
            extra={d.jogo.injury_report ? `injury report ${d.jogo.injury_report.slice(11)} ET` : t("jg.foraUltimo")}>
            <div className="small">{d.jogo.fora}: {d.jogo.desfalques?.fora.join(", ") || "—"}<br />{d.jogo.casa}: {d.jogo.desfalques?.casa.join(", ") || "—"}</div>
            {d.com_sem?.map((c) => <div key={c.companheiro} className="small" style={{ marginTop: 6 }}>{t("jg.comSem", { nome: c.companheiro, com: c.com ?? "—", nc: c.jogos_com, sem: c.sem ?? "—", ns: c.jogos_sem })}</div>)}
            {d.jogo.margem_esperada != null && <div className="muted small" style={{ marginTop: 6 }}>
              {t("jg.margemEsp", { t: d.jogo.margem_esperada >= 0 ? d.jogo.casa : d.jogo.fora, n: Math.abs(d.jogo.margem_esperada).toFixed(1), b: Math.round(100 * (d.jogo.risco_blowout ?? 0)) })}</div>}
            {d.jogo.linhas_jogo && <LinhasDoJogo l={d.jogo.linhas_jogo} casa={d.jogo.casa} fora={d.jogo.fora} />}
          </Recolhe>}
          </>}
          {d.proj_detalhe && (
            <Recolhe className="o-extra small" titulo={t("jg.deOnde")}>
              <div style={{ lineHeight: 1.7 }}>
                {t("jg.base", { b: d.proj_detalhe.base, m: d.proj_detalhe.minutos })}<br />
                {t("jg.defesa", { r: d.dvp_rank ?? "—", f: d.proj_detalhe.f_dvp, p: d.proj_detalhe.f_ritmo })}<br />
                {t("jg.ajuste", { n: Math.round(100 * d.proj_detalhe.ausencia), f: d.proj_detalhe.f_ajuste })}
                {d.proj_detalhe.erro_tipico && <><br /><span className="muted">{t("jg.erroTipico", { e: d.proj_detalhe.erro_tipico })}</span></>}
              </div>
            </Recolhe>
          )}
        </div>
      </div>
    </>
  );
}

/** Escada de linhas: chance, odd justa e quanto bateu em cada linha em volta da principal. */
function Escada({ degraus, linha, usar }: { degraus: Degrau[]; linha: number; usar: (g: Degrau) => void }) {
  const p = (v: number | null) => (v == null ? "—" : `${v}%`);
  const ev = (v: number | null | undefined) => (v == null ? "" : ` · ${v > 0 ? "+" : ""}${Math.round(100 * v)}%`);
  return (
    <Recolhe className="o-extra" titulo={t("jg.escada")} extra={t("jg.escadaExtra")}>
      <table className="escada">
        <thead><tr><th>{t("jg.linha")}</th><th>Over</th><th>Under</th><th>L10</th><th>L20</th><th>{t("pr.temp")}</th><th>{t("jg.casaCol")}</th></tr></thead>
        <tbody>{degraus.map((g) => (
          <tr key={g.linha} className={`${g.principal ? "principal" : ""} ${g.linha === linha ? "atual" : ""}`} onClick={() => usar(g)}>
            <td>{g.linha}</td>
            <td><b>{Math.round(100 * g.p_over)}%</b><small> {g.justa_over?.toFixed(2)}</small></td>
            <td><b>{Math.round(100 * g.p_under)}%</b><small> {g.justa_under?.toFixed(2)}</small></td>
            <td>{p(g.l10)}</td><td>{p(g.l20)}</td><td>{p(g.temporada)}</td>
            <td className="small">{g.casa ? <>{nomeCasa(g.casa.nome)} {g.casa.odd_over.toFixed(2)}/{g.casa.odd_under.toFixed(2)}
              <span className="muted">{ev(Math.max(g.casa.ev_over ?? -9, g.casa.ev_under ?? -9))}</span></> : <span className="muted">—</span>}</td>
          </tr>))}
        </tbody>
      </table>
      <p className="muted small" style={{ margin: "6px 0 0" }}>{t("jg.escadaNota")}</p>
    </Recolhe>
  );
}

/** Total e handicap das casas: contexto do jogo (não entra na projeção). */
function LinhasDoJogo({ l, casa, fora }: { l: LinhasJogo; casa: string; fora: string }) {
  return (
    <div className="small" style={{ marginTop: 6 }}>
      {t("jg.casaLinhas", { c: nomeCasa(l.casa) })} {l.favorito ? <>{l.favorito} <b>−{l.margem}</b></> : t("jg.semFavorito")}
      {l.total != null && <> · total <b>{l.total}</b>{l.total_vs_media != null && <span className={l.total_nivel === "alto" ? "over" : l.total_nivel === "baixo" ? "under" : "muted"}>
        {" "}({l.total_vs_media > 0 ? "+" : ""}{l.total_vs_media} {t("jg.vsMedia")}{l.total_nivel === "alto" ? t("jg.muitosPts") : l.total_nivel === "baixo" ? t("jg.poucosPts") : ""})</span>}</>}
      {l.pts_casa != null && <div className="muted">{t("jg.ptsEsperados")} {fora} {l.pts_fora} × {casa} {l.pts_casa}
        {l.dif_modelo != null && Math.abs(l.dif_modelo) >= 4 && <span style={{ color: "var(--warn-t)" }}>{t("jg.difere", { n: Math.abs(l.dif_modelo) })}</span>}</div>}
    </div>
  );
}

function BetForm({ d, mercado, data, line, oo, ou, po }: { d: Detalhe; mercado: string; data: string; line: number;
  oo: number; ou: number; po: number | null }) {
  const [lado, setLado] = useState<"over" | "under">(po != null && po < 0.5 ? "under" : "over");
  const [un, setUn] = useState(1);
  const [odd, setOdd] = useState(0);
  const [tags, setTags] = useState<string[]>([]);
  const [obs, setObs] = useState("");
  const [casa, setCasa] = useState(() => { try { return localStorage.getItem("casa") ?? ""; } catch { return ""; } });
  const meta = useQuery({ queryKey: ["meta"], queryFn: api.meta });
  const qc = useQueryClient();
  const oddLado = odd || (lado === "over" ? oo : ou);
  const body = (confirmar = false) => ({ data, player_id: d.player_id, mercado, lado, linha: line, odd: oddLado, unidades: un,
    casa: casa || undefined, obs: obs || undefined, etiquetas: tags, confirmar });
  const m = useMutation({
    mutationFn: async () => {
      try { return await api2.apostar(body()); } catch (e) {
        if (e instanceof LimiteError && confirm(`${e.avisos.join("\n")}\n\n${t("jg.limite")}`)) return api2.apostar(body(true));
        throw e;
      }
    },
    onSuccess: () => { try { localStorage.setItem("casa", casa); } catch { /* sem storage */ } setTags([]); setObs("");
      qc.invalidateQueries({ queryKey: ["apostas"] }); },
  });
  const chance = po == null ? null : lado === "over" ? po : 1 - po;
  const toggle = (t: string) => setTags(tags.includes(t) ? tags.filter((x) => x !== t) : [...tags, t]);
  return (
    <Recolhe titulo={t("jg.registrarAposta")} extra={`${lado} ${line} · ${t("geral.chance")} ${chance == null ? "—" : `${Math.round(100 * chance)}%`}`}>
      <div className="row" style={{ alignItems: "flex-end" }}>
        <div className="seg">{(["over", "under"] as const).map((l) => <button key={l} className={l === lado ? "on" : ""} onClick={() => { setLado(l); setOdd(0); }}>{l === "over" ? "Over" : "Under"}</button>)}</div>
        <div className="seg">{[0.5, 1, 2].map((u) => <button key={u} className={u === un ? "on" : ""} onClick={() => setUn(u)}>{u}u</button>)}</div>
      </div>
      <div className="row" style={{ marginTop: 8, alignItems: "flex-end" }}>
        <label className="field">{t("jg.odd")}<input className="input" type="number" step={0.01} value={oddLado || ""} onChange={(e) => setOdd(Number(e.target.value))} /></label>
        <label className="field">{t("jg.casaCol")}<input className="input" value={casa} placeholder={t("jg.opcional")} onChange={(e) => setCasa(e.target.value)} /></label>
      </div>
      <div className="small muted" style={{ marginTop: 8 }}>{t("jg.porque")}</div>
      <div className="tabs" style={{ marginTop: 4 }}>{(meta.data?.etiquetas ?? []).map((t) =>
        <button key={t} className={`tab ${tags.includes(t) ? "on" : ""}`} onClick={() => toggle(t)}>{t}</button>)}</div>
      <div className="row" style={{ marginTop: 8, alignItems: "flex-end" }}>
        <input className="input" style={{ flex: 1, minWidth: 140 }} placeholder={t("jg.notaOpc")} value={obs} onChange={(e) => setObs(e.target.value)} />
        <button className="btn primary" disabled={m.isPending || !(oddLado > 1)} onClick={() => m.mutate()}>{m.isSuccess ? t("jg.registrada") : t("jg.registrar")}</button>
      </div>
      {m.error && !(m.error instanceof LimiteError) && <div className="err small">{String((m.error as Error).message)}</div>}
      {m.data?.avisos?.length ? <div className="small" style={{ color: "var(--warn-t)", marginTop: 6 }}><Aviso /> {m.data.avisos.join(" ")}</div> : null}
    </Recolhe>
  );
}

const col = createColumnHelper<JogoLog>();

function LogTable({ rows, d, mercado }: { rows: JogoLog[]; d: Detalhe; mercado: string }) {
  const [sorting, setSorting] = useState<SortingState>([]);
  const stats = LOG_COLS.some(([k]) => k === mercado) ? LOG_COLS : [...LOG_COLS, [mercado, MARKETS[mercado]] as [string, string]];
  const columns = useMemo(() => [
    col.accessor("data", { header: t("jg.data"), cell: (c) => ddmm(c.getValue()) }),
    col.accessor("adv", { header: t("jg.adv"), cell: (c) => `${c.row.original.em_casa ? "vs" : "@"} ${c.getValue()}` }),
    col.accessor((r) => r.margem ?? 0, { id: "res", header: t("jg.res"),
      cell: (c) => c.row.original.resultado ? `${resultado(c.row.original.resultado)} ${c.getValue() > 0 ? "+" : ""}${c.getValue()}` : "" }),
    ...stats.map(([k, label]) => col.accessor((r) => r[k] as number, {
      id: k, header: label,
      cell: (c) => Math.round(c.getValue() as number * 10) / 10,
    })),
  ], [mercado]); // eslint-disable-line
  const table = useReactTable({ data: rows, columns, state: { sorting }, onSortingChange: setSorting,
                                getCoreRowModel: getCoreRowModel(), getSortedRowModel: getSortedRowModel() });
  return (
    <div className="tw">
      <table className="t">
        <thead>{table.getHeaderGroups().map((hg) => (
          <tr key={hg.id}>{hg.headers.map((h) => (
            <th key={h.id} onClick={h.column.getToggleSortingHandler()}
              style={h.id === mercado ? { color: "var(--text)" } : undefined}>
              {flexRender(h.column.columnDef.header, h.getContext())}{{ asc: " ▲", desc: " ▼" }[h.column.getIsSorted() as string] ?? ""}
            </th>))}</tr>))}
        </thead>
        <tbody>{table.getRowModel().rows.map((r) => (
          <tr key={r.id}>{r.getVisibleCells().map((c) => {
            const band = (r.original as unknown as { faixas?: Record<string, string | null> }).faixas?.[c.column.id];
            return <td key={c.id} className={band ? `b-${band}` : ""}
              style={c.column.id === mercado ? { boxShadow: "inset 2px 0 #e6edf3" } : undefined}>
              {flexRender(c.column.columnDef.cell, c.getContext())}</td>;
          })}</tr>))}
        </tbody>
      </table>
      {!rows.length && <div className="muted" style={{ padding: 12 }}>{t("jg.semRecorte")}</div>}
      <span hidden>{d.player_id}</span>
    </div>
  );
}

function Casas({ casas, usar, atual }: { casas: CasaOdd[]; usar: (c: CasaOdd) => void; atual: (c: CasaOdd) => boolean }) {
  const lado = (c: CasaOdd, l: "over" | "under") => {
    const ev = c[`ev_${l}`], best = c[`melhor_${l}`];
    return <td className={best && (ev ?? 0) > 0 ? "over" : ""} title={ev == null ? "" : t("jg.valorEspDica", { v: `${ev > 0 ? "+" : ""}${(100 * ev).toFixed(1)}` })}>
      {best ? <b>{c[`odd_${l}`].toFixed(2)}</b> : c[`odd_${l}`].toFixed(2)}
      <span className="muted small"> {ev == null ? "" : `${ev > 0 ? "+" : ""}${(100 * ev).toFixed(0)}%`}</span></td>;
  };
  return (
    <div style={{ marginTop: 10 }}>
      <div className="muted small" style={{ marginBottom: 4 }}>{t("jg.casasNota")}</div>
      <div className="tw"><table className="t">
        <thead><tr><th>{t("jg.casaCol")}</th><th>{t("jg.linha")}</th><th>Over</th><th>Under</th></tr></thead>
        <tbody>{casas.map((c) => (
          <tr key={c.casa} onClick={() => usar(c)} style={{ cursor: "pointer", outline: atual(c) ? "1px solid var(--brand)" : undefined }}>
            <td>{nomeCasa(c.casa)}</td><td>{c.linha}</td>{lado(c, "over")}{lado(c, "under")}</tr>))}
        </tbody></table></div>
    </div>
  );
}
