"""Apostas de valor (edge): onde a nossa chance supera a chance que a odd paga.

- **chance implícita** da odd decimal: ``1 / odd`` (2,00 → 50%);
- **edge**: nossa chance − chance implícita (60% numa odd 2,00 → +10 p.p.);
- **valor esperado (EV)**: ``chance × odd − 1`` por unidade apostada;
- **odd justa**: ``1 / chance``, o empate; **odd mínima**: a que dá o edge
  mínimo configurado, ``1 / (chance − edge_minimo)``.

Valor não quer dizer que vai bater: uma prop de 60% perde 4 em cada 10. O
edge só diz que, repetida muitas vezes, a aposta tende a pagar mais do que
custa, se a nossa chance estiver bem calibrada (página Conferência).

Duas listas a partir dos relatórios (matchup_report + attach_lines), um por
mercado:
- **com_odd**: linha da casa com odd digitada; cada lado com odd é avaliado,
  e entra quem passa do edge mínimo, ordenado pelo edge;
- **sem_odd**: as maiores chances sem odd (linha da casa sem odd ou linha de
  referência), com a odd mínima que a casa precisa pagar para ter valor.

Ficam de fora os jogos que já começaram. Na linha inteira o empate devolve a
aposta: a chance já vem sem o empate, e o EV desconta a parte devolvida.

Critérios em ``config/apostas.yaml`` (seção ``valor``).
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from .betaniag import tipoff
from .linhas import expected_value, fair_odd

FORA = ("Out", "Doubtful")  # nem entra: provavelmente não joga


def now_et() -> datetime:
    """Agora no horário da agenda da NBA (ET, sem fuso)."""
    return datetime.now(ZoneInfo("America/New_York")).replace(tzinfo=None)


VIRADA_H = 4  # o dia de jogos só vira às 4h de Nova York (6h de Brasília)


def nba_day(agora_et: datetime | None = None) -> str:
    """Dia de jogos de agora. Os jogos são gravados no dia de Nova York e os da
    noite vão até ~1h de lá (3h de Brasília): pela data de Brasília, depois da
    meia-noite o site dizia que não havia jogos."""
    return ((agora_et or now_et()) - timedelta(hours=VIRADA_H)).date().isoformat()


def started(game: dict[str, Any], agora: datetime) -> bool:
    """Jogo com placar ou cujo horário da agenda já passou."""
    if game.get("home_team_score") is not None or game.get("status") == "Final":
        return True
    tip = tipoff(game)
    return tip is not None and agora >= tip


def implied(odd: float | None) -> float | None:
    """Chance implícita na odd decimal (sem tirar a margem da casa)."""
    return 1 / odd if odd and odd > 1 else None


def edge(prob: float | None, odd: float | None) -> float | None:
    imp = implied(odd)
    return None if prob is None or imp is None else prob - imp


def min_odd(prob: float | None, edge_min: float) -> float | None:
    """Menor odd que ainda dá o edge mínimo para essa chance."""
    if prob is None or prob - edge_min <= 0:
        return None
    return 1 / (prob - edge_min)


def _base(p: dict[str, Any], stat: str) -> dict[str, Any]:
    return {"player_id": p["player_id"], "jogador": p["jogador"], "time": p["time"],
            "adversario": p["adversario"], "game_id": p.get("game_id"), "mercado": stat,
            "linha": p.get("linha"), "linha_ref": bool(p.get("linha_ref")), "proj": p.get("proj"),
            "lesao": p.get("lesao"), "p_push": p.get("p_push"), "l10": p.get("l10")}


def _market_no_vig(p: dict[str, Any], side: str) -> float | None:
    oo, ou = p.get("odd_over"), p.get("odd_under")
    if not oo or not ou or oo <= 1 or ou <= 1:
        return None
    io, iu = 1 / oo, 1 / ou
    po = io / (io + iu)
    return po if side == "over" else 1 - po


def value_bets(reports: dict[str, list[dict[str, Any]]], cfg: dict[str, Any] | None = None,
               min_media: dict[str, float] | None = None, agora: datetime | None = None,
               mercados_sem_odd: Iterable[str] | None = None) -> dict[str, Any]:
    cfg = cfg or {}
    edge_min = float(cfg.get("edge_minimo", 0.03))
    top = int(cfg.get("top", 40))
    min_media = min_media or {}
    com_odd: list[dict[str, Any]] = []
    sem_odd: list[dict[str, Any]] = []
    avaliadas = 0
    agora = agora or now_et()
    mercados_sem_odd = set(reports if mercados_sem_odd is None else mercados_sem_odd)
    for stat, rep in reports.items():
        for g in rep:
            if started(g.get("jogo") or {}, agora):
                continue
            for p in g["jogadores"]:
                if p.get("p_over") is None or p.get("lesao") in FORA:
                    continue
                # uma opção por casa (ou só a linha digitada); fica a melhor de cada lado
                opcoes = p.get("odds_casas") or ([] if p.get("linha_ref") else [p])
                has_odd = False
                for lado in ("over", "under"):
                    melhor = None
                    for o in opcoes:
                        odd, prob = o.get(f"odd_{lado}"), o.get(f"p_{lado}")
                        if not odd or prob is None:
                            continue
                        has_odd = True
                        avaliadas += 1
                        e = edge(prob, odd)
                        if e is not None and e >= edge_min and (melhor is None or e > melhor["edge"]):
                            melhor = {**_base(p, stat), "linha": o["linha"], "linha_ref": False, "casa": o.get("casa"),
                                      "lado": lado, "chance": prob, "odd": odd, "implicita": implied(odd), "edge": e,
                                      "ev": expected_value(prob, odd, o.get("p_push")), "p_push": o.get("p_push"),
                                      "odd_justa": fair_odd(prob), "chance_mercado": _market_no_vig(o, lado)}
                    if melhor:
                        com_odd.append(melhor)
                # média baixa: a casa nem oferece (mas odd digitada é sempre avaliada)
                if not has_odd and stat in mercados_sem_odd and (p.get("l10") or 0) >= min_media.get(stat, 0):
                    lado = "over" if p["p_over"] >= 0.5 else "under"
                    prob = p[f"p_{lado}"]
                    sem_odd.append({**_base(p, stat), "lado": lado, "chance": prob,
                                    "odd_justa": fair_odd(prob), "odd_minima": min_odd(prob, edge_min)})
    com_odd.sort(key=lambda r: r["edge"], reverse=True)
    # linha da casa (sem odd) antes da de referência: a referência é só L10 arredondado
    sem_odd.sort(key=lambda r: (r["linha_ref"], -r["chance"]))
    seen: set[int] = set()
    melhores = []
    for r in sem_odd:  # uma por jogador: a de maior chance
        if r["player_id"] not in seen:
            seen.add(r["player_id"])
            melhores.append(r)
    return {"edge_minimo": edge_min, "avaliadas": avaliadas, "com_odd": com_odd[:top], "sem_odd": melhores[:top]}
