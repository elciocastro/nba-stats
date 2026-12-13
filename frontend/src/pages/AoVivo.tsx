// Ao Vivo: jogos em andamento e quem está a caminho de bater a linha (ou a média).
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { aoVivo, ApostaViva, apostasVivas, LinhaViva, linhasVivas, nomeCasa, LiveGame, LivePlayer } from "../api";
import { Photo, Star, useFavs } from "../components";
import { Esqueleto } from "../App";
import { StatusIcon } from "../icones";

const MK: Record<string, string> = { pts: "Pontos", reb: "Rebotes", ast: "Assist.", fg3m: "3 pts", pra: "PRA", pr: "PR", pa: "PA", ra: "RA" };
const ST: Record<string, { cls: string; txt: string }> = {
  bateu: { cls: "ok", txt: "bateu" }, "a caminho": { cls: "ok", txt: "a caminho" },
  "precisa acelerar": { cls: "hot", txt: "precisa acelerar" }, longe: { cls: "", txt: "longe" },
};

const clock = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

export default function AoVivo() {
  const [mercado, setMercado] = useState("pts");
  const [alvo, setAlvo] = useState("linha");
  const [soFav, setSoFav] = useState(false);
  const fav = useFavs();
  const q = useQuery({ queryKey: ["aovivo", mercado, alvo], queryFn: () => aoVivo(mercado, alvo),
                       refetchInterval: 30_000, refetchIntervalInBackground: false });
  const live = q.data?.jogos.filter((g) => g.status === 2) ?? [];
  const keep = (p: LivePlayer) => !soFav || fav.has("jogador", p.player_id);

  return (
    <>
      <div className="row" style={{ justifyContent: "space-between" }}>
        <h1>Ao Vivo {live.length > 0 && <span className="pulse">●</span>}</h1>
        <span className="muted small">{q.isFetching ? "atualizando…" : q.data ? `atualiza a cada 30 s · dados de há ${q.data.atualizado_ha ?? 0} s` : ""}</span>
      </div>
      <SuasApostas />
      <Acompanhando />
      <div className="sticky-tools">
        <div className="row">
          <div className="tabs">{Object.entries(MK).map(([k, v]) => <button key={k} className={`tab ${k === mercado ? "on" : ""}`} onClick={() => setMercado(k)}>{v}</button>)}</div>
          <div className="seg"><button className={alvo === "linha" ? "on" : ""} onClick={() => setAlvo("linha")}>contra a linha</button>
            <button className={alvo === "media" ? "on" : ""} onClick={() => setAlvo("media")}>contra a média</button></div>
          <label className="toggle"><input type="checkbox" checked={soFav} onChange={(e) => setSoFav(e.target.checked)} />Só favoritos ★</label>
        </div>
      </div>
      {q.isLoading && <Esqueleto />}
      {q.error && <div className="err">{String((q.error as Error).message)}</div>}
      {q.data && !q.data.jogos.length && <div className="muted">Nenhum jogo hoje.</div>}

      {q.data && q.data.destaques.length > 0 && (
        <>
          <h2>A caminho de bater {alvo === "linha" ? "a linha" : "a média"}</h2>
          <p className="muted small" style={{ marginTop: 0 }}>Projeção do final = parcial + ritmo × minutos que ainda deve jogar (tempo restante × fatia de minutos dele; menos em blowout ou com 5 faltas).</p>
          <div className="games">{q.data.destaques.filter(keep).map((p) => <LiveCard key={`${p.player_id}`} p={p} />)}</div>
        </>
      )}

      {q.data && q.data.jogos.length > 0 && <h2>Jogos</h2>}
      <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        {q.data?.jogos.map((g) => <GameBlock key={g.game_id} g={g} keep={keep} alvo={alvo} />)}
      </div>
    </>
  );
}

const NOMES: Record<string, string> = { ...MK, pr: "Pts + Reb", pa: "Pts + Ast", ra: "Reb + Ast", pra: "Pts + Reb + Ast", fg3a: "3FA", fg2m: "2FM", fg2a: "2FA",
  ftm: "FTM", fta: "FTA", stl: "Roubos", blk: "Tocos", turnover: "Turnovers", dd: "Duplo-duplo", td: "Triplo-duplo" };

/** Apostas registradas para hoje, com o parcial contra a linha (over enche até passar; under mostra a folga). */
function SuasApostas() {
  const q = useQuery({ queryKey: ["apostasVivas"], queryFn: apostasVivas, refetchInterval: 30_000, refetchIntervalInBackground: false });
  const ap = q.data?.apostas ?? [];
  if (!ap.length) return null;
  const vivas = ap.filter((a) => a.estado === "ao vivo").length;
  const ganhas = ap.filter((a) => a.estado === "ganhou").length, perdidas = ap.filter((a) => a.estado === "perdeu").length;
  return (
    <>
      <h2>Suas apostas de hoje</h2>
      <p className="muted small" style={{ marginTop: 0 }}>{ap.length} {ap.length === 1 ? "aposta" : "apostas"}
        {vivas ? ` · ${vivas} em jogo` : ""}{ganhas ? ` · ${ganhas} ganha${ganhas > 1 ? "s" : ""}` : ""}{perdidas ? ` · ${perdidas} perdida${perdidas > 1 ? "s" : ""}` : ""}.
        Over ganha quando passa da linha; under perde quando passa. O resultado oficial sai na conferência, depois da carga.</p>
      <div className="vidas">{ap.map((a) => <ApostaCard key={a.id} a={a} />)}</div>
    </>
  );
}

function ApostaCard({ a }: { a: ApostaViva }) {
  const nav = useNavigate();
  const over = a.lado === "over", topo = Math.max(a.linha, 0.5);
  const cheio = Math.min(100, (100 * a.atual) / topo);
  const fim = ["ganhou", "perdeu", "devolvida", "anulada"].includes(a.estado);
  const perto = a.estado === "ao vivo" && cheio >= 75;  // over: perto de bater; under: perto de estourar
  const quando = a.jogo_status === 2 && a.periodo ? ` · ${a.periodo > 4 ? `OT${a.periodo - 4}` : `${a.periodo}º`} ${clock(a.relogio_seg ?? 0)}` : "";
  const txt = a.estado === "ganhou" ? <><StatusIcon s="ganha" /> ganhou</> : a.estado === "perdeu" ? <><StatusIcon s="perdida" /> perdeu</> : a.estado === "devolvida" ? "empatou: devolvida"
    : a.estado === "anulada" ? "não jogou: anulada" : a.estado === "encerrado" ? "fim: aguardando conferência"
    : a.estado === "pre" ? (a.jogo_texto ?? "antes do jogo")
    : `${over ? (a.falta === 1 ? "falta 1" : `faltam ${a.falta}`) : `pode fazer mais ${a.falta}`}${a.chance != null ? ` · ${Math.round(100 * a.chance)}%` : ""}`;
  return (
    <button className={`vida aposta ${a.estado === "ganhou" ? "ok" : a.estado === "perdeu" ? "perdeu" : perto ? "perto" : ""}`}
      onClick={() => nav(`/jogador/${a.player_id}?mercado=${a.mercado}`)}>
      <div className="cab"><div className="tx"><b>{a.jogador}</b>
        <span><strong>{over ? "Over" : "Under"} {a.linha}</strong> {NOMES[a.mercado] ?? a.mercado}</span>
        <span>Agora <strong>{a.atual}</strong>{a.final != null && a.estado === "ao vivo" ? <> · final ~{a.final}</> : null}</span>
        <span>@ <strong>{a.odd.toFixed(2)}</strong> · {a.unidades}u{a.casa ? ` · ${nomeCasa(a.casa)}` : ""}</span></div>
        <Photo id={a.player_id} /></div>
      <div className="barra"><i style={{ width: `${fim && a.estado !== "perdeu" && !over ? 100 : cheio}%` }} /></div>
      <div className="pe"><span>{txt}</span><span>{a.placar}{quando}</span></div>
    </button>
  );
}

/** Linhas digitadas do dia, de todos os mercados, com a barra enchendo até a linha. */
function Acompanhando() {
  const [todas, setTodas] = useState(false);
  const q = useQuery({ queryKey: ["linhasVivas"], queryFn: linhasVivas, refetchInterval: 30_000, refetchIntervalInBackground: false });
  if (!q.data) return q.error ? <div className="err">{String((q.error as Error).message)}</div> : null;
  return (
    <>
      <h2>Linhas ao vivo</h2>
      <p className="muted small" style={{ marginTop: 0 }}>Primeiro as que você digitou e as dos seus favoritos; depois as das casas.</p>
      {!q.data.linhas.length ? <p className="muted small" style={{ marginTop: 0 }}>Nenhuma linha hoje. Abra um jogador, preencha “Linha da casa” e salve: ele aparece aqui.</p>
        : <div className="vidas">{q.data.linhas.slice(0, todas ? 80 : 12).map((l) => <Vida key={`${l.player_id}${l.mercado}`} l={l} />)}</div>}
      {q.data.linhas.length > 12 && <button className="btn vermais" onClick={() => setTodas(!todas)}>{todas ? "Ver menos" : `Ver mais ${q.data.linhas.length - 12}`}</button>}
    </>
  );
}

function Vida({ l }: { l: LinhaViva }) {
  const nav = useNavigate();
  const bateu = l.atual > l.alvo, fim = l.jogo_status === 3, cheio = Math.min(100, (100 * l.atual) / Math.max(l.alvo, 0.5));
  const falta = Math.floor(l.alvo) + 1 - l.atual;
  const perto = !bateu && !fim && l.jogo_status === 2 && cheio >= 75;
  const txt = bateu ? <><StatusIcon s="ganha" /> passou da linha</> : fim ? (l.atual === l.alvo ? "empatou: devolvida" : "não passou") : l.jogo_status === 1 ? l.jogo_texto
    : `${falta === 1 ? "falta" : "faltam"} ${falta}${l.chance != null ? ` · ${Math.round(100 * l.chance)}%` : ""}`;
  return (
    <button className={`vida ${bateu ? "ok" : perto ? "perto" : ""}`} onClick={() => nav(`/jogador/${l.player_id}?mercado=${l.mercado}`)}>
      <div className="cab"><div className="tx"><b>{l.jogador}</b>
        <span>{NOMES[l.mercado] ?? l.mercado} <strong>{l.atual}</strong></span>
        <span>Linha <strong>{l.alvo}</strong>{l.odd_over ? <> · over <strong>{l.odd_over.toFixed(2)}</strong></> : null}{l.odd_under ? <> · under <strong>{l.odd_under.toFixed(2)}</strong></> : null}</span></div>
        <Photo id={l.player_id} /></div>
      <div className="barra"><i style={{ width: `${cheio}%` }} /></div>
      <div className="pe"><span>{txt}</span><span>{nomeCasa(l.casa)} · {l.jogo}{l.jogo_status === 2 ? " · ao vivo" : fim ? " · fim" : ""}</span></div>
    </button>
  );
}

function Progress({ p }: { p: LivePlayer }) {
  const top = Math.max(p.alvo ?? 0, p.final, p.atual, 1) * 1.1;
  const pct = (x: number) => `${Math.min(100, (100 * x) / top)}%`;
  const done = p.alvo != null && p.atual > p.alvo;
  return (
    <div className="prog" title={`parcial ${p.atual} · projeção ${p.final}${p.alvo != null ? ` · alvo ${p.alvo}` : ""}`}>
      <div className="proj" style={{ width: pct(p.final) }} />
      <div className={`cur ${done ? "done" : ""}`} style={{ width: pct(p.atual) }} />
      {p.alvo != null && <div className="tgt" style={{ left: pct(p.alvo) }} />}
    </div>
  );
}

function LiveCard({ p }: { p: LivePlayer }) {
  const nav = useNavigate();
  const st = p.status ? ST[p.status] : null;
  return (
    <div className="game" style={{ cursor: "pointer" }} onClick={() => nav(`/jogador/${p.player_id}`)}>
      <div className="row" style={{ gap: 10, flexWrap: "nowrap" }}>
        <Photo id={p.player_id} />
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ fontWeight: 700 }}>{p.jogador} <span className="muted small">{p.time}{p.jogo ? ` · ${p.jogo}` : ""}</span></div>
          <div className="small">{p.atual} agora · alvo {p.alvo}{p.linha_ref ? " ref" : ""} · <b>final ~{p.final}</b></div>
        </div>
        {st && <span className={`chip ${st.cls}`}>{p.chance != null ? `${Math.round(100 * p.chance)}%` : st.txt}</span>}
      </div>
      <Progress p={p} />
      <div className="muted small">{p.minutos} min jogados · ~{p.restante} min restantes{p.em_quadra ? " · em quadra" : ""}
        {p.alertas.includes("faltas") && <span className="tag"> {p.faltas} faltas</span>}{p.alertas.includes("blowout") && <span className="tag"> blowout</span>}</div>
    </div>
  );
}

function GameBlock({ g, keep, alvo }: { g: LiveGame; keep: (p: LivePlayer) => boolean; alvo: string }) {
  const [open, setOpen] = useState(g.status === 2);
  const fav = useFavs();
  const nav = useNavigate();
  const players = g.jogadores.filter(keep);
  const live = g.status === 2;
  return (
    <div className="panel">
      <div className="row" style={{ justifyContent: "space-between", cursor: "pointer" }} onClick={() => setOpen(!open)}>
        <div className="row" style={{ gap: 14 }}>
          <span style={{ fontSize: "1.2rem", fontWeight: 800 }}>{g.fora} {g.placar_fora} <span className="muted">@</span> {g.casa} {g.placar_casa}</span>
          <span className={`chip ${live ? "hot" : ""}`}>{live ? `${g.periodo > 4 ? `OT${g.periodo - 4}` : `${g.periodo}º`} · ${clock(g.relogio_seg)}` : g.status_texto}</span>
          {live && Math.abs(g.placar_casa - g.placar_fora) >= 20 && <span className="chip bad">blowout</span>}
        </div>
        <span className="muted">{open ? "▾" : "▸"} {players.length} jogadores</span>
      </div>
      {open && g.status >= 2 && (
        <div style={{ overflowX: "auto", marginTop: 10 }}><table className="t live">
          <thead><tr><th>Jogador</th><th>Min</th><th>Agora</th><th>{alvo === "linha" ? "Linha" : "Média"}</th><th>Final ~</th><th className="pc" style={{ width: "28%" }}></th><th>Chance</th></tr></thead>
          <tbody>{players.map((p) => {
            const st = p.status ? ST[p.status] : null;
            return (
              <tr key={p.player_id} onClick={() => nav(`/jogador/${p.player_id}`)} style={{ cursor: "pointer" }}>
                <td><div className="pname"><Star on={fav.has("jogador", p.player_id)} onClick={() => fav.toggle("jogador", p.player_id, p.jogador)} />
                  <span><b>{p.jogador}</b> <span className="muted small">{p.time}{p.em_quadra && live ? " ●" : ""}</span>
                  {p.faltas >= 5 && <span className="tag"> {p.faltas}F</span>}</span></div></td>
                <td>{p.minutos}</td><td><b>{p.atual}</b></td><td>{p.alvo ?? "—"}{p.linha_ref && alvo === "linha" ? " ref" : ""}</td>
                <td>{p.final}</td><td className="pc"><Progress p={p} /></td>
                <td>{st ? <span className={`chip ${st.cls}`}>{p.status === "bateu" ? <><StatusIcon s="ganha" /> bateu</> : `${Math.round(100 * (p.chance ?? 0))}%`}</span> : "—"}</td>
              </tr>);
          })}</tbody>
        </table></div>
      )}
      {open && g.status === 1 && <div className="muted small" style={{ marginTop: 8 }}>{g.status_texto} — começa mais tarde.</div>}
    </div>
  );
}
