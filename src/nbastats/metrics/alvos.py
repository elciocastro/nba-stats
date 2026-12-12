"""Alvos (watchlist): "me avise quando..." para um jogador e mercado.

Três tipos, sempre olhando todas as casas do dia (``casas`` do relatório):

- **odd**: a odd do lado escolhido chega a ``valor`` ou mais (ex.: over a 2,00);
- **linha**: a linha fica boa para o lado: over com linha ``valor`` ou menos,
  under com linha ``valor`` ou mais (ex.: pontos do Brunson a 24,5);
- **ev**: o valor esperado do site no lado chega a ``valor`` (0,05 = +5%).

Dispara uma vez: o alvo fica inativo, com a mensagem guardada, e o aviso vai
para a conversa de aviso do Telegram. Sem linha das casas hoje, espera.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Any

KINDS = ("odd", "linha", "ev")
CASAS = {"draftkings": "DraftKings", "fanduel": "FanDuel", "betmgm": "BetMGM", "pinnacle": "Pinnacle", "manual": "digitada"}
SIDES = ("over", "under")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def add_watch(conn: sqlite3.Connection, *, player_id: int, market: str, side: str, kind: str, value: float,
              user_id: int | None = None) -> int:
    if side not in SIDES or kind not in KINDS:
        raise ValueError("Lado deve ser over/under e tipo odd, linha ou ev.")
    if kind == "odd" and value <= 1:
        raise ValueError("Odd decimal deve ser maior que 1.")
    if kind == "linha" and value < 0:
        raise ValueError("Linha inválida.")
    cur = conn.execute("INSERT INTO watch (created_at, user_id, player_id, market, side, kind, value) VALUES"
                       " (?, ?, ?, ?, ?, ?, ?)", (_now(), user_id, player_id, market, side, kind, value))
    conn.commit()
    return cur.lastrowid


def delete_watch(conn: sqlite3.Connection, watch_id: int, user_id: int | None = None) -> None:
    conn.execute("DELETE FROM watch WHERE id = ? AND (? IS NULL OR user_id = ?)", (watch_id, user_id, user_id))
    conn.commit()


def list_watches(conn: sqlite3.Connection, user_id: int | None = None, active: bool | None = None,
                 player_id: int | None = None) -> list[dict[str, Any]]:
    return [dict(r) for r in conn.execute(
        "SELECT w.*, p.first_name || ' ' || p.last_name AS jogador FROM watch w LEFT JOIN players p ON p.id = w.player_id"
        " WHERE (:u IS NULL OR w.user_id = :u) AND (:a IS NULL OR w.active = :a) AND (:p IS NULL OR w.player_id = :p)"
        " ORDER BY w.active DESC, w.id DESC", {"u": user_id, "a": None if active is None else int(active), "p": player_id})]


def _valor(c: dict[str, Any], side: str, kind: str) -> float | None:
    return {"odd": c.get(f"odd_{side}"), "linha": c.get("linha"), "ev": c.get(f"ev_{side}")}[kind]


def best_now(w: dict[str, Any], row: dict[str, Any] | None) -> dict[str, Any] | None:
    """A melhor casa agora para o alvo (maior odd ou EV; linha mais baixa no
    over, mais alta no under). None sem linha das casas."""
    casas = [c for c in (row or {}).get("casas") or [] if _valor(c, w["side"], w["kind"]) is not None]
    if not casas:
        return None
    menor = w["kind"] == "linha" and w["side"] == "over"
    c = (min if menor else max)(casas, key=lambda c: _valor(c, w["side"], w["kind"]))
    return {"casa": c["casa"], "linha": c["linha"], "odd": c.get(f"odd_{w['side']}"), "ev": c.get(f"ev_{w['side']}"),
            "chance": c.get(f"p_{w['side']}"), "valor": _valor(c, w["side"], w["kind"])}


def hit(w: dict[str, Any], agora: dict[str, Any] | None) -> bool:
    if agora is None:
        return False
    v = agora["valor"]
    if w["kind"] == "linha" and w["side"] == "over":
        return v <= w["value"]
    return v >= w["value"]


def describe(w: dict[str, Any]) -> str:
    """"over 2,00 ou mais" / "linha 24,5 ou menos" / "valor esperado +5% ou mais"."""
    v = f"{w['value']:g}".replace(".", ",")
    if w["kind"] == "odd":
        return f"odd do {w['side']} {v} ou mais"
    if w["kind"] == "linha":
        return f"linha {v} ou {'menos' if w['side'] == 'over' else 'mais'} para o {w['side']}"
    return f"valor esperado do {w['side']} {100 * w['value']:+.0f}% ou mais"


def message(w: dict[str, Any], agora: dict[str, Any], row: dict[str, Any] | None, nomes: dict[str, str]) -> str:
    ev = f" · valor {100 * agora['ev']:+.1f}%" if agora.get("ev") is not None else ""
    chance = agora.get("chance")  # na linha dessa casa, não na linha principal
    ch = f" · chance {round(100 * chance)}%" if chance is not None else ""
    jogo = f" ({row['time']} x {row['adversario']})" if row and row.get("time") else ""
    return (f"🎯 Alvo atingido: {w['jogador']}{jogo} {w['side']} {agora['linha']:g} {nomes.get(w['market'], w['market'])}"
            f" @ {agora['odd']:.2f} na {CASAS.get(agora['casa'], agora['casa'])}{ev}{ch}\n   (você pediu: {describe(w)})")


def check(conn: sqlite3.Connection, reports: dict[str, list[dict[str, Any]]], user_id: int | None = None) -> list[dict[str, Any]]:
    """Alvos ativos que bateram hoje: ``[{alvo, agora, texto}]``. Não marca nada."""
    from .tendencias import NOMES
    rows = {(m, p["player_id"]): p for m, rep in reports.items() for g in rep for p in g["jogadores"]}
    out = []
    for w in list_watches(conn, user_id, active=True):
        row = rows.get((w["market"], w["player_id"]))
        agora = best_now(w, row)
        if hit(w, agora):
            out.append({"alvo": w, "agora": agora, "texto": message(w, agora, row, NOMES)})
    return out


def mark_triggered(conn: sqlite3.Connection, hits: list[dict[str, Any]]) -> None:
    conn.executemany("UPDATE watch SET active = 0, triggered_at = ?, triggered_msg = ? WHERE id = ?",
                     [(_now(), h["texto"], h["alvo"]["id"]) for h in hits])
    conn.commit()


def watch_round(conn: sqlite3.Connection, cfg: dict[str, Any], reports: dict[str, list[dict[str, Any]]], send) -> int:
    """Uma rodada (o site chama a cada poucos minutos): avisa e desliga os que bateram."""
    if not cfg.get("alvos", True):
        return 0
    hits = check(conn, reports)
    if hits:
        send("\n\n".join(h["texto"] for h in hits))
        mark_triggered(conn, hits)
    return len(hits)


def with_status(conn: sqlite3.Connection, watches: list[dict[str, Any]],
                reports: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """Cada alvo com a melhor casa de agora (para a tela mostrar quanto falta)."""
    rows = {(m, p["player_id"]): p for m, rep in reports.items() for g in rep for p in g["jogadores"]}
    out = []
    for w in watches:
        agora = best_now(w, rows.get((w["market"], w["player_id"]))) if w["active"] else None
        out.append({**w, "descricao": describe(w), "agora": agora})
    return out
