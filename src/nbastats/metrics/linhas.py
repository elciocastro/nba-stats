"""Linhas de aposta: guardar a linha, chance de over/under, valor esperado e
taxa de acerto contra a linha.

A chance vem da projeção (metrics/projecao.py) e de uma distribuição por
mercado escolhida na calibração: binomial negativa para contagens baixas
(3FM, rebotes, tocos...) e normal para valores altos (pontos, PRA). Sem
linha informada, usa-se uma linha de referência (L10 arredondado para x,5),
marcada como tal na tela.
"""

from __future__ import annotations

import math
import sqlite3
from collections.abc import Iterable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import yaml

# ---------- distribuição ----------

def _normal_sf(line: float, mu: float, sd: float) -> float:
    sd = max(sd, 0.3)
    return 0.5 * (1 - math.erf((line - mu) / (sd * math.sqrt(2))))


def _nb_sf(line: float, mu: float, r: float) -> float:
    """P(X > linha) para binomial negativa de média ``mu`` e dispersão ``r``."""
    mu = max(mu, 0.05)
    k = math.floor(line)
    if k < 0:
        return 1.0
    if r > 1e5:  # sem dispersão extra: Poisson
        cdf = sum(math.exp(-mu + x * math.log(mu) - math.lgamma(x + 1)) for x in range(k + 1))
        return max(0.0, 1 - cdf)
    p = r / (r + mu)
    cdf = sum(math.exp(math.lgamma(x + r) - math.lgamma(r) - math.lgamma(x + 1)
                       + r * math.log(p) + x * math.log(1 - p)) for x in range(k + 1))
    return min(1.0, max(0.0, 1 - cdf))


def _sf(line: float, mu: float, market: dict[str, Any]) -> float:
    if market.get("dist") == "normal":
        return _normal_sf(line, mu, market.get("sd_k", 3.0) * max(mu, 0.3) ** market.get("sd_e", 0.3))
    return _nb_sf(line, mu, market.get("r", 10.0))


def _over_push(mu: float, line: float, market: dict[str, Any]) -> tuple[float, float]:
    """(chance de ficar acima, chance de empatar). Só linha inteira empata."""
    if not float(line).is_integer():
        return _sf(line, mu, market), 0.0
    # a normal é contínua: o valor exato vale a faixa de ±0,5
    alto, baixo = (line + 0.5, line - 0.5) if market.get("dist") == "normal" else (line, line - 1)
    over = _sf(alto, mu, market)
    return over, max(0.0, _sf(baixo, mu, market) - over)


def prob_over(mu: float | None, line: float | None, market: dict[str, Any]) -> float | None:
    """Chance de over entre os resultados que valem: o empate na linha inteira
    devolve a aposta e sai da conta. Assim ``1 - prob_over`` é a chance de under."""
    if mu is None or line is None:
        return None
    over, push = _over_push(mu, line, market)
    p = over / (1 - push) if push < 1 else 0.5
    return shrink(min(1.0, p), market.get("encolhimento", 1.0))


def prob_push(mu: float | None, line: float | None, market: dict[str, Any]) -> float | None:
    """Chance de empatar com a linha (aposta devolvida); 0 em linha quebrada."""
    if mu is None or line is None:
        return None
    return _over_push(mu, line, market)[1]


def prob_above(mu: float, line: float, market: dict[str, Any]) -> float:
    """Chance de ficar estritamente acima, com o empate contando como não (Ao Vivo)."""
    return shrink(_sf(line, mu, market), market.get("encolhimento", 1.0))


def shrink(p: float, b: float) -> float:
    """Recalibração (Platt sem viés): logit(p') = b × logit(p). b < 1 aproxima a
    chance de 50%, corrigindo excesso de confiança nas pontas (ver 0012)."""
    if b == 1.0 or p <= 0.0 or p >= 1.0:
        return p
    p = min(max(p, 1e-9), 1 - 1e-9)
    return 1 / (1 + math.exp(-b * math.log(p / (1 - p))))


def reference_line(l10: float | None) -> float | None:
    """Linha de referência quando não há linha da casa: L10 arredondado para x,5."""
    if l10 is None:
        return None
    return math.floor(l10) + 0.5


def expected_value(prob: float | None, odd: float | None, push: float | None = 0.0) -> float | None:
    """Retorno esperado por unidade apostada com odd decimal (0,05 = +5%).
    ``prob`` já exclui o empate; na parte que empata (``push``) o retorno é zero."""
    if prob is None or not odd:
        return None
    return (1 - (push or 0.0)) * (prob * odd - 1)


def fair_odd(prob: float | None) -> float | None:
    return 1 / prob if prob else None


def over_pct(vals: list[float], line: float | None) -> int | None:
    """% de over entre os jogos que valem: empate com a linha (devolvida) não conta."""
    valem = [v for v in vals if line is not None and v != line]
    return round(100 * sum(1 for v in valem if v > line) / len(valem)) if valem else None


def hit_rate(values: Iterable[float], line: float) -> dict[str, Any]:
    vals = list(values)
    over = sum(1 for v in vals if v > line)
    return {"over": over, "jogos": len(vals), "pct": over_pct(vals, line)}


def hit_rates(history: list[dict[str, Any]], stat: str, line: float,
              opp_id: int | None = None) -> dict[str, dict[str, Any]]:
    """Taxa de over por janela. ``history`` vem do mais recente ao mais antigo."""
    vals = [g[stat] for g in history]
    out = {
        "L5": hit_rate(vals[:5], line), "L10": hit_rate(vals[:10], line),
        "L20": hit_rate(vals[:20], line), "Temporada": hit_rate(vals, line),
        "Casa": hit_rate([g[stat] for g in history if g.get("em_casa")], line),
        "Fora": hit_rate([g[stat] for g in history if not g.get("em_casa")], line),
    }
    if opp_id is not None:
        out["Contra o adversário"] = hit_rate([g[stat] for g in history if g.get("opp_id") == opp_id], line)
    return out


# ---------- linhas guardadas ----------

def line_id(day: str, player_id: int, market: str) -> str:
    return f"{day}:{player_id}:{market}"


def save_line(conn: sqlite3.Connection, day: str, player_id: int, market: str,
              line: float | None, odd_over: float | None = None, odd_under: float | None = None,
              source: str = "manual") -> None:
    """Grava (ou apaga, com linha vazia) a linha de um jogador num mercado e dia."""
    lid = line_id(day, player_id, market)
    if any(o is not None and o <= 1 for o in (odd_over, odd_under)):
        raise ValueError("Odd decimal deve ser maior que 1.")
    if line is None:
        conn.execute("DELETE FROM lines WHERE id = ?", (lid,))
    else:
        conn.execute(
            "INSERT INTO lines (id, date, player_id, market, line, odd_over, odd_under, source, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(id) DO UPDATE SET line=excluded.line, odd_over=excluded.odd_over,"
            " odd_under=excluded.odd_under, source=excluded.source, updated_at=excluded.updated_at",
            (lid, day, player_id, market, line, odd_over, odd_under, source,
             datetime.now(timezone.utc).isoformat(timespec="seconds")))
    conn.commit()


def lines_for(conn: sqlite3.Connection, day: str, market: str) -> dict[int, dict[str, Any]]:
    cur = conn.execute("SELECT player_id, line, odd_over, odd_under, source, updated_at FROM lines"
                       " WHERE date = ? AND market = ?", (day, market))
    return {r["player_id"]: dict(r) for r in cur}


def load_odds_config(path: str | Path = "config/odds.yaml") -> dict[str, Any]:
    p = Path(path)
    return (yaml.safe_load(p.read_text(encoding="utf-8")) or {}) if p.exists() else {}


def odds_for(conn: sqlite3.Connection, day: str, market: str, cfg: dict[str, Any] | None = None,
             now: datetime | None = None) -> dict[int, list[dict[str, Any]]]:
    """Odds automáticas por jogador, na ordem de preferência das casas. Odd velha
    (a casa tirou a prop, ou a carga parou) fica de fora; depois do início do
    jogo vale a de fechamento."""
    cfg = load_odds_config() if cfg is None else cfg
    casas = list(cfg.get("casas") or [])
    now = now or datetime.now(timezone.utc)
    idade = timedelta(minutes=cfg.get("idade_max_min", 90))
    out: dict[int, list[dict[str, Any]]] = {}
    for r in conn.execute("SELECT * FROM odds WHERE date = ? AND market = ?", (day, market)):
        ref = min(now, datetime.fromisoformat(r["starts_at"]))
        if r["book"] in casas and datetime.fromisoformat(r["updated_at"]) >= ref - idade:
            out.setdefault(r["player_id"], []).append(
                {"casa": r["book"], "linha": r["line"], "odd_over": r["odd_over"], "odd_under": r["odd_under"],
                 "updated_at": r["updated_at"]})
    for v in out.values():
        v.sort(key=lambda o: casas.index(o["casa"]))
    return out


def markets_with_lines(conn: sqlite3.Connection, day: str) -> list[str]:
    """Mercados com linha digitada ou odd automática no dia."""
    return [r[0] for r in conn.execute("SELECT market FROM lines WHERE date = ? UNION SELECT market FROM odds"
                                       " WHERE date = ? ORDER BY 1", (day, day))]


def find_player(conn: sqlite3.Connection, text: str) -> list[dict[str, Any]]:
    """Busca por parte do nome, sem acento e sem diferenciar maiúsculas."""
    from ..sources.injury_report import normalize_name

    key = normalize_name(text)
    rows = conn.execute("SELECT id, first_name, last_name FROM players").fetchall()
    return [dict(r) for r in rows if key and key in normalize_name(f"{r['first_name']}{r['last_name']}")]


# ---------- juntar com a análise ----------

def market_prob(odd_over: float | None, odd_under: float | None) -> float | None:
    """Chance de over que a casa dá, sem a margem (as duas odds juntas)."""
    if not odd_over or not odd_under:
        return None
    return (1 / odd_over) / (1 / odd_over + 1 / odd_under)


def model_weight(params: dict[str, Any] | None) -> float:
    """Peso do modelo na chance final quando há odd da casa (config/projecao.yaml,
    mistura_mercado.peso_modelo). Medido em 05 a 07/12/2026 (0,3) e de novo em
    05 a 25/12/2026 (0,2): o modelo sozinho erra mais que a casa e exagera o
    valor esperado."""
    return float(((params or {}).get("mistura_mercado") or {}).get("peso_modelo", 1.0))


def blend(p_model: float | None, odd_over: float | None, odd_under: float | None, peso: float) -> float | None:
    """Chance final: peso × modelo + (1 − peso) × casa sem margem. Sem as duas
    odds, fica a do modelo."""
    pm = market_prob(odd_over, odd_under)
    if p_model is None or pm is None:
        return p_model
    return peso * p_model + (1 - peso) * pm


def compare_books(proj: float | None, odds: list[dict[str, Any]], market: dict[str, Any],
                  peso: float = 1.0) -> list[dict[str, Any]]:
    """Todas as casas do jogador com a nossa chance e o valor esperado de cada
    lado na linha de cada uma. ``melhor_over``/``melhor_under`` marcam a casa de
    maior valor esperado em cada lado (linhas diferentes contam: meio ponto a
    favor pode valer mais que uma odd maior)."""
    out = []
    for o in odds:
        o = dict(o)
        modelo, push = prob_over(proj, o["linha"], market), prob_push(proj, o["linha"], market)
        po = blend(modelo, o["odd_over"], o["odd_under"], peso)
        o["p_over_modelo"] = round(modelo, 3) if modelo is not None else None
        o["p_over"] = round(po, 3) if po is not None else None
        o["p_under"] = round(1 - po, 3) if po is not None else None
        o["p_push"] = push
        o["ev_over"] = expected_value(po, o["odd_over"], push)
        o["ev_under"] = expected_value(None if po is None else 1 - po, o["odd_under"], push)
        out.append(o)
    for lado in ("over", "under"):
        evs = [o for o in out if o[f"ev_{lado}"] is not None]
        best = max(evs, key=lambda o: o[f"ev_{lado}"], default=None)
        for o in out:
            o[f"melhor_{lado}"] = len(out) > 1 and o is best
    return out


def attach_lines(report: list[dict[str, Any]], stat: str, lines: dict[int, dict[str, Any]],
                 params: dict[str, Any], odds: dict[int, list[dict[str, Any]]] | None = None) -> list[dict[str, Any]]:
    """Acrescenta linha, chance de over/under, valor esperado e taxas de acerto
    a cada jogador do relatório de matchups (com projeção)."""
    market = (params.get("mercados") or {}).get(stat) or {}
    peso = model_weight(params)
    for game in report:
        for p in game["jogadores"]:
            saved = lines.get(p["player_id"])  # digitada vale mais que a automática
            p["casas"] = compare_books(p.get("proj"), (odds or {}).get(p["player_id"], []), market, peso)
            p["odds_casas"] = [] if saved else p["casas"]
            if not saved and p["odds_casas"]:
                a = p["odds_casas"][0]
                saved = {"line": a["linha"], "odd_over": a["odd_over"], "odd_under": a["odd_under"], "source": a["casa"]}
            p["casa"] = saved.get("source") if saved else None
            line = saved["line"] if saved else reference_line(p["l10"])
            modelo = prob_over(p.get("proj"), line, market)
            push = prob_push(p.get("proj"), line, market)
            oo, ou = (saved or {}).get("odd_over"), (saved or {}).get("odd_under")
            p_over = blend(modelo, oo, ou, peso)
            mercado = market_prob(oo, ou)
            p["p_over_modelo"] = round(modelo, 3) if modelo is not None else None
            p["p_over_mercado"] = round(mercado, 3) if mercado is not None else None
            p["linha"] = line
            p["p_push"] = round(push, 3) if push is not None else None
            p["linha_ref"] = saved is None
            p["odd_over"] = saved["odd_over"] if saved else None
            p["odd_under"] = saved["odd_under"] if saved else None
            p["p_over"] = round(p_over, 3) if p_over is not None else None
            p["p_under"] = round(1 - p_over, 3) if p_over is not None else None
            p["ev_over"] = expected_value(p_over, p["odd_over"], push)
            p["ev_under"] = expected_value(p["p_under"], p["odd_under"], push)
            p["proj_vs_linha"] = round(p["proj"] - line, 2) if p.get("proj") is not None and line is not None else None
            hist = p.get("historico") or []
            p["acertos"] = hit_rates(hist, stat, line, p.get("adversario_id")) if line is not None else {}
    return report
