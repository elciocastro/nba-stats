import { type CSSProperties, useState } from "react";
import { corTime } from "../cores";
import { idioma, locale, t, tn } from "../i18n";
import { useQuery } from "@tanstack/react-query";
import { NavLink, useNavigate } from "react-router-dom";
import { api, api2, api3, Atuacao, Classif, Inicio as InicioT, Liga, Manchete, nomeCasa, Oportunidade, Resultado, tendenciasDia } from "../api";
import { Frase } from "./Tendencias";
import { quandoAtualizou, usePrefs } from "../App";
import { Bars, num, Num, Photo, SealBadge, useFavs, TeamLogo } from "../components";
import { BolaQuicando } from "../marca";
import { Registrar } from "../registrar";

const MK: Record<string, string> = { pts: t("mk.pts"), reb: t("mk.reb"), ast: t("mk.ast"), pra: "PRA", fg3m: "3FM", pr: "PR", pa: "PA",
  ra: "RA", stl: t("mk.stl"), blk: t("mk.blk"), turnover: t("mk.turnover") };

// Dois jeitos de abrir o dia, escolhidos por aparelho: jogos primeiro (A) ou apostas primeiro (B).
type Layout = "jogos" | "apostas";
const LAYOUT_KEY = "inicio-layout";
function useLayout(): [Layout, (l: Layout) => void] {
  const [l, setL] = useState<Layout>(() => {
    const url = new URLSearchParams(window.location.search).get("layout");  // ?layout=apostas também escolhe
    if (url === "apostas" || url === "jogos") return url;
    try { return localStorage.getItem(LAYOUT_KEY) === "apostas" ? "apostas" : "jogos"; } catch { return "jogos"; }
  });
  return [l, (x) => { try { localStorage.setItem(LAYOUT_KEY, x); } catch { /* sem storage */ } setL(x); }];
}

export default function Inicio() {
  const { data } = usePrefs();
  const liga = useQuery({ queryKey: ["liga", data], queryFn: () => api2.liga(data), refetchInterval: 10 * 60_000 });
  const L = liga.data;
  const meta = useQuery({ queryKey: ["meta"], queryFn: api.meta });
  const [layout, setLayout] = useLayout();
  return (
    <>
      <div className="secao inicio-topo"><h1>{t("ini.titulo")}</h1><span className="muted small">{dataLonga(data)}
        {meta.data && <> · {t("upd.dadosDe", { quando: quandoAtualizou(meta.data.atualizado) })}</>}</span>
        <div className="seg" style={{ marginLeft: "auto" }} title={t("ini.layoutDica")}>
          <button className={layout === "jogos" ? "on" : ""} onClick={() => setLayout("jogos")}>{t("ini.jogosPrimeiro")}</button>
          <button className={layout === "apostas" ? "on" : ""} onClick={() => setLayout("apostas")}>{t("ini.apostasPrimeiro")}</button>
        </div></div>
      {liga.error && <div className="err" style={{ marginTop: 10 }}>{String((liga.error as Error).message)}</div>}
      <Hoje layout={layout} />
      {liga.isLoading && <Carregando texto={t("ini.buscandoLiga")} />}
      {L && L.resultados.length > 0 && <Rodada l={L} />}
      {L && L.destaques.length > 0 && <Destaques d={L.destaques} rodada={L.rodada!} />}
      {L && (
        <div className="liga3">
          {layout === "jogos" && <div><Noticias n={L.noticias} /></div>}
          <div><Classificacao c={L.classificacao} /></div>
          <div><Lideres l={L.lideres} /><Transacoes t={L.transacoes} /></div>
        </div>)}
    </>
  );
}

function Carregando({ texto }: { texto: string }) {
  return <div className="carregando"><BolaQuicando size={30} />{texto}</div>;
}

const DIAS = idioma === "pt" ? ["dom", "seg", "ter", "qua", "qui", "sex", "sáb"] : ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const dataCurta = (d: string) => `${DIAS[new Date(`${d}T12:00`).getDay()]} ${idioma === "pt" ? `${d.slice(8, 10)}/${d.slice(5, 7)}` : `${d.slice(5, 7)}/${d.slice(8, 10)}`}`;
const dataLonga = (d: string) => new Date(`${d}T12:00`).toLocaleDateString(locale, { weekday: "long", day: "numeric", month: "long" });
function haQuanto(iso: string | null) {
  if (!iso) return "";
  const min = Math.round((Date.now() - new Date(iso).getTime()) / 60_000);
  if (min < 60) return t("geral.haMin", { n: Math.max(min, 1) });
  if (min < 48 * 60) return t("geral.haH", { n: Math.round(min / 60) });
  return t("geral.haDias", { n: Math.round(min / 1440) });
}

function Rodada({ l }: { l: Liga }) {
  const nav = useNavigate();
  const lado = (r: Resultado, casa: boolean) => {
    const sigla = casa ? r.casa : r.fora, pl = casa ? r.placar_casa : r.placar_fora;
    return <div className={`ln ${r.vencedor === sigla ? "w" : ""}`}><TeamLogo id={casa ? r.casa_id : r.fora_id} />{sigla}<span className="pl">{pl}</span></div>;
  };
  const top = (c: Resultado["cestinha_casa"]) => c ? `${c.jogador.split(" ").slice(-1)[0]} ${c.pts}p ${c.reb}r ${c.ast}a` : "—";
  return (
    <>
      <div className="secao"><h2>{t("ini.ultimaRodada", { dia: dataCurta(l.rodada!) })}</h2><NavLink to="/jogos">{t("ini.boxScores")}</NavLink></div>
      <div className="rodada grade">{l.resultados.map((r) => (
        <div key={r.game_id} className="res" onClick={() => nav(`/jogos/${r.game_id}`)} title={t("ini.abrirBox")}
          style={{ "--cor-venc": corTime(r.vencedor) } as CSSProperties}>
          {lado(r, false)}{lado(r, true)}
          <span className="top">{top(r.cestinha_fora)} · {top(r.cestinha_casa)}</span>
        </div>))}
      </div>
    </>
  );
}

function Destaques({ d, rodada }: { d: Atuacao[]; rodada: string }) {
  const [todos, setTodos] = useState(false);
  const nav = useNavigate();
  return (
    <>
      <h2>{t("ini.destaques", { dia: dataCurta(rodada) })}</h2>
      <div className="atu quatro">{d.slice(0, todos ? d.length : 4).map((a) => (
        <div key={a.player_id} className="card" onClick={() => nav(`/jogador/${a.player_id}`)}>
          <Photo id={a.player_id} />
          <div style={{ minWidth: 0 }}>
            <div className="nm" style={{ fontWeight: 700, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{a.jogador}</div>
            <div className="muted small">{a.time} {a.venceu ? t("ini.venceu") : t("ini.perdeu")} x {a.adversario} · {a.min} min</div>
            <div className="nums"><b>{a.pts}</b> pts · <b>{a.reb}</b> reb · <b>{a.ast}</b> ast{a.fg3m ? ` · ${tn(a.fg3m, "ini.bolaDe3", "ini.bolasDe3")}` : ""}</div>
            {a.marcas.length > 0 && <div className="row" style={{ gap: 4, marginTop: 4 }}>{a.marcas.map((m) =>
              <span key={m} className={`chip ${m === "triplo-duplo" || m.startsWith("recorde") ? "hot" : "ok"}`}>{m}</span>)}</div>}
          </div>
          <div className="gs" title={t("ini.gmscDica")}><div className="v">{a.game_score}</div><div className="l">GmSc</div></div>
        </div>))}
      </div>
      {d.length > 4 && <button className="btn vermais" onClick={() => setTodos(!todos)}>{todos ? t("geral.verMenos") : t("geral.verMais", { n: d.length - 4 })}</button>}
    </>
  );
}

const CURTA = 5; // itens antes do "Ver mais": a página inicial fica curta

function VerMais({ total, aberto, trocar }: { total: number; aberto: boolean; trocar: () => void }) {
  return total > CURTA ? <button className="btn vermais" onClick={trocar}>{aberto ? t("geral.verMenos") : t("geral.verMais", { n: total - CURTA })}</button> : null;
}

function Noticias({ n }: { n: Manchete[] }) {
  const [todas, setTodas] = useState(false);
  if (!n.length) return <><h2>{t("ini.noticias")}</h2><p className="muted small">{t("ini.semManchetes")}</p></>;
  const [primeira, ...resto] = n;
  const item = (x: Manchete, destaque = false) => (
    <a key={x.id} className={`nw ${destaque ? "destaque" : ""}`} href={x.url} target="_blank" rel="noopener noreferrer">
      {x.imagem ? <img src={x.imagem} alt="" loading="lazy" /> : <span className="ni" />}
      <div className="tx"><div className="tt">{x.titulo}</div>
        {destaque && x.resumo && <div className="rs">{x.resumo}</div>}
        <div className="mt">{x.tipo} · {haQuanto(x.publicado)}</div></div>
    </a>);
  return (
    <>
      <div className="secao"><h2>{t("ini.noticias")}</h2><span className="muted small">{t("ini.espn")}</span></div>
      <div className="news">{item(primeira, true)}{resto.slice(0, todas ? 9 : CURTA - 1).map((x) => item(x))}</div>
      <VerMais total={Math.min(n.length, 10)} aberto={todas} trocar={() => setTodas(!todas)} />
    </>
  );
}

function Classificacao({ c }: { c: Liga["classificacao"] }) {
  const [conf, setConf] = useState<"East" | "West">("East");
  const rows: Classif[] = c[conf];
  return (
    <>
      <div className="secao"><h2>{t("ini.classificacao")}</h2>
        <div className="seg">{(["East", "West"] as const).map((k) =>
          <button key={k} className={k === conf ? "on" : ""} onClick={() => setConf(k)}>{k === "East" ? t("ini.leste") : t("ini.oeste")}</button>)}</div></div>
      <div className="tw" style={{ maxHeight: "none" }}><table className="t cls">
        <thead><tr><th>{t("ini.cTime")}</th><th>{t("ini.cV")}</th><th>{t("ini.cD")}</th><th>%</th><th>{t("ini.cAtras")}</th><th>{t("ini.cUlt10")}</th><th>{t("ini.cSeq")}</th></tr></thead>
        <tbody>{rows.map((r) => (
          <tr key={r.team_id} className={r.pos === 6 || r.pos === 10 ? "corte" : ""}>
            <td className={r.zona ? `zona-${r.zona}` : ""}><span className="row" style={{ gap: 6, flexWrap: "nowrap" }}>
              <span className="pos">{r.pos}</span><TeamLogo id={r.team_id} /><b>{r.time}</b></span></td>
            <td>{r.v}</td><td>{r.d}</td><td>{r.pct == null ? "—" : r.pct.toFixed(3).replace(/^0/, "")}</td>
            <td>{r.atras}</td><td>{r.ult10}</td>
            <td className={r.sequencia.startsWith("V") ? "over" : r.sequencia.startsWith("D") ? "under" : ""}>{r.sequencia}</td>
          </tr>))}</tbody></table></div>
      <p className="muted small" style={{ margin: "4px 0 0" }}>{t("ini.legendaClass")}</p>
    </>
  );
}

function Lideres({ l }: { l: Liga["lideres"] }) {
  const nav = useNavigate();
  const keys = Object.keys(l.categorias);
  const [k, setK] = useState(keys[0] ?? "pts");
  const cat = l.categorias[k];
  if (!cat) return null;
  return (
    <>
      <div className="secao"><h2>{t("ini.lideres")}</h2><NavLink to="/ranking">{t("ini.rankingLink")}</NavLink></div>
      <div className="tabs" style={{ marginBottom: 4 }}>{keys.map((x) =>
        <button key={x} className={`tab ${x === k ? "on" : ""}`} onClick={() => setK(x)}>{l.categorias[x].nome}</button>)}</div>
      <div className="lid">{cat.jogadores.map((p, i) => (
        <div key={p.player_id} className="r" onClick={() => nav(`/jogador/${p.player_id}`)}>
          <span className="muted small" style={{ width: 14 }}>{i + 1}</span><Photo id={p.player_id} />
          <div><b>{p.jogador}</b> <span className="muted small">{p.time}</span></div>
          <span className="v">{p.media.toFixed(1)}</span>
        </div>))}
      </div>
      <p className="muted small" style={{ margin: "4px 0 0" }}>{t("ini.lideresNota", { n: l.min_jogos })}</p>
    </>
  );
}

function Transacoes({ t: lista }: { t: Liga["transacoes"] }) {
  const nav = useNavigate();
  const [todas, setTodas] = useState(false);
  if (!lista.length) return null;
  const COR: Record<string, string> = { Troca: "hot", Contratação: "ok", Dispensa: "bad" };
  return (
    <>
      <h2>{t("ini.transacoes")}</h2>
      <div>{lista.slice(0, todas ? lista.length : 4).map((x) => (
        <div key={x.id} className="tx-item">
          <div className="mt"><span className={`chip ${COR[x.tipo] ?? ""}`}>{x.tipo}</span>{dataCurta(x.data)}</div>
          {x.linhas.map((l, i) => {
            const p = x.jogadores.find((j) => l.includes(j.jogador));
            return <div key={i} style={p ? { cursor: "pointer" } : undefined} onClick={() => p && nav(`/jogador/${p.player_id}`)}>{l}</div>;
          })}
        </div>))}
      </div>
      {lista.length > 4 && <button className="btn" style={{ marginTop: 6 }} onClick={() => setTodas(!todas)}>{todas ? t("geral.menos") : t("geral.verTodas", { n: lista.length })}</button>}
    </>
  );
}

/** O dia dos props: pesado (projeções), carrega à parte sem travar a página. */
function Hoje({ layout }: { layout: Layout }) {
  const { data, betaniag } = usePrefs();
  const nav = useNavigate();
  const [verOpp, setVerOpp] = useState(false);
  const [verAlta, setVerAlta] = useState(false);
  const q = useQuery({ queryKey: ["inicio", data, betaniag], queryFn: () => api.inicio(data, betaniag) });
  const open = (id: number, mercado: string) => nav(`/jogador/${id}?mercado=${mercado}`);
  const fav = useFavs();
  const pra = useQuery({ queryKey: ["props", data, "pra", betaniag], queryFn: () => api.props(data, "pra", betaniag) });
  const placar = useQuery({ queryKey: ["jogos", data], queryFn: () => api3.jogos(data),
    refetchInterval: (qq) => (qq.state.data?.jogos.some((j) => j.ao_vivo) ? 30_000 : 120_000) });
  const vivo = (id: number) => placar.data?.jogos.find((j) => j.id === id);
  const favPlayers = (pra.data?.jogadores ?? []).filter((p) => fav.playerFav(p));

  if (q.isLoading) return <><h2>{t("ini.hoje")}</h2><Carregando texto={t("ini.montando")} /></>;
  if (q.error) return <div className="err">{String(q.error)}</div>;
  const d = q.data!;
  if (!d.jogos.length) return <><h2>{t("ini.hoje")}</h2><p className="muted">{t("ini.nenhumJogo")}</p></>;

  const [nOpp, nAlta] = [verOpp ? 99 : CURTA, verAlta ? 99 : CURTA];
  const opps = [...d.oportunidades.com_odd, ...d.oportunidades.sem_odd];
  const jogos = (
    <>
      <h2>{layout === "apostas" ? t("ini.jogosDeHoje") : t("ini.hoje")} · {tn(d.jogos.length, "geral.jogo", "geral.jogos")}</h2>
      <div className="games hoje">
        {d.jogos.map((g) => { const ao = vivo(g.game_id); const ir = () => nav(`/jogos/${g.game_id}?dia=${data}`);
          const pf = ao?.placar_fora, pc = ao?.placar_casa;
          return (
          <div className={`game times ${ao?.ao_vivo ? "ao-vivo" : ""}`} key={g.game_id} role="link" tabIndex={0} title={t("ini.verPartida")}
            style={{ cursor: "pointer", "--cor-fora": corTime(g.fora), "--cor-casa": corTime(g.casa) } as CSSProperties}
            onClick={ir} onKeyDown={(e) => e.key === "Enter" && e.target === e.currentTarget && ir()}>
            <div className="conf">
              <span><TeamLogo id={g.fora_id} size={36} /><b>{g.fora}</b>{pf != null && <strong className={pc != null && pf < pc ? "perdeu" : ""}><Num v={pf} /></strong>}</span>
              <small>{ao?.ao_vivo && <span className="pulse">● </span>}{ao?.status ?? g.status}</small>
              <span>{pc != null && <strong className={pf != null && pc < pf ? "perdeu" : ""}><Num v={pc} /></strong>}<b>{g.casa}</b><TeamLogo id={g.casa_id} size={36} /></span>
            </div>
            {ao?.ao_vivo && <QuadraViva periodo={ao.periodo} relogio={ao.relogio_seg} />}
            <Linhas g={g} />
            <Desfalques sigla={g.fora} lista={g.desfalques.fora} />
            <Desfalques sigla={g.casa} lista={g.desfalques.casa} />
            {g.melhor && (
              <div className="b" onClick={(e) => { e.stopPropagation(); open(g.melhor!.player_id, g.melhor!.mercado); }}>
                <span><b>{g.melhor.jogador}</b> {g.melhor.lado} {g.melhor.linha} {MK[g.melhor.mercado]}</span>
                <span className={`pct ${g.melhor.lado}`}>{Math.round(100 * g.melhor.chance)}%</span>
              </div>
            )}
          </div>); })}
      </div>
    </>);
  // apostas primeiro: a de maior valor esperado com odd; sem odd, a de maior chance
  const topo = layout === "apostas" ? opps[0] : undefined;
  const listaOpps = layout === "apostas" ? opps.slice(1) : opps;
  return (
    <>
      {layout === "jogos" ? jogos : topo && <Destaque o={topo} data={data} onClick={() => open(topo.player_id, topo.mercado)} />}

      {favPlayers.length > 0 && (
        <>
          <h2>{t("ini.favoritos")}</h2>
          <div className="games">{favPlayers.map((p) => (
            <div className="prow" key={p.player_id} onClick={() => open(p.player_id, "pra")} style={{ border: "1px solid var(--line)" }}>
              <Photo id={p.player_id} />
              <div className="who"><div className="nm">{p.jogador}<small>{p.time} x {p.adversario}</small></div>
                <div className="ln">{t("geral.linha")} {p.linha}{p.linha_ref ? " ref" : ""} · L10 {num(p.l10)}</div></div>
              <div className="ed"><div className="l">{t("geral.proj")}</div><div className={`v ${(p.diff ?? 0) > 0 ? "over" : "under"}`}>{num(p.proj)}</div>
                <div className="small"><SealBadge s={p.selo}>{p.lado === "over" ? "▲" : "▼"} {Math.round(100 * (p.chance ?? 0))}%</SealBadge></div></div>
            </div>))}
          </div>
        </>
      )}

      <div className="grid2">
        <section>
          <h2>{layout === "apostas" ? t("ini.outrasOpps") : t("ini.melhoresOpps")}</h2>
          <p className="muted small">{t("ini.oppsNota")}</p>
          <div className="plist">{listaOpps.slice(0, nOpp).map((o) => <OppRow key={`${o.player_id}${o.mercado}`} o={o} data={data} onClick={() => open(o.player_id, o.mercado)} />)}</div>
          <VerMais total={listaOpps.length} aberto={verOpp} trocar={() => setVerOpp(!verOpp)} />
        </section>
        <section>
          <h2>{t("ini.emAlta")}</h2>
          <p className="muted small">{t("ini.emAltaNota")}</p>
          <div className="plist">
            {d.em_alta.slice(0, nAlta).map((r) => (
              <div className="prow" key={r.player_id} onClick={() => open(r.player_id, "pra")}>
                <Photo id={r.player_id} />
                <div className="who">
                  <div className="nm">{r.jogador}<small>{r.time} x {r.adversario}</small> {r.lesao && <span className="tag">{r.lesao}</span>}</div>
                  <div className="ln">PRA L5 {r.l5} · {t("ini.temp")} {r.temporada} · min {Math.round(r.min_l5)} (L10 {Math.round(r.min_l10)})</div>
                </div>
                <div className="ed"><div className="l">{t("ini.alta")}</div><div className="v over">+{r.alta_pct}%</div><div className="small muted">proj {num(r.proj)}</div></div>
                <Bars values={r.valores} line={r.temporada} />
              </div>
            ))}
          </div>
          <VerMais total={d.em_alta.length} aberto={verAlta} trocar={() => setVerAlta(!verAlta)} />
        </section>
      </div>
      <TendenciasBloco data={data} />
      {layout === "apostas" && jogos}
    </>
  );
}

/** As 5 tendências mais fortes do dia; a lista toda fica em /tendencias. */
function TendenciasBloco({ data }: { data: string }) {
  const q = useQuery({ queryKey: ["tendenciasDia", data], queryFn: () => tendenciasDia(data) });
  const f = q.data?.frases ?? [];
  if (!f.length) return null;
  return (
    <>
      <div className="row" style={{ justifyContent: "space-between", alignItems: "baseline" }}>
        <h2>{t("ini.tendencias")}</h2><NavLink to="/tendencias" className="small">{t("ini.verAs", { n: f.length })}</NavLink></div>
      <div className="frases">{f.slice(0, 5).map((t) => <Frase key={`${t.player_id}${t.mercado}`} t={t} data={data} curta />)}</div>
    </>
  );
}

type JogoHoje = InicioT["jogos"][number];
const sinal = (v: number) => (v > 0 ? "+" : v < 0 ? "−" : "") + num(Math.abs(v));

/** Handicap e total: modelo × casa numa tabelinha; lavada e ritmo só quando chamam atenção. */
function Linhas({ g }: { g: JogoHoje }) {
  const l = g.linhas_jogo;
  const difere = Math.abs(l?.dif_modelo ?? 0) >= 6;
  const dica = l ? [l.total_media != null ? t("ini.mediaTemp", { n: l.total_media }) : "",
    l.pts_casa != null ? t("ini.ptsEsperados", { casa: l.pts_casa, fora: l.pts_fora ?? "" }) : "",
    nomeCasa(l.casa)].filter(Boolean).join("\n") : undefined;
  const avisos = [
    g.blowout != null && g.blowout >= 0.4 ? t("ini.lavada", { n: Math.round(100 * g.blowout) }) : "",
    g.ritmo_vs_liga != null && Math.abs(g.ritmo_vs_liga) >= 1.5 ? t(g.ritmo_vs_liga > 0 ? "ini.ritmoAlto" : "ini.ritmoBaixo", { n: sinal(g.ritmo_vs_liga) }) : "",
    g.props_boas > 0 ? t("ini.propsBoas", { n: g.props_boas }) : "",
    g.validacao?.status === "validada" ? t("ini.validada") : "",
  ].filter(Boolean);
  if (!g.favorito && !l) return null;
  return (
    <>
      <table className="lj" title={dica}>
        <thead><tr><th /><th>{t("geral.modelo")}</th><th>{t("geral.casa")}</th></tr></thead>
        <tbody>
          <tr><td>{t("ini.handicap")}</td><td>{g.favorito ? `${g.favorito} −${num(g.margem)}` : "—"}</td>
            <td className={difere ? "difere" : ""}>{l?.favorito ? `${l.favorito} −${l.margem}` : "—"}</td></tr>
          <tr><td>{t("ini.total")}</td><td />
            <td>{l?.total ?? "—"}{l?.total_nivel === "alto" || l?.total_nivel === "baixo" ? <small> {t(l.total_nivel === "alto" ? "ini.alto" : "ini.baixo")}</small> : null}</td></tr>
        </tbody>
      </table>
      {avisos.length > 0 && <div className="avisos">{avisos.join(" · ")}</div>}
    </>
  );
}

/** "BOS  fora: George, Pritchard · dúvida: Queta" (sobrenomes; só fora e dúvida). */
function Desfalques({ sigla, lista }: { sigla: string; lista: string[] }) {
  const fora: string[] = [], duvida: string[] = [];
  for (const x of lista) {
    const m = x.match(/^(.*?)\s*\(([^)]*)\)\s*$/);
    const nome = (m ? m[1] : x).trim().split(" ").slice(1).join(" ") || (m ? m[1] : x);
    const st = (m ? m[2] : "").toLowerCase();
    (st.startsWith("out") ? fora : duvida).push(nome);
  }
  if (!fora.length && !duvida.length) return null;
  return (
    <div className="d"><b>{sigla}</b>
      {fora.length > 0 && <> {t("ini.fora")}: {fora.join(", ")}</>}
      {fora.length > 0 && duvida.length > 0 && " · "}
      {duvida.length > 0 && <> {t("ini.duvida")}: {duvida.join(", ")}</>}
    </div>
  );
}

/** Placar que rola: quadra do jogo em andamento com a bola avançando pelo relógio. */
function QuadraViva({ periodo, relogio }: { periodo?: number | null; relogio?: number | null }) {
  if (!periodo) return null;
  const r = relogio ?? 0;
  const minutos = periodo <= 4 ? (periodo - 1) * 12 + (12 - r / 60) : 48 + (periodo - 4) * 5 + (5 - r / 60);
  const p = Math.max(0, Math.min(1, minutos / 48));
  const rotulo = periodo > 4 ? `OT${periodo - 4}` : `${periodo}º`;
  const rel = `${Math.floor(r / 60)}:${String(Math.floor(r % 60)).padStart(2, "0")}`;
  return (
    <div className="quadra-viva" title={t("ini.restantes", { periodo: rotulo, relogio: rel })} aria-hidden="true">
      <span className="aro esq" /><span className="aro dir" />
      <span className="linha-meio" /><span className="circulo-meio" />
      <span className="bola" style={{ left: `${4 + p * 92}%` }} />
    </div>
  );
}

function Destaque({ o, data, onClick }: { o: Oportunidade; data: string; onClick: () => void }) {
  const cls = o.lado === "over" ? "over" : "under";
  return (
    <section className="destaque-dia" role="link" tabIndex={0} onClick={onClick} onKeyDown={(e) => e.key === "Enter" && onClick()}>
      <div className="rot">{o.odd ? t("ini.maiorValor") : t("ini.maiorChance")}</div>
      <div className="corpo">
        <Photo id={o.player_id} big />
        <div className="who">
          <div className="nm">{o.jogador}</div>
          <div className="muted small">{o.time} x {o.adversario}{o.lesao ? ` · ${o.lesao}` : ""}</div>
          <div className="aposta"><b className={cls}>{o.lado === "over" ? "Over" : "Under"} {o.linha}</b> {MK[o.mercado] ?? o.mercado}
            {o.linha_ref ? t("ini.linhaRef") : ""}{o.odd ? <> @ <b>{o.odd.toFixed(2)}</b> {nomeCasa(o.casa)}</> : ""}
            {" "}<Registrar p={o} data={data} /></div>
        </div>
        <div className="nums">
          <div><div className="l">{t("ini.chanceT")}</div><div className="v">{Math.round(100 * o.chance)}%</div>
            {o.odd ? <div className="muted small" title={t("ini.oddPagaDica")}>{t("ini.oddPaga", { n: Math.round(100 / o.odd) })}</div> : null}</div>
          {o.ev != null && <div><div className="l">{t("ini.valorEsp")}</div><div className={`v ${o.ev > 0 ? "over" : "under"}`}>{o.ev > 0 ? "+" : ""}{(100 * o.ev).toFixed(1)}%</div></div>}
          <div><div className="l">{t("ini.projecao")}</div><div className={`v ${cls}`}>{num(o.proj)}</div></div>
          {o.selo && <div className="selo"><SealBadge s={o.selo}>{o.selo.nivel}</SealBadge></div>}
        </div>
        <div className="barras"><Bars values={o.valores} line={o.linha} w={220} h={54} /></div>
      </div>
    </section>
  );
}

function OppRow({ o, data, onClick }: { o: Oportunidade; data: string; onClick: () => void }) {
  const cls = o.lado === "over" ? "over" : "under";
  return (
    <div className="prow" onClick={onClick}>
      <Photo id={o.player_id} />
      <div className="who">
        <div className="nm">{o.jogador}<small>{o.time} x {o.adversario}</small> {o.lesao && <span className="tag">{o.lesao}</span>}</div>
        <div className="ln">{o.lado === "over" ? "Over" : "Under"} {o.linha}{o.linha_ref ? " ref" : ""} {MK[o.mercado]}
          {o.odd ? ` @ ${o.odd.toFixed(2)}` : ""}{o.ev != null ? ` · EV ${o.ev > 0 ? "+" : ""}${Math.round(100 * o.ev)}%` : o.odd_minima ? ` · ${t("ini.pedeOdd", { odd: o.odd_minima.toFixed(2) })}` : ""}</div>
      </div>
      <div className="ed"><div className="l">proj.</div><div className={`v ${cls}`}>{num(o.proj)}</div>
        <div className="small"><SealBadge s={o.selo}>{o.lado === "over" ? "▲" : "▼"} {Math.round(100 * o.chance)}%</SealBadge></div></div>
      <Bars values={o.valores} line={o.linha} />
      <Registrar p={o} data={data} rotulo="+" />
    </div>
  );
}
