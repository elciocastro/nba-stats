"""Movimento da linha: abertura × agora, a partir do histórico das odds.

A carga guarda uma versão cada vez que a casa muda a linha ou a odd
(``odds_history``). Para cada jogador e mercado, na casa preferida que tem
histórico:

- **dif_linha**: linha atual − abertura (−1,5 = a casa baixou a linha);
- **dif_pp**: mudança da chance de over sem a margem, em pontos percentuais
  (+6 = o over ficou mais provável para a casa, a odd do over caiu);
- **mexeu**: linha diferente ou a chance mudou ``movimento_min_pp`` ou mais
  (``config/odds.yaml``).

O mercado reagir (lesão de companheiro, dinheiro grande) costuma aparecer
aqui antes de virar notícia.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from .linhas import load_odds_config, market_prob

MIN_PP = 4.0


def _ponto(r: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    p = market_prob(r["odd_over"], r["odd_under"])
    return {"linha": r["line"], "odd_over": r["odd_over"], "odd_under": r["odd_under"], "visto_em": r["seen_at"],
            "p_over": None if p is None else round(p, 3)}


def summarize(points: list[dict[str, Any]], min_pp: float = MIN_PP) -> dict[str, Any] | None:
    """Abertura e agora de uma casa (pontos em ordem de tempo)."""
    if not points:
        return None
    a, b = points[0], points[-1]
    dif_pp = None if a["p_over"] is None or b["p_over"] is None else round(100 * (b["p_over"] - a["p_over"]), 1)
    dif_linha = round(b["linha"] - a["linha"], 1) + 0.0
    return {"abertura": a, "atual": b, "dif_linha": dif_linha, "dif_pp": dif_pp, "versoes": len(points),
            "mexeu": dif_linha != 0 or (dif_pp is not None and abs(dif_pp) >= min_pp)}


def moves(conn: sqlite3.Connection, day: str, market: str, cfg: dict[str, Any] | None = None) -> dict[int, dict[str, Any]]:
    """{player_id: resumo da casa preferida com histórico} para um mercado."""
    cfg = load_odds_config() if cfg is None else cfg
    casas = list(cfg.get("casas") or [])
    min_pp = float(cfg.get("movimento_min_pp", MIN_PP))
    por: dict[tuple[int, str], list[dict[str, Any]]] = {}
    for r in conn.execute("SELECT * FROM odds_history WHERE date = ? AND market = ? ORDER BY seen_at", (day, market)):
        if not casas or r["book"] in casas:
            por.setdefault((r["player_id"], r["book"]), []).append(_ponto(r))
    out: dict[int, dict[str, Any]] = {}
    for (pid, book), pts in sorted(por.items(), key=lambda kv: casas.index(kv[0][1]) if kv[0][1] in casas else 99):
        if pid not in out:
            out[pid] = {"casa": book, **summarize(pts, min_pp)}
    return out


def attach_moves(report: list[dict[str, Any]], mv: dict[int, dict[str, Any]]) -> list[dict[str, Any]]:
    """``movimento`` em cada jogador do relatório do dia (None sem histórico)."""
    for g in report:
        for p in g["jogadores"]:
            p["movimento"] = mv.get(p["player_id"])
    return report


def history(conn: sqlite3.Connection, day: str, player_id: int, market: str) -> list[dict[str, Any]]:
    """Todas as versões do dia de um jogador e mercado, por casa."""
    por: dict[str, list[dict[str, Any]]] = {}
    for r in conn.execute("SELECT * FROM odds_history WHERE date = ? AND market = ? AND player_id = ? ORDER BY seen_at",
                          (day, market, player_id)):
        por.setdefault(r["book"], []).append(_ponto(r))
    casas = list(load_odds_config().get("casas") or [])
    return [{"casa": b, "pontos": pts, **summarize(pts)} for b, pts in
            sorted(por.items(), key=lambda kv: casas.index(kv[0]) if kv[0] in casas else 99)]
