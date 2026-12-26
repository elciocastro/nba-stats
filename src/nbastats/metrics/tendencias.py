"""Tendências do dia em frases: o que se repete contra a linha da casa.

Para cada jogador com linha da casa (a linha de referência é o L10
arredondado, então a taxa dela é ~50% por construção e fica de fora), olha as
janelas que o relatório do dia já traz e o histórico de jogos:

- últimos 10 e 20 jogos, e 5 de 5 nos últimos 5;
- contra o adversário de hoje (H2H, todas as temporadas);
- na temporada; em casa ou fora (o lado de hoje);
- sem descanso (2º jogo seguido), se hoje for assim.

Vira frase o que passa de ``minimo_pct`` (ou fica abaixo de 100 − isso) com
amostra mínima. A força é o limite inferior de Wilson da taxa, para que 9 de
10 pese mais que 3 de 3. Por jogador e mercado sai uma frase principal (a
mais forte) e as outras do mesmo lado como reforço. Critérios em
``config/tendencias.yaml``.
"""

from __future__ import annotations

import math
from datetime import date
from pathlib import Path
from typing import Any

import yaml

DEFAULT_CONFIG = Path("config/tendencias.yaml")
DEFAULTS: dict[str, Any] = {
    "minimo_pct": 80,          # 80% ou mais de over (ou 20% ou menos: under)
    "min_jogos": {"L10": 8, "L20": 16, "H2H": 3, "temporada": 15, "local": 8, "b2b": 4},
    "minimo_pct_temporada": 75,
    "max_frases": 60,
    # peso na força por tipo de frase (backtest 04-10/12: casa/fora e L10 se
    # pagaram, o "5 de 5" e o H2H sozinho não)
    "pesos": {"L5": 0.95, "L10": 1.0, "L20": 1.0, "H2H": 1.0, "temporada": 1.0, "local": 1.0, "b2b": 1.0},
    "h2h_sozinho": True,       # False: H2H só vira frase com outro sinal do mesmo lado
}
NOMES = {"pts": "pontos", "reb": "rebotes", "ast": "assistências", "pra": "PRA", "pr": "pontos + rebotes",
         "pa": "pontos + assistências", "ra": "rebotes + assistências", "fg3m": "bolas de 3", "fg3a": "tentativas de 3",
         "fg2m": "cestas de 2", "fg2a": "tentativas de 2", "ftm": "lances livres", "fta": "tentativas de lance livre",
         "stl": "roubos", "blk": "tocos", "turnover": "erros"}


def load_config(path: str | Path = DEFAULT_CONFIG) -> dict[str, Any]:
    p = Path(path)
    data = (yaml.safe_load(p.read_text(encoding="utf-8")) or {}) if p.exists() else {}
    pesos = {**DEFAULTS["pesos"], **(data.get("pesos") or {})}
    if "peso_l5" in data and "L5" not in (data.get("pesos") or {}):
        pesos["L5"] = data["peso_l5"]  # nome antigo
    return {**DEFAULTS, **data, "pesos": pesos,
            "min_jogos": {**DEFAULTS["min_jogos"], **(data.get("min_jogos") or {})}}


def wilson(k: int, n: int, z: float = 1.28) -> float:
    """Limite inferior da taxa k/n (80% de confiança)."""
    if n <= 0:
        return 0.0
    p = k / n
    centro = p + z * z / (2 * n)
    margem = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (centro - margem) / (1 + z * z / n)


def _num(x: float) -> str:
    return f"{x:g}"


def _fato(tipo: str, over: int, jogos: int, cfg: dict[str, Any], minimo: float | None = None) -> dict[str, Any] | None:
    """Fato com o lado (over/under), ``k`` de ``n`` a favor e a força; None se fraco."""
    if jogos < cfg["min_jogos"].get(tipo, 1):
        return None
    pct = 100 * over / jogos
    lim = minimo if minimo is not None else cfg["minimo_pct"]
    if pct >= lim:
        return {"tipo": tipo, "lado": "over", "k": over, "n": jogos, "forca": wilson(over, jogos)}
    if pct <= 100 - lim:
        return {"tipo": tipo, "lado": "under", "k": jogos - over, "n": jogos, "forca": wilson(jogos - over, jogos)}
    return None


def _decididos(j: dict[str, Any] | None) -> tuple[int, int]:
    """(over, jogos sem empate) de uma janela do relatório."""
    if not j:
        return 0, 0
    return j.get("over") or 0, (j.get("jogos") or 0) - (j.get("empates") or 0)


def _contar(jogos: list[dict[str, Any]], stat: str, linha: float) -> tuple[int, int]:
    over = sum(1 for g in jogos if (g.get(stat) or 0) > linha)
    return over, sum(1 for g in jogos if (g.get(stat) or 0) != linha)


def player_facts(p: dict[str, Any], stat: str, day: str, em_casa: bool | None, cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """Fatos fortes de um jogador (linha do relatório do dia)."""
    linha, jan = p.get("linha"), p.get("janelas") or {}
    if linha is None:
        return []
    fatos = []
    l5 = _decididos(jan.get("L5"))
    if l5[1] == 5 and l5[0] in (0, 5):
        f5 = _fato("L5", *l5, {**cfg, "min_jogos": {"L5": 5}}, minimo=100)
        fatos.append(f5)
    for tipo in ("L10", "L20", "H2H"):
        fatos.append(_fato(tipo, *_decididos(jan.get(tipo)), cfg))
    temp = next((v for k, v in jan.items() if "/" in k), None)  # a primeira "26/27" é a temporada atual
    fatos.append(_fato("temporada", *_decididos(temp), cfg, minimo=cfg["minimo_pct_temporada"]))
    hist = [g for g in p.get("historico_total") or [] if g.get("season") == p.get("temporada_atual")]
    if em_casa is not None:
        fatos.append(_fato("local", *_contar([g for g in hist if bool(g.get("em_casa")) == em_casa], stat, linha), cfg))
    todos = p.get("historico_total") or []
    if todos and todos[0].get("date"):
        descanso = (date.fromisoformat(day) - date.fromisoformat(str(todos[0]["date"])[:10])).days
        if descanso == 1:
            # "descanso" no histórico = dias entre os jogos menos 1: 0 é o 2º jogo seguido
            fatos.append(_fato("b2b", *_contar([g for g in todos if g.get("descanso") == 0], stat, linha), cfg))
    fatos = [f for f in fatos if f]
    pesos = cfg.get("pesos") or DEFAULTS["pesos"]
    for f in fatos:
        f["forca"] *= pesos.get(f["tipo"], 1.0)
    return fatos


def _texto(f: dict[str, Any], nome: str, linha: float, stat: str, adv: str, em_casa: bool | None) -> str:
    verbo = "passou de" if f["lado"] == "over" else "ficou abaixo de"
    alvo = f"{_num(linha)} {NOMES.get(stat, stat)}"
    k, n = f["k"], f["n"]
    if f["tipo"] in ("L5", "L10", "L20"):
        return f"{nome} {verbo} {alvo} em {k} dos últimos {n} jogos"
    if f["tipo"] == "H2H":
        return f"{nome} {verbo} {alvo} em {k} de {n} jogos contra o {adv}"
    if f["tipo"] == "temporada":
        return f"{nome} {verbo} {alvo} em {k} de {n} jogos na temporada"
    if f["tipo"] == "local":
        return f"{nome} {verbo} {alvo} em {k} de {n} jogos {'em casa' if em_casa else 'fora de casa'} na temporada"
    return f"Sem descanso (2º jogo seguido), {nome} {verbo} {alvo} em {k} de {n} jogos"


def _dado(f: dict[str, Any]) -> dict[str, Any]:
    return {"tipo": f["tipo"], "k": f["k"], "n": f["n"]}


def _reforco(f: dict[str, Any], adv: str, em_casa: bool | None) -> str:
    k, n = f["k"], f["n"]
    return {"L5": f"{k} de {n} nos últimos 5", "L10": f"{k} de {n} nos últimos 10", "L20": f"{k} de {n} nos últimos 20",
            "H2H": f"{k} de {n} contra o {adv}", "temporada": f"{k} de {n} na temporada",
            "local": f"{k} de {n} {'em casa' if em_casa else 'fora'}", "b2b": f"{k} de {n} sem descanso"}[f["tipo"]]


def day_trends(reports: dict[str, list[dict[str, Any]]], day: str, cfg: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Frases do dia, da mais forte para a mais fraca. ``reports`` = {mercado:
    ``painel.day_report``}."""
    cfg = cfg or load_config()
    out = []
    for stat, report in reports.items():
        for g in report:
            jogo = g.get("jogo") or {}
            for p in g["jogadores"]:
                if p.get("linha") is None or p.get("linha_ref"):
                    continue
                em_casa = None if not jogo else p.get("time") == jogo.get("home")
                fatos = player_facts(p, stat, day, em_casa, cfg)
                if not fatos:
                    continue
                fatos.sort(key=lambda f: f["forca"], reverse=True)
                top = fatos[0]
                lado = top["lado"]
                if not cfg.get("h2h_sozinho", True) and top["tipo"] == "H2H" and \
                        not any(f["lado"] == lado for f in fatos[1:]):
                    continue  # H2H sozinho (às vezes de outras temporadas) não se pagou
                extras = [_reforco(f, p["adversario"], em_casa) for f in fatos[1:] if f["lado"] == lado]
                contra = [_reforco(f, p["adversario"], em_casa) for f in fatos[1:] if f["lado"] != lado]
                chance = p.get("p_over") if lado == "over" else p.get("p_under")
                out.append({
                    "player_id": p["player_id"], "jogador": p["jogador"], "time": p["time"], "adversario": p["adversario"],
                    "game_id": p.get("game_id"), "mercado": stat, "linha": p["linha"], "casa": p.get("casa"), "lado": lado,
                    "odd": p.get(f"odd_{lado}"), "odd_over": p.get("odd_over"), "odd_under": p.get("odd_under"),
                    "ev": p.get(f"ev_{lado}"), "chance": chance, "concorda": chance is not None and chance >= 0.5,
                    "lesao": p.get("lesao"), "tipo": top["tipo"], "forca": round(top["forca"] + 0.02 * len(extras), 3),
                    "frase": _texto(top, p["jogador"], p["linha"], stat, p["adversario"], em_casa),
                    "reforcos": extras, "contra": contra,
                    # os mesmos fatos em dados, para a tela montar a frase no idioma escolhido
                    "em_casa": em_casa, "fato": _dado(top),
                    "reforcos_d": [_dado(f) for f in fatos[1:] if f["lado"] == lado],
                    "contra_d": [_dado(f) for f in fatos[1:] if f["lado"] != lado]})
    out.sort(key=lambda r: r["forca"], reverse=True)
    return out[: cfg["max_frases"]]
