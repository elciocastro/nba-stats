"""Ao Vivo: parcial de cada jogador contra a linha (ou a média) e a projeção
do final no ritmo atual.

Para cada jogador em quadra no jogo:
- **minutos restantes** = tempo de jogo que falta × fatia de minutos que ele
  costuma jogar (minutos esperados / 48), limitado ao que falta para chegar
  aos minutos esperados (+ folga). Corta se o jogo vira blowout no 4º quarto
  (titulares saem) ou se ele tem 5+ faltas;
- **ritmo** = mistura da taxa pré-jogo (projeção / minutos esperados) com a
  taxa ao vivo (parcial / minutos jogados); a ao vivo pesa pouco porque é
  ruidosa (poucos minutos);
- **chance** de passar do alvo com a mesma distribuição calibrada da
  pré-análise (metrics/linhas.prob_above), aplicada ao que falta.

Parâmetros em ``config/projecao.yaml`` (bloco ``ao_vivo``), com padrões aqui.
"""

from __future__ import annotations

import math
import sqlite3
from typing import Any

from .linhas import prob_above

DEFAULTS = {
    "peso_ao_vivo": 0.3,          # peso da taxa ao vivo no ritmo
    "min_minutos_ao_vivo": 6,     # abaixo disso usa só a taxa pré-jogo
    "folga_minutos": 4,           # pode passar dos minutos esperados em até X
    "blowout_margem": 20,         # 4º quarto com esta margem: titulares saem
    "blowout_fator": 0.4,         # fração dos minutos restantes em blowout
    "faltas_limite": 5,
    "faltas_fator": 0.7,
    # destaque do box score: a partir de quanto vale marcar (evita "1 rebote" virar destaque)
    "destaque_minimo": {"pts": 10, "reb": 5, "ast": 4, "fg3m": 2, "pra": 15},
    "destaque_min_jogos": 3,      # jogos na temporada para ter média
    "destaque_ritmo": 1.25,       # produção por minuto acima da média por este fator
    "destaque_ritmo_minutos": 8,  # minutos em quadra para falar em ritmo
}
REG_PERIOD, OT_PERIOD = 12.0, 5.0


def game_minutes_left(status: int, period: int, clock_seconds: float) -> float:
    """Minutos de jogo que faltam (tempo regulamentar; prorrogação conta 5)."""
    if status == 3:
        return 0.0
    if status == 1 or period == 0:
        return 48.0
    clock = clock_seconds / 60
    if period <= 4:
        return (4 - period) * REG_PERIOD + clock
    return clock  # prorrogação: só o que resta dela


def player_live(atual: float, minutos: float, faltas: int, pre: dict[str, Any], alvo: float | None,
                game: dict[str, Any], market: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    """Projeção do final e chance de passar de ``alvo`` para um jogador."""
    c = {**DEFAULTS, **(cfg or {})}
    left = game_minutes_left(game["status"], game["periodo"], game["relogio_seg"])
    exp_min = pre.get("min_esperado") or 0
    proj = pre.get("proj")
    flags = []
    if left <= 0 or not exp_min or proj is None:
        restante = 0.0
    else:
        share = min(exp_min / 48, 1.0)
        restante = min(left * share, max(exp_min - minutos, 0) + c["folga_minutos"], left)
        margin = abs((game.get("placar_casa") or 0) - (game.get("placar_fora") or 0))
        if game["periodo"] >= 4 and margin >= c["blowout_margem"]:
            restante *= c["blowout_fator"]
            flags.append("blowout")
        if faltas >= c["faltas_limite"]:
            restante *= c["faltas_fator"]
            flags.append("faltas")
    rate_pre = proj / exp_min if proj is not None and exp_min else 0.0
    rate = rate_pre
    if minutos >= c["min_minutos_ao_vivo"]:
        rate = (1 - c["peso_ao_vivo"]) * rate_pre + c["peso_ao_vivo"] * atual / minutos
    mu = rate * restante
    final = atual + mu
    if alvo is None:
        chance = None
    elif atual > alvo:
        chance = 1.0
    elif restante <= 0:
        chance = 0.0
    else:
        chance = prob_above(mu, alvo - atual, market)
    if alvo is not None and atual > alvo:
        status = "bateu"
    elif chance is None:
        status = None
    elif chance >= 0.5:
        status = "a caminho"
    elif chance >= 0.2:
        status = "precisa acelerar"
    else:
        status = "longe"
    return {"atual": atual, "minutos": minutos, "restante": round(restante, 1), "final": round(final, 1),
            "chance": None if chance is None else round(chance, 3), "falta": None if alvo is None else round(alvo - atual, 1),
            "status": status, "alertas": flags}


def pre_from_report(report: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    """Pré-análise de cada jogador (do relatório do dia) no formato de ``live_report``."""
    return {p["player_id"]: {"proj": p.get("proj"), "min_esperado": (p.get("proj_detalhe") or {}).get("minutos"),
                             "linha": p.get("linha"), "linha_ref": p.get("linha_ref"),
                             "casa": p.get("casa"),
                             "odd_over": p.get("odd_over"), "odd_under": p.get("odd_under"), "media": p.get("temporada"),
                             "l10": p.get("l10"), "jogador": p["jogador"], "time": p["time"]}
            for g in report for p in g["jogadores"]}


def live_report(games: list[dict[str, Any]], pre: dict[int, dict[str, Any]], stat: str,
                params: dict[str, Any], target: str = "linha") -> list[dict[str, Any]]:
    """Jogos ao vivo com os jogadores que têm pré-análise.

    ``pre`` = {player_id: {proj, min_esperado, linha, linha_ref, media, l10,
    jogador, time}} montado do relatório do dia para ``stat``. ``target`` =
    'linha' (linha da casa ou referência) ou 'media' (média da temporada).
    """
    market = (params.get("mercados") or {}).get(stat) or {}
    cfg = params.get("ao_vivo") or {}
    out = []
    for g in games:
        players = []
        for jp in g["jogadores"]:
            info = pre.get(jp["player_id"])
            if not info or not jp.get("ativo", True):
                continue
            atual = _value(jp, stat)
            alvo = info.get("linha") if target == "linha" else info.get("media")
            row = player_live(atual, jp["minutos"], jp.get("faltas", 0), info, alvo, g, market, cfg)
            players.append({**row, "player_id": jp["player_id"], "jogador": info.get("jogador") or jp["nome"],
                            "time": info.get("time"), "alvo": alvo, "linha_ref": info.get("linha_ref"),
                            "odd_over": info.get("odd_over"), "odd_under": info.get("odd_under"),
                            "casa": info.get("casa"), "media": info.get("media"), "proj_pre": info.get("proj"),
                            "em_quadra": jp.get("em_quadra"), "faltas": jp.get("faltas", 0)})
        players.sort(key=lambda r: (r["status"] == "bateu", r["chance"] or 0), reverse=True)
        out.append({k: v for k, v in g.items() if k != "jogadores"} | {"jogadores": players,
                   "minutos_restantes": round(game_minutes_left(g["status"], g["periodo"], g["relogio_seg"]), 1)})
    return out


def tracked(live: list[dict[str, Any]], pre: dict[int, dict[str, Any]], stat: str) -> list[dict[str, Any]]:
    """Linhas digitadas de um mercado (``live_report`` contra a linha), inclusive
    as de jogos que ainda não começaram."""
    out, seen = [], set()
    for g in live:
        for p in g["jogadores"]:
            if p["alvo"] is not None and not p["linha_ref"]:
                seen.add(p["player_id"])
                out.append({**p, "mercado": stat, "game_id": g["game_id"], "jogo": f"{g['fora']} @ {g['casa']}",
                            "jogo_status": g["status"], "jogo_texto": g["status_texto"]})
    for pid, info in pre.items():
        if pid in seen or info.get("linha") is None or info.get("linha_ref"):
            continue
        g = next((g for g in live if info.get("time") in (g["casa"], g["fora"])), None)
        if g is None:
            continue
        out.append({"player_id": pid, "jogador": info["jogador"], "time": info["time"], "mercado": stat,
                    "alvo": info["linha"], "linha_ref": False, "casa": info.get("casa"), "odd_over": info.get("odd_over"),
                    "odd_under": info.get("odd_under"), "atual": 0, "final": info.get("proj"), "chance": None,
                    "falta": info["linha"], "status": None, "minutos": 0, "game_id": g["game_id"],
                    "jogo": f"{g['fora']} @ {g['casa']}", "jogo_status": g["status"], "jogo_texto": g["status_texto"]})
    return out


def bet_live(bet: dict[str, Any], jp: dict[str, Any] | None, game: dict[str, Any], pre: dict[str, Any] | None,
             market: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    """Uma aposta registrada durante o jogo: parcial, final projetado, chance de
    ganhar e o estado (``pre``, ``ao vivo`` ou o resultado já garantido).

    Over ganha assim que passa da linha; under perde assim que passa. O resto
    só se decide no fim do jogo (empate na linha inteira = devolvida; não
    entrou em quadra = anulada, como a conferência)."""
    line, over = bet["line"], bet["side"] == "over"
    atual = _value(jp, bet["market"]) if jp else 0
    minutos = jp["minutos"] if jp else 0
    fim, comecou = game["status"] == 3, game["status"] >= 2
    r = player_live(atual, minutos, jp.get("faltas", 0) if jp else 0, pre or {}, line, game, market, cfg)
    if atual > line:
        estado = "ganhou" if over else "perdeu"
    elif fim and not game.get("jogadores"):
        estado = "encerrado"  # sem box score: a conferência decide depois
    elif fim:
        estado = "anulada" if not minutos else "devolvida" if atual == line else "perdeu" if over else "ganhou"
    else:
        estado = "ao vivo" if comecou else "pre"
    if estado in ("ganhou", "perdeu", "devolvida", "anulada"):
        chance = {"ganhou": 1.0, "perdeu": 0.0}.get(estado)
    elif not pre or r["chance"] is None or not comecou or estado == "encerrado":
        chance = None
    else:
        chance = round(r["chance"] if over else 1 - r["chance"], 3)
    return {"id": bet["id"], "player_id": bet["player_id"], "jogador": bet.get("jogador"), "mercado": bet["market"],
            "lado": bet["side"], "linha": line, "odd": bet["odd"], "unidades": bet["units"], "casa": bet.get("bookmaker"),
            "atual": atual, "minutos": minutos, "final": r["final"] if pre else None, "chance": chance, "estado": estado,
            # over: quanto falta para passar; under: quanto ainda pode fazer sem passar
            "falta": max(math.floor(line) + 1 - atual, 0) if over else max(math.ceil(line) - 1 - atual, 0),
            "game_id": game["game_id"], "jogo": f"{game['fora']} @ {game['casa']}", "jogo_status": game["status"],
            "jogo_texto": game.get("status_texto"), "periodo": game.get("periodo"), "relogio_seg": game.get("relogio_seg"),
            "placar": f"{game['fora']} {game.get('placar_fora', 0)} x {game.get('placar_casa', 0)} {game['casa']}"}


def bets_live(games: list[dict[str, Any]], bets: list[dict[str, Any]], pres: dict[str, dict[int, dict[str, Any]]],
              params: dict[str, Any], team_of: dict[int, str] | None = None) -> list[dict[str, Any]]:
    """As apostas do dia contra o placar ao vivo. ``pres`` = {mercado:
    ``pre_from_report``}; ``team_of`` = {player_id: sigla} para achar o jogo de
    quem ainda não aparece no box score. Aposta sem jogo hoje fica de fora."""
    cfg = params.get("ao_vivo") or {}
    out = []
    for b in bets:
        pre = (pres.get(b["market"]) or {}).get(b["player_id"])
        team = (pre or {}).get("time") or (team_of or {}).get(b["player_id"])
        g = next((g for g in games if g["game_id"] == b.get("game_id")), None) \
            or next((g for g in games if any(p["player_id"] == b["player_id"] for p in g["jogadores"])), None) \
            or next((g for g in games if team and team in (g["casa"], g["fora"])), None)
        if g is None:
            continue
        jp = next((p for p in g["jogadores"] if p["player_id"] == b["player_id"]), None)
        market = (params.get("mercados") or {}).get(b["market"]) or {}
        out.append(bet_live(b, jp, g, pre, market, cfg))
    ordem = {"ao vivo": 0, "pre": 1, "ganhou": 2, "perdeu": 2, "encerrado": 3, "devolvida": 3, "anulada": 3}
    out.sort(key=lambda r: (ordem[r["estado"]], -(r["chance"] or 0)))
    return out


def mark_box(conn: sqlite3.Connection, box: dict[str, Any], cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Compara cada jogador do box score com a média dele na temporada, antes do
    jogo: ``destaque[stat]`` = "acima" (já passou da média) ou "ritmo" (produz
    por minuto bem mais que o normal; só com o jogo em andamento)."""
    c = {**DEFAULTS, **(cfg or {})}
    day = str(box["data"])[:10]
    season = box.get("temporada") or (int(day[:4]) if int(day[5:7]) >= 7 else int(day[:4]) - 1)
    ids = [p["player_id"] for t in box["times"] for p in t["jogadores"]]
    medias = {}
    if ids:
        marks = ",".join("?" * len(ids))
        medias = {r["player_id"]: dict(r) for r in conn.execute(f"""
            SELECT s.player_id, COUNT(*) AS jogos, AVG(s.minutes) AS min, AVG(s.pts) AS pts, AVG(s.reb) AS reb,
                   AVG(s.ast) AS ast, AVG(s.fg3m) AS fg3m, AVG(s.pts + s.reb + s.ast) AS pra
            FROM player_game_stats s JOIN games g ON g.id = s.game_id
            WHERE g.season = ? AND g.date < ? AND g.postseason = 0 AND s.minutes > 0 AND s.player_id IN ({marks})
            GROUP BY s.player_id""", (season, day, *ids))}
    for t in box["times"]:
        for p in t["jogadores"]:
            m = medias.get(p["player_id"])
            p["media"], p["destaque"] = None, {}
            if not m or m["jogos"] < c["destaque_min_jogos"]:
                continue
            p["media"] = {k: round(m[k], 1) for k in c["destaque_minimo"] if m[k] is not None}
            for k, minimo in c["destaque_minimo"].items():
                v, media = p.get(k) or 0, m[k]
                if not media:
                    continue
                if v > media and v >= minimo:
                    p["destaque"][k] = "acima"
                elif (box.get("ao_vivo") and media >= minimo and m["min"] and p["min"] >= c["destaque_ritmo_minutos"]
                      and v / p["min"] >= c["destaque_ritmo"] * media / m["min"]):
                    p["destaque"][k] = "ritmo"
    return box


def _value(p: dict[str, Any], stat: str) -> float:
    pts, reb, ast = p.get("pts", 0), p.get("reb", 0), p.get("ast", 0)
    derived = {"pra": pts + reb + ast, "pr": pts + reb, "pa": pts + ast, "ra": reb + ast,
               "fg2m": p.get("fgm", 0) - p.get("fg3m", 0), "fg2a": p.get("fga", 0) - p.get("fg3a", 0)}
    return derived.get(stat, p.get(stat, 0))


def bets_today(conn: sqlite3.Connection, games: list[dict[str, Any]], params: dict[str, Any],
               user_id: int | None = None) -> list[dict[str, Any]]:
    """As apostas registradas para o dia do placar (``user_id`` = só as da
    pessoa; None = todas), com o andamento de ``bets_live``."""
    if not games:
        return []
    from ..ingest import last_refresh
    from .painel import day_reports
    day = games[0]["data"]
    bets = [dict(r) for r in conn.execute(
        "SELECT b.*, p.first_name || ' ' || p.last_name AS jogador, t.abbreviation AS time FROM bets b"
        " LEFT JOIN players p ON p.id = b.player_id LEFT JOIN teams t ON t.id = p.team_id"
        " WHERE b.date = ? AND (? IS NULL OR b.user_id = ?) ORDER BY b.id", (day, user_id, user_id))]
    if not bets:
        return []
    mercados = sorted({b["market"] for b in bets})
    reports = day_reports(conn, day, mercados, last_refresh(conn), None)
    pres = {m: pre_from_report(rep) for m, rep in reports.items()}
    return bets_live(games, bets, pres, params, {b["player_id"]: b["time"] for b in bets if b["time"]})
