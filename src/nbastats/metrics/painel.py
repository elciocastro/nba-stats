"""Relatório do dia pronto para as telas (API).

Junta matchup_report + linhas da casa + histórico de todas as temporadas +
selo BetânIAG + validação. O cálculo pesado fica em cache por (dia, versão dos
dados): as contas da temporada e os históricos servem a todos os mercados, e
cada mercado guarda o seu relatório. As linhas, que mudam a cada digitação,
são aplicadas sempre por cima de uma cópia.
"""

from __future__ import annotations

import copy
import sqlite3
import threading
from collections.abc import Iterable
from typing import Any

from . import betaniag as bt
from . import historico as hs
from . import jogo_linhas as jl
from . import movimento as mv
from .linhas import attach_lines, lines_for, load_odds_config, odds_for
from .matchup import load_matchup_rules, matchup_report
from .projecao import load_projection_params

# (dia, versão) -> {"comum": contas da temporada, "logs": históricos, "mercados": {stat: relatório}}
_CACHE: dict[tuple, dict[str, Any]] = {}
_MAX = 4  # dias/versões guardados: a VPS tem pouca memória
_LOCK = threading.RLock()  # dois pedidos ao mesmo tempo não fazem a mesma conta


def limpar() -> None:
    with _LOCK:
        _CACHE.clear()


def _base(conn: sqlite3.Connection, day: str, stat: str, version: str | None, params: dict[str, Any]):
    key = (day, version)
    item = _CACHE.get(key)
    if item is None or stat not in item["mercados"]:
        with _LOCK:
            item = _CACHE.get(key)
            if item is None:
                for k in [k for k in _CACHE if k[0] == day]:  # versão antiga do mesmo dia
                    del _CACHE[k]
                while len(_CACHE) >= _MAX:
                    _CACHE.pop(next(iter(_CACHE)))
                item = _CACHE[key] = {"comum": {}, "logs": None, "mercados": {}}
            if stat not in item["mercados"]:
                report = matchup_report(conn, day, stat, load_matchup_rules(), params, item["comum"])
                if item["logs"] is None:  # os jogadores são os mesmos em todos os mercados
                    ids = sorted({p["player_id"] for g in report for p in g["jogadores"]})
                    item["logs"] = hs.player_logs(conn, ids, day) if ids else {}
                item["mercados"][stat] = report
    return item["mercados"][stat], item["logs"]


def day_reports(conn: sqlite3.Connection, day: str, stats: Iterable[str], version: str | None,
                cfg: dict[str, Any] | None) -> dict[str, list[dict[str, Any]]]:
    """``day_report`` de vários mercados, lendo as configurações uma vez só."""
    params, odds_cfg, bt_cfg = load_projection_params(), load_odds_config(), cfg or bt.load_betaniag()
    return {s: day_report(conn, day, s, version, cfg, params, odds_cfg=odds_cfg, bt_cfg=bt_cfg) for s in stats}


def day_report(conn: sqlite3.Connection, day: str, stat: str, version: str | None,
               cfg: dict[str, Any] | None, params: dict[str, Any] | None = None,
               odds_cfg: dict[str, Any] | None = None, bt_cfg: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Relatório do dia para ``stat``. ``cfg`` = BetânIAG ligado (ou None)."""
    params = params or load_projection_params()
    report, logs = _base(conn, day, stat, version, params)
    if not report:
        return []
    # cópia só do que muda: o histórico (grande) é compartilhado e só de leitura
    report = [{**copy.deepcopy({k: v for k, v in g.items() if k != "jogadores"}),
               "jogadores": [{**copy.deepcopy({k: v for k, v in p.items() if k != "historico"}),
                              "historico": list(p["historico"])} for p in g["jogadores"]]} for g in report]
    report = attach_lines(report, stat, lines_for(conn, day, stat), params, odds_for(conn, day, stat, odds_cfg))
    report = mv.attach_moves(report, mv.moves(conn, day, stat, odds_cfg))
    report = jl.attach_game_lines(conn, report, day, odds_cfg)
    report = hs.attach_history(report, None, day, stat, logs=logs)
    bt_cfg = bt_cfg or cfg or bt.load_betaniag()
    for g in report:
        g["validacao"] = bt.validation(g, bt_cfg)
        for p in g["jogadores"]:
            p["selo"] = bt.seal(p, cfg) if cfg else None
    return report
