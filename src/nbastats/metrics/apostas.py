"""Registro de apostas: guardar, conferir o resultado e medir o desempenho.

Cada aposta guarda a fotografia do momento (chance calculada, projeção,
valor esperado). Depois do jogo, `settle_bets` confere sozinho:

- over ganha se o real > linha; under ganha se o real < linha;
- real == linha (linha inteira) -> devolvida (push);
- jogo terminado sem o jogador em quadra -> anulada (devolve), se configurado.

O resumo mede acerto, lucro em unidades e ROI, no total e por mercado, por
unidades apostadas e por faixa de chance calculada. É a régua para saber se
o método (e o Protocolo BetânIAG) ganha dinheiro, e não só se acerta a média.
"""

from __future__ import annotations

import re
import sqlite3
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import yaml

from .. import ajustes as _aj
from .linhas import expected_value, load_odds_config, prob_over, prob_push
from .matchup import _COLS, _derive

DEFAULT_BET_CONFIG = Path("config/apostas.yaml")
SIDES = ("over", "under")
STATUSES = ("pendente", "ganha", "perdida", "devolvida", "anulada")


def load_bet_config(path: str | Path = DEFAULT_BET_CONFIG, ajustes: bool = True) -> dict[str, Any]:
    p = Path(path)
    data = (yaml.safe_load(p.read_text(encoding="utf-8")) or {}) if p.exists() else {}
    return _aj.aplicar("apostas", data) if ajustes and p == Path(DEFAULT_BET_CONFIG) else data


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def add_bet(conn: sqlite3.Connection, *, day: str, player_id: int, market: str, side: str,
            line: float, odd: float, units: float, game_id: int | None = None,
            bookmaker: str | None = None, prob: float | None = None, proj: float | None = None, push: float | None = None,
            note: str | None = None, tags: list[str] | None = None, user_id: int | None = None) -> int:
    if side not in SIDES:
        raise ValueError(f"Lado inválido: {side}. Use over ou under.")
    if odd <= 1 or units <= 0:
        raise ValueError("Odd decimal deve ser maior que 1 e unidades maiores que 0.")
    ev = expected_value(prob, odd, push)
    cur = conn.execute(
        "INSERT INTO bets (created_at, date, game_id, player_id, market, side, line, odd, units,"
        " bookmaker, prob, proj, ev, note, tags, user_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (_now(), day, game_id, player_id, market, side, line, odd, units, bookmaker, prob, proj, ev, note,
         _join_tags(tags), user_id))
    conn.commit()
    return cur.lastrowid


def _join_tags(tags: list[str] | None) -> str | None:
    clean = [t.strip().replace(",", " ") for t in tags or [] if t and t.strip()]
    return ",".join(dict.fromkeys(clean)) or None


def split_tags(value: str | None) -> list[str]:
    return [t for t in (value or "").split(",") if t]


def delete_bet(conn: sqlite3.Connection, bet_id: int) -> None:
    conn.execute("DELETE FROM bets WHERE id = ?", (bet_id,))
    conn.commit()


def outcome(side: str, line: float, actual: float | None, played: bool,
            void_if_dnp: bool = True) -> str:
    """Resultado de uma aposta dado o valor real."""
    if not played:
        return "anulada" if void_if_dnp else "perdida"
    if actual == line:
        return "devolvida"
    won = actual > line if side == "over" else actual < line
    return "ganha" if won else "perdida"


def profit(status: str, odd: float, units: float) -> float:
    if status == "ganha":
        return round(units * (odd - 1), 4)
    if status == "perdida":
        return -units
    return 0.0


def _find_game(conn: sqlite3.Connection, bet: sqlite3.Row) -> sqlite3.Row | None:
    """Jogo do jogador naquele dia (pelo game_id, ou pelo time do jogador)."""
    if bet["game_id"]:
        return conn.execute("SELECT * FROM games WHERE id = ?", (bet["game_id"],)).fetchone()
    team = conn.execute("SELECT team_id FROM players WHERE id = ?", (bet["player_id"],)).fetchone()
    if not team:
        return None
    return conn.execute(
        "SELECT * FROM games WHERE date = ? AND (home_team_id = ? OR visitor_team_id = ?)",
        (bet["date"], team["team_id"], team["team_id"])).fetchone()


def _leg_result(conn: sqlite3.Connection, bet: sqlite3.Row, void_if_dnp: bool) -> tuple[str, float | None, int] | None:
    """(status, valor real, jogo) de uma aposta ou perna; None se o jogo não acabou."""
    game = _find_game(conn, bet)
    if game is None:
        return None
    # com o jogo em andamento a carga já traz um parcial: só o status diz que acabou
    finished = conn.execute("SELECT 1 FROM games g JOIN player_game_stats s ON s.game_id = g.id"
                            " WHERE g.id = ? AND g.status LIKE 'Final%' LIMIT 1", (game["id"],)).fetchone()
    if not finished:
        return None  # ainda não aconteceu (ou sem carga)
    cols = ", ".join(f"COALESCE({c}, 0) AS {c}" for c in _COLS)
    row = conn.execute(f"SELECT {cols} FROM player_game_stats WHERE game_id = ? AND player_id = ?",
                       (game["id"], bet["player_id"])).fetchone()
    played = bool(row) and row["minutes"] > 0
    actual = _derive(dict(row))[bet["market"]] if played else None
    return outcome(bet["side"], bet["line"], actual, played, void_if_dnp), actual, game["id"]


def settle_bets(conn: sqlite3.Connection, config: dict[str, Any] | None = None) -> dict[str, int]:
    """Confere as apostas pendentes cujo jogo já terminou (tem estatística) e,
    junto, as múltiplas (``múltipla ganha`` etc. no resultado)."""
    config = config or {}
    void_if_dnp = config.get("anular_se_nao_jogou", True)
    done = defaultdict(int)
    for bet in conn.execute("SELECT * FROM bets WHERE status = 'pendente'").fetchall():
        res = _leg_result(conn, bet, void_if_dnp)
        if res is None:
            continue
        status, actual, game_id = res
        conn.execute("UPDATE bets SET status = ?, actual = ?, profit_units = ?, settled_at = ?,"
                     " game_id = ? WHERE id = ?",
                     (status, actual, profit(status, bet["odd"], bet["units"]), _now(), game_id, bet["id"]))
        done[status] += 1
    conn.commit()
    for k, v in settle_parlays(conn, config).items():
        done[f"múltipla {k}"] += v
    return dict(done)


# ---------- múltiplas ----------

def add_parlay(conn: sqlite3.Connection, *, day: str, legs: list[dict[str, Any]], odd: float, units: float,
               bookmaker: str | None = None, prob: float | None = None, prob_ind: float | None = None,
               note: str | None = None, user_id: int | None = None) -> int:
    """``legs`` = [{player_id, market, side, line, odd?, prob?, game_id?}]."""
    if len(legs) < 2:
        raise ValueError("Uma múltipla precisa de pelo menos 2 pernas.")
    if odd <= 1 or units <= 0:
        raise ValueError("Odd decimal deve ser maior que 1 e unidades maiores que 0.")
    if any(lg["side"] not in SIDES for lg in legs):
        raise ValueError("Lado inválido: use over ou under.")
    ev = None if prob is None else round(prob * odd - 1, 4)
    cur = conn.execute("INSERT INTO parlays (created_at, date, odd, units, bookmaker, prob, prob_ind, ev, note, user_id)"
                       " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                       (_now(), day, odd, units, bookmaker, prob, prob_ind, ev, note, user_id))
    pid = cur.lastrowid
    conn.executemany("INSERT INTO parlay_legs (parlay_id, date, game_id, player_id, market, side, line, odd, prob)"
                     " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     [(pid, day, lg.get("game_id"), lg["player_id"], lg["market"], lg["side"], lg["line"],
                       lg.get("odd"), lg.get("prob")) for lg in legs])
    conn.commit()
    return pid


def delete_parlay(conn: sqlite3.Connection, parlay_id: int) -> None:
    conn.execute("DELETE FROM parlay_legs WHERE parlay_id = ?", (parlay_id,))
    conn.execute("DELETE FROM parlays WHERE id = ?", (parlay_id,))
    conn.commit()


def parlay_outcome(odd: float, legs: list[dict[str, Any]]) -> tuple[str, float | None]:
    """(status, odd final) da múltipla pelas pernas. Uma perdida perde tudo;
    devolvida/anulada sai da conta (odd dividida pela odd dela, se houver);
    todas fora = devolvida; alguma pendente = pendente."""
    st = [lg["status"] for lg in legs]
    if "perdida" in st:
        return "perdida", odd
    if "pendente" in st:
        return "pendente", None
    fora = [lg for lg in legs if lg["status"] in ("devolvida", "anulada")]
    if len(fora) == len(legs):
        return "devolvida", 1.0
    final = odd
    for lg in fora:
        if lg.get("odd") and lg["odd"] > 1:
            final /= lg["odd"]
    return "ganha", round(max(final, 1.0), 3)


def settle_parlays(conn: sqlite3.Connection, config: dict[str, Any] | None = None) -> dict[str, int]:
    config = config or {}
    void_if_dnp = config.get("anular_se_nao_jogou", True)
    done = defaultdict(int)
    for p in conn.execute("SELECT * FROM parlays WHERE status = 'pendente'").fetchall():
        for lg in conn.execute("SELECT * FROM parlay_legs WHERE parlay_id = ? AND status = 'pendente'", (p["id"],)).fetchall():
            res = _leg_result(conn, lg, void_if_dnp)
            if res is not None:
                conn.execute("UPDATE parlay_legs SET status = ?, actual = ?, game_id = ? WHERE id = ?", (*res, lg["id"]))
        legs = [dict(r) for r in conn.execute("SELECT * FROM parlay_legs WHERE parlay_id = ?", (p["id"],))]
        status, final = parlay_outcome(p["odd"], legs)
        if status == "pendente":
            continue
        conn.execute("UPDATE parlays SET status = ?, odd_final = ?, profit_units = ?, settled_at = ? WHERE id = ?",
                     (status, final, profit(status, final or p["odd"], p["units"]), _now(), p["id"]))
        done[status] += 1
    conn.commit()
    return dict(done)


def list_parlays(conn: sqlite3.Connection, user_id: int | None = None, since: str | None = None) -> list[dict[str, Any]]:
    out = [dict(r) for r in conn.execute(
        "SELECT p.*, u.nome AS usuario FROM parlays p LEFT JOIN users u ON u.id = p.user_id"
        " WHERE (:u IS NULL OR p.user_id = :u) AND (:s IS NULL OR p.date >= :s) ORDER BY p.date DESC, p.id DESC",
        {"u": user_id, "s": since})]
    if out:
        marks = ",".join("?" * len(out))
        legs: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for r in conn.execute(f"SELECT l.*, pl.first_name || ' ' || pl.last_name AS jogador FROM parlay_legs l"
                              f" LEFT JOIN players pl ON pl.id = l.player_id WHERE l.parlay_id IN ({marks}) ORDER BY l.id",
                              [p["id"] for p in out]):
            legs[r["parlay_id"]].append(dict(r))
        for p in out:
            p["pernas"] = legs[p["id"]]
    return out


# ---------- CLV (linha de fechamento) ----------

def _book_key(name: str | None) -> str:
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def implied_mean(p_over: float, line: float, market: dict[str, Any]) -> float:
    """Média que a casa está precificando: a que dá ``p_over`` (sem a margem)
    na linha dela, pela mesma distribuição da projeção (sem o encolhimento)."""
    lo, hi = 0.01, max(5 * line + 20, 60.0)
    for _ in range(60):
        mid = (lo + hi) / 2
        if prob_over(mid, line, market) < p_over:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def closing_value(bet: dict[str, Any], rows: list[dict[str, Any]], casas: list[str],
                  market: dict[str, Any], now: datetime, idade_max: timedelta) -> dict[str, Any] | None:
    """Compara a aposta com a última odd da casa antes do jogo. Usa a casa da
    aposta se a PropLine a trouxer; senão a primeira de ``casas``. ``clv_pct``
    é o retorno esperado da aposta pelo preço justo (sem margem) de fechamento:
    positivo = pegou preço melhor que o mercado final. Linha diferente é
    convertida pela distribuição do mercado."""
    # odd velha (a casa tirou a prop ou a carga parou) não serve; antes do jogo, vale a de agora
    validas = {r["book"]: r for r in rows if datetime.fromisoformat(r["updated_at"])
               >= min(now, datetime.fromisoformat(r["starts_at"])) - idade_max}
    ordem = [b for b in validas if _book_key(b) == _book_key(bet.get("bookmaker"))] + \
        [c for c in casas if c in validas]
    if not ordem or not market:
        return None
    r = validas[ordem[0]]
    p_close = (1 / r["odd_over"]) / (1 / r["odd_over"] + 1 / r["odd_under"])
    m = {**market, "encolhimento": 1.0}
    mu = implied_mean(p_close, r["line"], m)
    po = prob_over(mu, bet["line"], m)
    p_side = po if bet["side"] == "over" else 1 - po
    ev = expected_value(p_side, bet["odd"], prob_push(mu, bet["line"], m))
    over = bet["side"] == "over"
    return {"casa": r["book"], "linha": r["line"], "odd": r["odd_over"] if over else r["odd_under"],
            "chance_justa": round(p_side, 3), "clv_pct": round(100 * ev, 1),
            "linha_dif": round((r["line"] - bet["line"]) * (1 if over else -1), 1) + 0.0,
            "fechada": now >= datetime.fromisoformat(r["starts_at"])}


def _attach_clv(conn: sqlite3.Connection, bets: list[dict[str, Any]], now: datetime | None = None) -> None:
    if not bets:
        return
    from .projecao import load_projection_params
    cfg, mercados = load_odds_config(), load_projection_params().get("mercados") or {}
    casas, idade = list(cfg.get("casas") or []), timedelta(minutes=cfg.get("idade_max_min", 90))
    now = now or datetime.now(timezone.utc)
    rows: dict[tuple, list[dict[str, Any]]] = defaultdict(list)
    for r in conn.execute("SELECT * FROM odds WHERE date >= ?", (min(b["date"] for b in bets),)):
        rows[(r["date"], r["player_id"], r["market"])].append(dict(r))
    for b in bets:
        k = (b["date"], b["player_id"], b["market"])
        b["clv"] = closing_value(b, rows[k], casas, mercados.get(b["market"]) or {}, now, idade) if k in rows else None


def list_bets(conn: sqlite3.Connection, status: str | None = None,
              since: str | None = None, user_id: int | None = None) -> list[dict[str, Any]]:
    """``user_id``: só as apostas dessa pessoa (None = todas)."""
    sql = """
        SELECT b.*, p.first_name || ' ' || p.last_name AS jogador,
               h.abbreviation AS casa_time, v.abbreviation AS fora_time, u.nome AS usuario
        FROM bets b
        LEFT JOIN users u ON u.id = b.user_id
        LEFT JOIN players p ON p.id = b.player_id
        LEFT JOIN games g ON g.id = b.game_id
        LEFT JOIN teams h ON h.id = g.home_team_id
        LEFT JOIN teams v ON v.id = g.visitor_team_id
        WHERE (:status IS NULL OR b.status = :status) AND (:since IS NULL OR b.date >= :since)
          AND (:uid IS NULL OR b.user_id = :uid)
        ORDER BY b.date DESC, b.id DESC
    """
    out = [dict(r) | {"etiquetas": split_tags(r["tags"])}
           for r in conn.execute(sql, {"status": status, "since": since, "uid": user_id})]
    _attach_clv(conn, out)
    return out


def _summary(bets: list[dict[str, Any]]) -> dict[str, Any]:
    settled = [b for b in bets if b["status"] in ("ganha", "perdida", "devolvida")]
    decided = [b for b in settled if b["status"] != "devolvida"]
    staked = sum(b["units"] for b in settled)
    prof = sum(b["profit_units"] or 0 for b in settled)
    wins = sum(1 for b in decided if b["status"] == "ganha")
    with_prob = [b for b in decided if b["prob"] is not None]
    clv = [b["clv"]["clv_pct"] for b in bets if (b.get("clv") or {}).get("fechada") and b["status"] != "anulada"]
    return {
        "apostas": len(bets),
        "pendentes": sum(1 for b in bets if b["status"] == "pendente"),
        "conferidas": len(settled),
        "ganhas": wins,
        "acerto_pct": round(100 * wins / len(decided), 1) if decided else None,
        # chance média calculada nas apostas decididas: compara com o acerto real
        "chance_media_pct": round(100 * sum(b["prob"] for b in with_prob) / len(with_prob), 1)
        if with_prob else None,
        "unidades_apostadas": round(staked, 2),
        "lucro_unidades": round(prof, 2),
        "roi_pct": round(100 * prof / staked, 1) if staked else None,
        # contra a odd de fechamento: o melhor sinal antes de haver amostra de resultados
        "clv_n": len(clv),
        "clv_medio_pct": round(sum(clv) / len(clv), 1) if clv else None,
        "clv_positivo_pct": round(100 * sum(1 for c in clv if c > 0) / len(clv)) if clv else None,
    }


def _band(prob: float | None) -> str:
    if prob is None:
        return "sem chance"
    for lo, hi in ((0, .5), (.5, .55), (.55, .6), (.6, .65), (.65, 1.01)):
        if lo <= prob < hi:
            return f"{int(lo * 100)}–{min(int(hi * 100), 100)}%"
    return "sem chance"


def performance(conn: sqlite3.Connection, since: str | None = None, user_id: int | None = None) -> dict[str, Any]:
    """Resumo geral e por mercado, por unidades, por faixa de chance, por lado e
    por etiqueta (uma aposta com duas etiquetas conta nas duas), mais a curva
    de lucro acumulado (unidades) por dia."""
    bets = list_bets(conn, since=since, user_id=user_id)
    groups: dict[str, dict[str, list]] = {"mercado": defaultdict(list), "unidades": defaultdict(list),
                                           "faixa_chance": defaultdict(list), "lado": defaultdict(list),
                                           "etiqueta": defaultdict(list)}
    for b in bets:
        for t in b["etiquetas"] or ["sem etiqueta"]:
            groups["etiqueta"][t].append(b)
        groups["mercado"][b["market"]].append(b)
        groups["unidades"][f"{b['units']:g} u"].append(b)
        groups["faixa_chance"][_band(b["prob"])].append(b)
        groups["lado"][b["side"]].append(b)
    curve, total = [], 0.0
    by_day: dict[str, float] = defaultdict(float)
    for b in bets:
        if b["profit_units"] is not None and b["status"] != "pendente":
            by_day[b["date"]] += b["profit_units"]
    for day in sorted(by_day):
        total += by_day[day]
        curve.append({"data": day, "lucro_acumulado": round(total, 2)})
    return {
        "geral": _summary(bets),
        **{k: {name: _summary(v) for name, v in sorted(g.items())} for k, g in groups.items()},
        "curva": curve,
        "multiplas": _summary(list_parlays(conn, user_id, since)),  # à parte: risco e acerto são outros
    }


# ---------- jogo responsável ----------

def limits(conn: sqlite3.Connection, day: str, config: dict[str, Any] | None = None,
           user_id: int | None = None, extra_units: float = 0.0) -> dict[str, Any]:
    """Unidades no dia e na semana (dia e os 6 anteriores) contra os limites e a
    sequência atual de derrotas. ``extra_units`` simula uma aposta nova."""
    from datetime import date as _date
    from datetime import timedelta
    cfg = ((config if config is not None else load_bet_config()).get("jogo_responsavel") or {})
    d = _date.fromisoformat(day)
    week0 = (d - timedelta(days=6)).isoformat()
    bets = list_bets(conn, user_id=user_id, since=week0)
    bets = [b for b in bets if b["date"] <= day and b["status"] != "anulada"]
    ps = [p for p in list_parlays(conn, user_id, week0) if p["date"] <= day and p["status"] != "anulada"]
    dia = sum(b["units"] for b in [*bets, *ps] if b["date"] == day) + extra_units
    semana = sum(b["units"] for b in [*bets, *ps]) + extra_units
    streak = 0
    for b in sorted((b for b in list_bets(conn, user_id=user_id) if b["status"] in ("ganha", "perdida")),
                    key=lambda b: (b["settled_at"] or "", b["id"]), reverse=True):
        if b["status"] != "perdida":
            break
        streak += 1
    avisos = []
    lim_d, lim_s, lim_seq = cfg.get("limite_unidades_dia"), cfg.get("limite_unidades_semana"), cfg.get("aviso_sequencia_perdas")
    if lim_d and dia > lim_d:
        avisos.append(f"Passa do limite do dia: {dia:g} de {lim_d:g} unidades.")
    if lim_s and semana > lim_s:
        avisos.append(f"Passa do limite da semana: {semana:g} de {lim_s:g} unidades.")
    if lim_seq and streak >= lim_seq:
        avisos.append(f"{streak} derrotas seguidas. Vale uma pausa antes da próxima.")
    return {"dia": {"unidades": round(dia, 2), "limite": lim_d}, "semana": {"unidades": round(semana, 2), "limite": lim_s},
            "sequencia_perdas": streak, "limite_sequencia": lim_seq, "avisos": avisos}
