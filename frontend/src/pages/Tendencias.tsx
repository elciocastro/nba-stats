// Tendências do dia em frases: o que se repete contra a linha da casa (metrics/tendencias.py).
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { nomeCasa, Tendencia, tendenciasDia } from "../api";
import { Esqueleto, usePrefs } from "../App";
import { Photo } from "../components";
import { StatusIcon } from "../icones";
import { Registrar } from "../registrar";

const TIPOS: Record<string, string> = { todas: "Todas", L5: "Últimos 5", L10: "Últimos 10/20", H2H: "Contra o adversário",
  local: "Casa/fora", temporada: "Temporada", b2b: "Sem descanso" };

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
      <h1>Tendências do dia</h1>
      <p className="muted small" style={{ marginTop: 4 }}>
        O que vem se repetindo contra a <b>linha da casa</b> de hoje: últimos jogos, contra o adversário, em casa ou fora e sem
        descanso. Tendência não é chance: a casa também vê isso e ajusta a odd. Use junto com a chance do modelo (<StatusIcon s="ganha" /> quando concorda).
      </p>
      <div className="sticky-tools"><div className="row">
        <div className="tabs">{Object.entries(TIPOS).map(([k, v]) =>
          <button key={k} className={`tab ${k === tipo ? "on" : ""}`} onClick={() => setTipo(k)}>{v}</button>)}</div>
        <div className="seg">{[["todos", "Todos"], ["over", "Over"], ["under", "Under"]].map(([k, v]) =>
          <button key={k} className={k === lado ? "on" : ""} onClick={() => setLado(k)}>{v}</button>)}</div>
        <label className="toggle"><input type="checkbox" checked={soConcorda} onChange={(e) => setSoConcorda(e.target.checked)} />Modelo concorda</label>
      </div></div>
      {!todas.length ? <p className="muted">Nenhuma tendência forte para esta data. Elas aparecem quando as casas publicam as linhas (a carga busca a cada 15 min).</p>
        : !lista.length ? <p className="muted">Nenhuma com esses filtros.</p>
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
        <div className="f">{t.frase}{t.lesao && <span className="tag"> {t.lesao}</span>}</div>
        {!curta && t.reforcos.length > 0 && <div className="small muted">Também: {t.reforcos.join(" · ")}</div>}
        {!curta && t.contra.length > 0 && <div className="small" style={{ color: "var(--warn-t)" }}>Contra: {t.contra.join(" · ")}</div>}
        <div className="small muted">{t.time} × {t.adversario} · <b className={t.lado}>{t.lado === "over" ? "Over" : "Under"} {t.linha}</b>
          {t.odd ? ` @ ${t.odd.toFixed(2)} ${nomeCasa(t.casa)}` : ""}
          {t.chance != null && <> · modelo {Math.round(100 * t.chance)}% <StatusIcon s={t.concorda ? "ganha" : "perdida"} /></>}
          {t.ev != null && ` · EV ${t.ev > 0 ? "+" : ""}${Math.round(100 * t.ev)}%`}</div>
      </div>
      <Registrar p={t} data={data} rotulo="+" />
    </div>
  );
}
