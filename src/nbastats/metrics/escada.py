"""Escada de linhas: a chance em várias linhas acima e abaixo da principal.

Serve para escolher entre uma linha mais segura (odd menor) e uma mais
arriscada (odd maior), e para montar múltiplas com linha alternativa.

Coerência com a tela: na linha da casa, a chance mostrada mistura o modelo com
a casa (``mistura_mercado``). A escada acha a média que dá exatamente essa
chance na linha da casa e usa a mesma curva do modelo (distribuição do
mercado) nos outros degraus. Sem linha da casa, usa a projeção pura.

A linha principal de outra casa que caia entre os degraus vira degrau também;
onde alguma casa tem a linha, entra a odd dela e o valor esperado. Degraus e passos em ``config/projecao.yaml`` (escada).
"""

from __future__ import annotations

from typing import Any

from .linhas import expected_value, fair_odd, over_pct, prob_over, prob_push

PASSO_PADRAO = 1.0


def _media_coerente(proj: float, linha: float, alvo: float, market: dict[str, Any]) -> float:
    """Média em que o modelo dá ``alvo`` de over na ``linha`` (bisseção; a chance cresce com a média)."""
    lo, hi = 0.0, max(proj, linha) * 3 + 10
    for _ in range(60):
        mid = (lo + hi) / 2
        if (prob_over(mid, linha, market) or 0.0) < alvo:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def ladder(p: dict[str, Any], stat: str, params: dict[str, Any]) -> list[dict[str, Any]]:
    """Degraus de ``p`` (jogador do relatório do dia, já com linha e chances)."""
    linha, proj = p.get("linha"), p.get("proj")
    if linha is None or proj is None:
        return []
    market = (params.get("mercados") or {}).get(stat) or {}
    cfg = params.get("escada") or {}
    passo = float((cfg.get("passo") or {}).get(stat, PASSO_PADRAO))
    n = int(cfg.get("degraus", 3))

    mu = proj
    if not p.get("linha_ref") and p.get("p_over") is not None:
        mu = _media_coerente(proj, linha, p["p_over"], market)

    casas = {}
    for c in p.get("casas") or []:  # primeira casa (a preferida) com cada linha
        casas.setdefault(c["linha"], c)
    hist = p.get("historico_total") or []  # todas as temporadas, mais recente primeiro
    vals = [g[stat] for g in hist if g.get(stat) is not None]
    temporada = [g[stat] for g in hist if g.get("season") == p.get("temporada_atual") and g.get(stat) is not None]

    degraus = {round(linha + k * passo, 1) for k in range(-n, n + 1)}
    lo, hi = min(degraus), max(degraus)
    degraus |= {c for c in casas if lo <= c <= hi}  # linha de outra casa entre os degraus também entra
    out = []
    for lin in sorted(degraus):
        if lin < 0.5:
            continue
        po = prob_over(mu, lin, market)
        push = prob_push(mu, lin, market) or 0.0
        casa = casas.get(lin)
        degrau = {
            "linha": lin, "principal": lin == linha, "p_over": round(po, 3), "p_under": round(1 - po, 3),
            "justa_over": round(fair_odd(po), 2) if po else None,
            "justa_under": round(fair_odd(1 - po), 2) if po < 1 else None,
            "l10": over_pct(vals[:10], lin), "l20": over_pct(vals[:20], lin), "temporada": over_pct(temporada, lin),
            "casa": None,
        }
        if casa:
            degrau["casa"] = {"nome": casa["casa"], "odd_over": casa["odd_over"], "odd_under": casa["odd_under"],
                              "ev_over": expected_value(po, casa["odd_over"], push),
                              "ev_under": expected_value(1 - po, casa["odd_under"], push)}
        out.append(degrau)
    return out
