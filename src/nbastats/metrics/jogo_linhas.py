"""Total e handicap do jogo (linhas das casas) como contexto.

Da casa preferida com linha recente (mesma regra de idade das props):

- **total** do jogo e o nível contra a média da temporada (``alto`` a partir
  de ``total_alto_pts`` acima; ``baixo`` abaixo): jogo de muitos pontos tende
  a dar mais posses e números para todo mundo;
- **handicap**: quem a casa põe como favorito e por quanto, lado a lado com a
  margem do nosso modelo; diferença grande merece um olhar (lesão de última
  hora?);
- **pontos esperados de cada time** (o total implícito): total/2 ∓ handicap/2.

Não entra na projeção (calibrada sem isso); é leitura de contexto.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from .linhas import load_odds_config


def game_lines(conn: sqlite3.Connection, day: str, cfg: dict[str, Any] | None = None,
               now: datetime | None = None) -> dict[tuple[int, int], dict[str, Any]]:
    """{(mandante, visitante): linha da casa preferida} com odd recente; depois
    do início vale a de fechamento."""
    cfg = load_odds_config() if cfg is None else cfg
    casas = list(cfg.get("casas") or [])
    now = now or datetime.now(timezone.utc)
    idade = timedelta(minutes=cfg.get("idade_max_min", 90))
    out: dict[tuple[int, int], dict[str, Any]] = {}
    rows = [dict(r) for r in conn.execute("SELECT * FROM game_odds WHERE date = ?", (day,))]
    rows.sort(key=lambda r: casas.index(r["book"]) if r["book"] in casas else 99)
    for r in rows:
        ref = min(now, datetime.fromisoformat(r["starts_at"]))
        if casas and r["book"] not in casas or datetime.fromisoformat(r["updated_at"]) < ref - idade:
            continue
        out.setdefault((r["home_team_id"], r["visitor_team_id"]), r)
    return out


def season_total(conn: sqlite3.Connection, season: int, before: str) -> float | None:
    """Média de pontos somados por jogo na temporada (só jogos encerrados)."""
    r = conn.execute("SELECT AVG(home_team_score + visitor_team_score), COUNT(*) FROM games WHERE season = ?"
                     " AND date < ? AND postseason = 0 AND home_team_score IS NOT NULL AND status LIKE 'Final%'",
                     (season, before)).fetchone()
    return round(r[0], 1) if r and r[1] and r[1] >= 20 else None


def context(line: dict[str, Any] | None, home: str, visitor: str, margem_modelo: float | None,
            media_total: float | None, cfg: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """Leitura de uma linha de jogo. ``margem_modelo`` = margem esperada do
    mandante pelo nosso modelo (positiva = mandante favorito)."""
    if not line or (line.get("total") is None and line.get("spread_home") is None):
        return None
    cfg = cfg or {}
    alto = float(cfg.get("total_alto_pts", 6))
    total, spread = line.get("total"), line.get("spread_home")
    out: dict[str, Any] = {"casa": line["book"], "total": total, "spread_casa": spread, "total_media": media_total,
                           "total_vs_media": None, "total_nivel": None, "favorito": None, "margem": None,
                           "pts_casa": None, "pts_fora": None, "dif_modelo": None,
                           "ml_casa": line.get("ml_home"), "ml_fora": line.get("ml_away")}
    if total is not None and media_total:
        d = round(total - media_total, 1)
        out["total_vs_media"] = d
        out["total_nivel"] = "alto" if d >= alto else "baixo" if d <= -alto else "normal"
    if spread is not None:
        margem_casa = -spread  # handicap -6,5 do mandante = mandante por 6,5
        out["favorito"] = home if margem_casa > 0 else visitor if margem_casa < 0 else None
        out["margem"] = abs(margem_casa)
        if margem_modelo is not None:
            out["dif_modelo"] = round(margem_modelo - margem_casa, 1)
        if total is not None:
            out["pts_casa"] = round(total / 2 + margem_casa / 2, 1)
            out["pts_fora"] = round(total / 2 - margem_casa / 2, 1)
    return out


def attach_game_lines(conn: sqlite3.Connection, report: list[dict[str, Any]], day: str,
                      cfg: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """``linhas_jogo`` em cada jogo do relatório do dia (None sem linha)."""
    if not report:
        return report
    cfg = load_odds_config() if cfg is None else cfg
    lines = game_lines(conn, day, cfg)
    season = report[0]["jogo"].get("season") if report[0].get("jogo") else None
    media = season_total(conn, season, day) if season and lines else None
    for g in report:
        j = g.get("jogo") or {}
        g["linhas_jogo"] = context(lines.get((j.get("home_team_id"), j.get("visitor_team_id"))), j.get("home"),
                                   j.get("visitor"), g.get("margem_esperada"), media, cfg)
    return report
