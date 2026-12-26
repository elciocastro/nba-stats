// Tendências do dia em frases: o que se repete contra a linha da casa (metrics/tendencias.py).
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { nomeCasa, Tendencia, tendenciasDia } from "../api";
import { Esqueleto, usePrefs } from "../App";
import { Photo } from "../components";
import { StatusIcon } from "../icones";
import { Registrar } from "../registrar";
import { t as tr, Chave } from "../i18n";

const TIPOS: Record<string, string> = { todas: tr("td.todas"), L5: tr("td.l5"), L10: tr("td.l10"), H2H: tr("td.h2h"),
  local: tr("td.local"), temporada: tr("td.temporada"), b2b: tr("td.b2b") };

/** Frase da tendência no idioma da tela (a do servidor, t.frase, é a do Telegram, em português). */
const stat = (m: string) => { const k = `st.${m}` as Chave; try { return tr(k); } catch { return m; } };
export function fraseDe(x: Tendencia): string {
  const f = x.fato;
  if (!f) return x.frase;
  const v = { nome: x.jogador, verbo: tr(x.lado === "over" ? "fr.passou" : "fr.ficou"), alvo: `${x.linha} ${stat(x.mercado)}`, k: f.k, n: f.n, adv: x.adversario };
  if (f.tipo === "L5" || f.tipo === "L10" || f.tipo === "L20") return tr("fr.ultimos", v);
  if (f.tipo === "H2H") return tr("fr.h2h", v);
  if (f.tipo === "temporada") return tr("fr.temporada", v);
  if (f.tipo === "local") return tr(x.em_casa ? "fr.emCasa" : "fr.foraCasa", v);
  return tr("fr.b2b", v);
}
const reforcoDe = (f: { tipo: string; k: number; n: number }, x: Tendencia) => {
  const v = { k: f.k, n: f.n, adv: x.adversario, j: f.tipo.slice(1) };
  if (f.tipo === "L5" || f.tipo === "L10" || f.tipo === "L20") return tr("rf.ultimos", v);
  if (f.tipo === "H2H") return tr("rf.h2h", v);
  if (f.tipo === "temporada") return tr("rf.temporada", v);
  if (f.tipo === "local") return tr(x.em_casa ? "rf.casa" : "rf.fora", v);
  return tr("rf.b2b", v);
};

export default function Tendencias() {
  const { data } = usePrefs();
  const [tipo, setTipo] = useState("todas");
  const [lado, setLado] = useState("todos");
  const [soConcorda, setSoConcorda] = useState(false);
  const q = useQuery({ queryKey: ["tendenciasDia", data], queryFn: () => tendenciasDia(data) });
  if (q.isLoading) return <Esqueleto />;
  if (q.error) return <div className="err">{String((q.error as Error).message)}</div>;
  const todas = q.data!.frases;
  const lista = todas.filter((t) => (tipo === "todas" || t.tipo === tipo || (tipo === "L10" && t.tipo === "L20"))
    && (lado === "todos" || t.lado === lado) && (!soConcorda || t.concorda));
  return (
    <>
      <h1>{tr("td.titulo")}</h1>
      <p className="muted small" style={{ marginTop: 4 }}>
        {tr("td.intro1")}<b>{tr("td.linhaCasa")}</b>{tr("td.intro2")}<StatusIcon s="ganha" />{tr("td.intro3")}
      </p>
      <div className="sticky-tools"><div className="row">
        <div className="tabs">{Object.entries(TIPOS).map(([k, v]) =>
          <button key={k} className={`tab ${k === tipo ? "on" : ""}`} onClick={() => setTipo(k)}>{v}</button>)}</div>
        <div className="seg">{[["todos", tr("td.todos")], ["over", "Over"], ["under", "Under"]].map(([k, v]) =>
          <button key={k} className={k === lado ? "on" : ""} onClick={() => setLado(k)}>{v}</button>)}</div>
        <label className="toggle"><input type="checkbox" checked={soConcorda} onChange={(e) => setSoConcorda(e.target.checked)} />{tr("td.concorda")}</label>
      </div></div>
      {!todas.length ? <p className="muted">{tr("td.nenhuma")}</p>
        : !lista.length ? <p className="muted">{tr("td.nenhumaFiltro")}</p>
        : <div className="frases">{lista.map((t) => <Frase key={`${t.player_id}${t.mercado}`} t={t} data={data} />)}</div>}
    </>
  );
}

export function Frase({ t, data, curta }: { t: Tendencia; data: string; curta?: boolean }) {
  const nav = useNavigate();
  return (
    <div className="frase" role="link" tabIndex={0} onClick={() => nav(`/jogador/${t.player_id}?mercado=${t.mercado}`)}
      onKeyDown={(e) => e.key === "Enter" && nav(`/jogador/${t.player_id}?mercado=${t.mercado}`)}>
      <Photo id={t.player_id} />
      <div className="tx">
        <div className="f">{fraseDe(t)}{t.lesao && <span className="tag"> {t.lesao}</span>}</div>
        {!curta && t.reforcos.length > 0 && <div className="small muted">{tr("td.tambem", { x: (t.reforcos_d ? t.reforcos_d.map((f) => reforcoDe(f, t)) : t.reforcos).join(" · ") })}</div>}
        {!curta && t.contra.length > 0 && <div className="small" style={{ color: "var(--warn-t)" }}>{tr("td.contra", { x: (t.contra_d ? t.contra_d.map((f) => reforcoDe(f, t)) : t.contra).join(" · ") })}</div>}
        <div className="small muted">{t.time} × {t.adversario} · <b className={t.lado}>{t.lado === "over" ? "Over" : "Under"} {t.linha}</b>
          {t.odd ? ` @ ${t.odd.toFixed(2)} ${nomeCasa(t.casa)}` : ""}
          {t.chance != null && <> · {tr("td.modelo", { n: Math.round(100 * t.chance) })} <StatusIcon s={t.concorda ? "ganha" : "perdida"} /></>}
          {t.ev != null && ` · EV ${t.ev > 0 ? "+" : ""}${Math.round(100 * t.ev)}%`}</div>
      </div>
      <Registrar p={t} data={data} rotulo="+" />
    </div>
  );
}
