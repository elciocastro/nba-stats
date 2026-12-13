// Criar aposta (múltipla): a chance real do conjunto, com a correlação entre as pernas (metrics/multipla.py).
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { calcularMultipla, LimiteError, ParCalc, PernaCalc, registrarMultipla } from "../api";
import { usePrefs } from "../App";
import { Photo } from "../components";
import { useMultipla } from "../multipla";

const MK: Record<string, string> = { pts: "Pontos", reb: "Rebotes", ast: "Assist.", pra: "PRA", fg3m: "3FM", pr: "PR", pa: "PA",
  ra: "RA", fg3a: "3FA", fg2m: "2FM", fg2a: "2FA", ftm: "FTM", fta: "FTA", stl: "Roubos", blk: "Tocos", turnover: "Turnovers" };
const pc = (x: number | null | undefined, d = 0) => (x == null ? "—" : `${(100 * x).toFixed(d).replace(".", ",")}%`);
const dec = (x: number | null | undefined) => (x == null ? "—" : x.toFixed(2).replace(".", ","));

export default function Multipla() {
  const prefs = usePrefs();
  const mult = useMultipla();
  const data = mult.data ?? prefs.data;
  const [odd, setOdd] = useState("");
  const corpo = mult.pernas.map(({ player_id, mercado, lado, linha, odd: o }) => ({ player_id, mercado, lado, linha, odd: o }));
  const q = useQuery({ queryKey: ["multipla", data, JSON.stringify(corpo), odd], enabled: corpo.length > 0,
    queryFn: () => calcularMultipla(data, corpo, Number(odd) > 1 ? Number(odd) : null) });
  const r = q.data;

  if (!mult.pernas.length) return (
    <>
      <h1>Criar aposta</h1>
      <p className="muted">Nenhuma perna ainda. Em Início, Valor, Props ou Tendências, toque em <b>+</b> e depois em <b>“+ Adicionar à múltipla”</b>.
        Aqui aparece a chance real do conjunto: a casa multiplica as odds como se as pernas fossem independentes, mas pontos e PRA do
        mesmo jogador, ou o armador e o pivô do mesmo time, andam juntos.</p>
    </>
  );
  const nome = (i: number) => { const p = r?.pernas[i] ?? (mult.pernas[i] as unknown as PernaCalc); return `${p.jogador ?? ""} ${MK[p.mercado] ?? p.mercado}`; };
  return (
    <>
      <div className="row" style={{ justifyContent: "space-between" }}>
        <h1>Criar aposta</h1>
        <button className="btn" onClick={() => confirm("Tirar todas as pernas?") && mult.limpar()}>Limpar</button>
      </div>
      <p className="muted small" style={{ marginTop: 4 }}>Jogos de {data.slice(8, 10)}/{data.slice(5, 7)}. A correlação vem dos jogos passados
        (temporada atual e a anterior); pernas de jogos diferentes contam como independentes.</p>

      <div className="frases">{mult.pernas.map((p, i) => {
        const c = r?.pernas[i];
        return (
          <div className="frase" key={`${p.player_id}${p.mercado}`} style={{ cursor: "default" }}>
            <Photo id={p.player_id} />
            <div className="tx">
              <div className="f"><Link to={`/jogador/${p.player_id}?mercado=${p.mercado}`}>{p.jogador}</Link> · {MK[p.mercado] ?? p.mercado}</div>
              <div className="small muted">{c?.time ? `${c.time} × ${c.adversario} · ` : ""}chance {pc(c?.chance)}{p.odd ? ` · odd ${dec(p.odd)}` : ""}
                {c?.odd_justa_perna ? ` · justa ${dec(c.odd_justa_perna)}` : ""}</div>
            </div>
            <div className="seg">{(["over", "under"] as const).map((l) =>
              <button key={l} className={l === p.lado ? "on" : ""} onClick={() => mult.trocar(i, { lado: l, odd: null })}>{l === "over" ? "O" : "U"} {p.linha}</button>)}</div>
            <button className="btn" title="Tirar perna" onClick={() => mult.tirar(i)}>×</button>
          </div>);
      })}</div>

      {q.error && <div className="err">{String((q.error as Error).message)}</div>}
      {r && (r.faltando.length ? <p className="err small">Sem projeção hoje para: {r.faltando.join(", ")}. Tire a perna ou confira a data.</p> : (
        <>
          <div className="kpis" style={{ marginTop: 14 }}>
            <div className="kpi"><div className="l">Chance real</div><div className="v">{pc(r.chance, 1)}</div><div className="s">com a correlação</div></div>
            <div className="kpi"><div className="l">Se independentes</div><div className="v">{pc(r.chance_independente, 1)}</div><div className="s">como a casa conta</div></div>
            <div className="kpi"><div className="l">Odd justa</div><div className="v">{dec(r.odd_justa)}</div><div className="s">acima disso há valor</div></div>
            {r.odd_produto && <div className="kpi"><div className="l">Odds multiplicadas</div><div className="v">{dec(r.odd_produto)}</div><div className="s">das pernas</div></div>}
          </div>
          {r.fator != null && r.pernas.length > 1 && <p className="small" style={{ marginTop: 8 }}>
            {r.fator >= 1.05 ? <>As pernas <b>andam juntas</b>: a chance real é <b>{r.fator.toFixed(2).replace(".", ",")}×</b> a de pernas independentes.
              Se a casa pagar perto das odds multiplicadas, a múltipla tende a ter valor.</>
              : r.fator <= 0.95 ? <>As pernas <b>brigam entre si</b>: a chance real é só <b>{r.fator.toFixed(2).replace(".", ",")}×</b> a de pernas independentes.
              A casa paga como se fossem independentes, então a múltipla perde valor.</>
              : <>As pernas são quase independentes: a chance real fica perto da conta da casa.</>}</p>}
          <div className="panel" style={{ marginTop: 12 }}>
            <div className="row" style={{ alignItems: "flex-end" }}>
              <label className="field">Odd da casa para a múltipla<input className="input" type="number" step={0.05} value={odd}
                placeholder={r.odd_produto ? dec(r.odd_produto) : ""} onChange={(e) => setOdd(e.target.value)} /></label>
              {r.ev != null && <span>Valor esperado <b className={r.ev > 0 ? "over" : "under"}>{r.ev > 0 ? "+" : ""}{pc(r.ev, 1)}</b>
                <span className="muted small"> ({pc(r.chance, 1)} × {dec(r.odd)} − 1)</span></span>}
            </div>
            <div className="muted small" style={{ marginTop: 6 }}>O “Criar aposta” da casa costuma pagar menos que as odds multiplicadas quando as pernas andam juntas: digite a odd que ela mostra.</div>
            {r.pernas.length >= 2 && <Registrar data={data} pernas={corpo} odd={Number(odd) > 1 ? Number(odd) : null} limpar={mult.limpar} />}
          </div>
          {r.pares.length > 0 && <>
            <h2>Correlação entre as pernas</h2>
            <div className="tw"><table className="t">
              <thead><tr><th style={{ textAlign: "left" }}>Par</th><th>Relação</th><th>Correlação</th><th>Jogos</th></tr></thead>
              <tbody>{r.pares.map((x: ParCalc) => (
                <tr key={`${x.a}-${x.b}`}><td style={{ textAlign: "left" }}>{nome(x.a)} × {nome(x.b)}</td><td>{x.tipo}</td>
                  <td className={x.r > 0.05 ? "over" : x.r < -0.05 ? "under" : ""}>{x.r > 0 ? "+" : ""}{x.r.toFixed(2).replace(".", ",")}</td>
                  <td>{x.jogos || "—"}</td></tr>))}</tbody>
            </table></div>
            <p className="muted small">+ = quando uma bate, a outra tende a bater junto; − = tendem a se anular. Já com o lado (over/under) e encolhida quando há poucos jogos.</p>
          </>}
        </>))}
    </>
  );
}

/** Registra a múltipla em Apostas (conferida sozinha com as simples). */
function Registrar({ data, pernas, odd, limpar }: { data: string; pernas: { player_id: number; mercado: string; lado: string; linha: number; odd?: number | null }[];
  odd: number | null; limpar: () => void }) {
  const [un, setUn] = useState(1);
  const [casa, setCasa] = useState(() => { try { return localStorage.getItem("casa") ?? ""; } catch { return ""; } });
  const qc = useQueryClient();
  const corpo = (confirmar = false) => ({ data, pernas, odd: odd ?? 0, unidades: un, casa: casa || undefined, confirmar });
  const m = useMutation({
    mutationFn: async () => {
      try { return await registrarMultipla(corpo()); } catch (e) {
        if (e instanceof LimiteError && confirm(`${e.avisos.join("\n")}\n\nRegistrar mesmo assim?`)) return registrarMultipla(corpo(true));
        throw e;
      }
    },
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["multiplas"] }); qc.invalidateQueries({ queryKey: ["apostas"] }); },
  });
  if (m.isSuccess) return (
    <div className="row" style={{ marginTop: 12 }}>
      <span className="over">Registrada em Apostas ✓</span>
      <Link to="/apostas" className="small">ver em Apostas ›</Link>
      <button className="btn" onClick={limpar}>Limpar boletim</button>
    </div>);
  return (
    <div className="row" style={{ marginTop: 12, alignItems: "flex-end" }}>
      <div className="seg">{[0.5, 1, 2].map((u) => <button key={u} className={u === un ? "on" : ""} onClick={() => setUn(u)}>{u}u</button>)}</div>
      <label className="field">Casa<input className="input" value={casa} placeholder="opcional" onChange={(e) => setCasa(e.target.value)} /></label>
      <button className="btn primary" disabled={!odd || odd <= 1 || m.isPending} onClick={() => m.mutate()}>
        Registrar múltipla{odd ? ` @ ${odd.toFixed(2).replace(".", ",")}` : ""} · {un}u</button>
      {!odd && <span className="muted small">Digite acima a odd que a casa paga pela múltipla.</span>}
      {m.error && !(m.error instanceof LimiteError) && <div className="err small">{String((m.error as Error).message)}</div>}
    </div>
  );
}
