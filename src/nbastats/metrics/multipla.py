"""Criar aposta (múltipla) com correlação.

Numa múltipla a casa multiplica as odds como se as pernas fossem
independentes, mas não são: pontos e PRA do mesmo jogador andam juntos; o
armador que dá muita assistência ajuda o pivô a pontuar; o titular de um
time em lavada joga menos e todos os seus números caem juntos.

1. **chance de cada perna**: a mesma da tela (projeção e distribuição do
   mercado; com a linha da casa, misturada com a chance dela);
2. **correlação de cada par**: dos jogos passados (temporada atual e a
   anterior). Mesmo jogador: os jogos dele; jogadores diferentes: os jogos
   em que os dois entraram em quadra (companheiros ou adversários); sem
   jogos em comum (jogos diferentes), zero. Under inverte o sinal. Pouca
   amostra encolhe para zero: r × n / (n + ``encolhimento_jogos``);
3. **chance do conjunto**: cópula gaussiana (simulação com semente fixa,
   para o número não mudar a cada clique).

Parâmetros no bloco ``multipla`` de ``config/projecao.yaml``.
"""

from __future__ import annotations

import math
import random
import sqlite3
from statistics import NormalDist
from typing import Any

from .linhas import blend, model_weight, prob_over
from .matchup import _COLS, _derive

DEFAULTS = {"min_jogos": 8, "encolhimento_jogos": 10, "simulacoes": 20000, "max_pernas": 8}
_N = NormalDist()


def pearson(xs: list[float], ys: list[float]) -> float | None:
    n = len(xs)
    if n < 3:
        return None
    mx, my = sum(xs) / n, sum(ys) / n
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    sx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    sy = math.sqrt(sum((y - my) ** 2 for y in ys))
    return None if sx == 0 or sy == 0 else sxy / (sx * sy)


def _logs(conn: sqlite3.Connection, player_ids: list[int], season: int, before: str) -> dict[int, dict[int, dict[str, Any]]]:
    """{player_id: {game_id: linha com os mercados}} das duas últimas temporadas, antes da data."""
    if not player_ids:
        return {}
    cols = ", ".join(f"COALESCE(s.{c}, 0) AS {c}" for c in _COLS)
    marks = ",".join("?" * len(player_ids))
    out: dict[int, dict[int, dict[str, Any]]] = {}
    for r in conn.execute(f"SELECT s.player_id, s.game_id, s.team_id, {cols} FROM player_game_stats s JOIN games g"
                          f" ON g.id = s.game_id WHERE s.player_id IN ({marks}) AND g.season >= ? AND g.date < ?"
                          " AND s.minutes > 0", (*player_ids, season - 1, before)):
        out.setdefault(r["player_id"], {})[r["game_id"]] = _derive(dict(r))
    return out


def pair_correlation(a: dict[str, Any], b: dict[str, Any], logs: dict[int, dict[int, dict[str, Any]]],
                     cfg: dict[str, Any]) -> dict[str, Any]:
    """Correlação entre duas pernas (já com o sinal de over/under e o encolhimento)."""
    ga, gb = logs.get(a["player_id"], {}), logs.get(b["player_id"], {})
    comuns = sorted(set(ga) & set(gb))
    r = None
    if len(comuns) >= cfg["min_jogos"]:
        r = pearson([ga[g].get(a["mercado"], 0) for g in comuns], [gb[g].get(b["mercado"], 0) for g in comuns])
    bruto = r or 0.0
    sinal = 1 if a["lado"] == b["lado"] else -1
    n = len(comuns)
    usado = sinal * bruto * n / (n + cfg["encolhimento_jogos"]) if r is not None else 0.0
    if a["player_id"] == b["player_id"]:
        tipo = "mesmo jogador"
    elif not comuns:
        tipo = "jogos diferentes"
    else:
        times_a = {ga[g]["team_id"] for g in comuns}
        tipo = "mesmo time" if times_a & {gb[g]["team_id"] for g in comuns} else "adversários"
    return {"r": round(usado, 3), "r_bruto": None if r is None else round(r, 3), "jogos": n, "tipo": tipo}


def _cholesky(m: list[list[float]]) -> list[list[float]] | None:
    n = len(m)
    low = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            s = m[i][j] - sum(low[i][k] * low[j][k] for k in range(j))
            if i == j:
                if s <= 1e-9:
                    return None
                low[i][j] = math.sqrt(s)
            else:
                low[i][j] = s / low[j][j]
    return low


def joint_probability(probs: list[float], corr: list[list[float]], sims: int = 20000, seed: int = 7) -> float:
    """P(todas as pernas) pela cópula gaussiana. Matriz que não fecha (pares
    contraditórios) é encolhida até fechar."""
    n = len(probs)
    if n == 0:
        return 0.0
    if any(p <= 0 for p in probs):
        return 0.0
    if n == 1:
        return probs[0]
    m = [row[:] for row in corr]
    low = _cholesky(m)
    while low is None:
        m = [[1.0 if i == j else 0.9 * m[i][j] for j in range(n)] for i in range(n)]
        low = _cholesky(m)
    cortes = [_N.inv_cdf(1 - min(max(p, 1e-6), 1 - 1e-6)) for p in probs]
    rnd = random.Random(seed)
    hits = 0
    for _ in range(sims):
        z = [rnd.gauss(0, 1) for _ in range(n)]
        if all(sum(low[i][k] * z[k] for k in range(i + 1)) > cortes[i] for i in range(n)):
            hits += 1
    return hits / sims


def leg_probability(leg: dict[str, Any], row: dict[str, Any] | None, params: dict[str, Any]) -> float | None:
    """Chance de uma perna como na tela: modelo na linha pedida; na linha da casa, misturado com a chance dela."""
    if not row or row.get("proj") is None:
        return None
    market = (params.get("mercados") or {}).get(leg["mercado"]) or {}
    po = prob_over(row["proj"], leg["linha"], market)
    if po is not None and row.get("linha") == leg["linha"] and not row.get("linha_ref"):
        po = blend(po, row.get("odd_over"), row.get("odd_under"), model_weight(params))
    if po is None:
        return None
    return po if leg["lado"] == "over" else 1 - po


def build(conn: sqlite3.Connection, day: str, legs: list[dict[str, Any]], reports: dict[str, list[dict[str, Any]]],
          params: dict[str, Any], odd: float | None = None) -> dict[str, Any]:
    """A múltipla montada: chance de cada perna, correlações, chance do
    conjunto, odd justa e (com a odd da casa) o valor esperado."""
    cfg = {**DEFAULTS, **(params.get("multipla") or {})}
    legs = legs[: cfg["max_pernas"]]
    rows = {(m, p["player_id"]): {**p, "_jogo": g.get("jogo") or {}} for m, rep in reports.items()
            for g in rep for p in g["jogadores"]}
    season = int(day[:4]) if int(day[5:7]) >= 7 else int(day[:4]) - 1
    logs = _logs(conn, sorted({lg["player_id"] for lg in legs}), season, day)
    pernas = []
    for lg in legs:
        row = rows.get((lg["mercado"], lg["player_id"]))
        pernas.append({**lg, "jogador": (row or {}).get("jogador") or lg.get("jogador"),
                       "time": (row or {}).get("time"), "adversario": (row or {}).get("adversario"),
                       "game_id": (row or {}).get("game_id"), "chance": leg_probability(lg, row, params),
                       "odd_justa_perna": None})
    for p in pernas:
        p["odd_justa_perna"] = round(1 / p["chance"], 2) if p["chance"] else None
    pares = []
    n = len(pernas)
    corr = [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            c = pair_correlation(pernas[i], pernas[j], logs, cfg)
            if pernas[i]["game_id"] and pernas[j]["game_id"] and pernas[i]["game_id"] != pernas[j]["game_id"]:
                c = {**c, "r": 0.0, "tipo": "jogos diferentes"}  # hoje em jogos diferentes: independentes
            corr[i][j] = corr[j][i] = c["r"]
            pares.append({"a": i, "b": j, **c})
    ok = all(p["chance"] is not None for p in pernas) and n >= 1
    p_ind = math.prod(p["chance"] for p in pernas) if ok else None
    p_corr = joint_probability([p["chance"] for p in pernas], corr, cfg["simulacoes"]) if ok else None
    out = {"pernas": pernas, "pares": pares, "chance_independente": p_ind, "chance": p_corr,
           "fator": round(p_corr / p_ind, 3) if p_ind and p_corr else None,
           "odd_justa": round(1 / p_corr, 2) if p_corr else None,
           "odd_produto": round(math.prod(lg["odd"] for lg in legs), 2) if legs and all(lg.get("odd") for lg in legs) else None,
           "odd": odd, "ev": round(p_corr * odd - 1, 4) if p_corr and odd else None,
           "faltando": [p["jogador"] or p["player_id"] for p in pernas if p["chance"] is None]}
    return out
