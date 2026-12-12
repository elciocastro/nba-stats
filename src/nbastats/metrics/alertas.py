"""Textos dos alertas e do resumo do dia (o envio fica em ``nbastats.notificar``).

- **alertas**: mudança no injury report de jogador favorito (ou do time
  favorito) e linha da casa com valor esperado alto; cada alerta sai uma vez
  (tabela ``alerts_sent``);
- **resumo do dia**: jogos, principais desfalques, melhores oportunidades e
  o aviso de carga, numa mensagem só.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from .. import ajustes as _aj

DEFAULT_ALERT_CONFIG = Path("config/alertas.yaml")
MK = {"pts": "pontos", "reb": "rebotes", "ast": "assistências", "pra": "PRA", "fg3m": "bolas de 3"}


def load_alert_config(path: str | Path = DEFAULT_ALERT_CONFIG, ajustes: bool = True) -> dict[str, Any]:
    p = Path(path)
    data = (yaml.safe_load(p.read_text(encoding="utf-8")) or {}) if p.exists() else {}
    return _aj.aplicar("alertas", data) if ajustes and p == Path(DEFAULT_ALERT_CONFIG) else data


def _fav_ids(favs: dict[str, list[dict[str, Any]]]) -> tuple[set[int], set[int]]:
    return ({f["entity_id"] for f in favs.get("jogador", [])}, {f["entity_id"] for f in favs.get("time", [])})


def injury_alerts(changes: list[dict[str, Any]], favs: dict[str, list[dict[str, Any]]],
                  team_ids: dict[str, int], cfg: dict[str, Any], day: str) -> list[tuple[str, str]]:
    """(chave, texto) para mudanças de status relevantes."""
    players, teams = _fav_ids(favs)
    so_fav = cfg.get("so_favoritos", True)
    status = set(cfg.get("status_alerta") or ["Out", "Doubtful", "Questionable"])
    out = []
    for c in changes:
        fav = c.get("player_id") in players or team_ids.get(c.get("time") or "") in teams
        if so_fav and not fav:
            continue
        if c["tipo"] == "saiu" or (c.get("agora") is None):
            texto = f"✅ {c['jogador']} ({c.get('time') or '?'}) saiu do injury report (antes: {c.get('antes')})."
        elif c.get("agora") in status or c["tipo"] in ("melhorou", "piorou"):
            antes = f" (antes: {c['antes']})" if c.get("antes") else ""
            texto = f"🩹 {c['jogador']} ({c.get('time') or '?'}): {c['agora']}{antes}."
            if c.get("motivo"):
                texto += f" {c['motivo']}"
        else:
            continue
        out.append((f"lesao:{day}:{c['jogador']}:{c.get('agora')}", texto))
    return out


def value_alerts(opps: list[dict[str, Any]], favs: dict[str, list[dict[str, Any]]], cfg: dict[str, Any],
                 day: str) -> list[tuple[str, str]]:
    """Linhas da casa com valor esperado acima do mínimo (oportunidades com odd)."""
    players, _ = _fav_ids(favs)
    ev_min = cfg.get("ev_minimo", 0.05)
    out = []
    for o in opps:
        if o.get("ev") is None or o["ev"] < ev_min or o.get("linha_ref"):
            continue
        if cfg.get("so_favoritos", True) and o["player_id"] not in players:
            continue
        lado = "over" if o["lado"] == "over" else "under"
        out.append((f"valor:{day}:{o['player_id']}:{o['mercado']}:{o['linha']}:{lado}",
                    f"💰 {o['jogador']} ({o['time']} x {o['adversario']}): {lado} {o['linha']} "
                    f"{MK.get(o['mercado'], o['mercado'])} · chance {round(100 * o['chance'])}% · "
                    f"valor esperado {100 * o['ev']:+.1f}% · projeção {o['proj']:.1f}"))
    return out


def live_alerts(live: dict[str, list[dict[str, Any]]], favs: dict[str, list[dict[str, Any]]], cfg: dict[str, Any],
                day: str) -> list[tuple[str, str]]:
    """Durante o jogo: favorito a caminho de bater a linha (chance alta) e quem já bateu.

    ``live`` = {mercado: saída de ``aovivo.live_report``}."""
    if not cfg.get("ao_vivo", True):
        return []
    players, _ = _fav_ids(favs)
    chance_min = cfg.get("ao_vivo_chance_min", 0.7)
    out = []
    for stat, games in live.items():
        for g in games:
            if g.get("status") != 2:  # só jogo em andamento
                continue
            placar = f"{g['fora']} {g['placar_fora']} x {g['placar_casa']} {g['casa']}"
            for p in g["jogadores"]:
                if (cfg.get("so_favoritos", True) and p["player_id"] not in players) or p.get("alvo") is None:
                    continue
                linha = f"{p['alvo']}{' (ref.)' if p.get('linha_ref') else ''} {MK.get(stat, stat)}"
                if p["status"] == "bateu":
                    out.append((f"vivo:{day}:{p['player_id']}:{stat}:bateu",
                                f"✅ {p['jogador']} bateu {linha}: {p['atual']:g} ({placar})"))
                elif p["status"] == "a caminho" and (p.get("chance") or 0) >= chance_min:
                    out.append((f"vivo:{day}:{p['player_id']}:{stat}:caminho",
                                f"🔥 {p['jogador']} a caminho de {linha}: {p['atual']:g} com {p['minutos']:.0f} min, "
                                f"projeção {p['final']:.1f}, chance {round(100 * p['chance'])}% ({placar})"))
    return out


_RESULTADO = {"ganhou": "✅ Ganhou", "perdeu": "❌ Perdeu", "devolvida": "↩️ Devolvida", "anulada": "↩️ Anulada (não jogou)"}


def bet_alerts(rows: list[dict[str, Any]]) -> list[tuple[str, str]]:
    """Aposta registrada que já se decidiu (``aovivo.bets_live``): over que
    passou da linha ou under que estourou, na hora; o resto no fim do jogo.
    Uma mensagem por aposta."""
    out = []
    for r in rows:
        if r["estado"] not in _RESULTADO:
            continue
        lado = "over" if r["lado"] == "over" else "under"
        quando = "" if r["jogo_status"] == 3 else f", {_relogio(r)}"
        out.append((f"aposta:{r['id']}",
                    f"{_RESULTADO[r['estado']]}: {r['jogador']} {lado} {r['linha']:g} {MK.get(r['mercado'], r['mercado'])}"
                    f" @ {r['odd']:.2f} ({r['unidades']:g}u) · fez {r['atual']:g}{quando} · {r['placar']}"))
    return out


def _relogio(r: dict[str, Any]) -> str:
    per, seg = r.get("periodo") or 0, r.get("relogio_seg") or 0
    nome = f"{per}º quarto" if per <= 4 else f"prorrogação {per - 4}"
    return f"{nome}, {int(seg // 60)}:{int(seg % 60):02d}"


def bets_round(conn: sqlite3.Connection, cfg: dict[str, Any], rows: list[dict[str, Any]], send) -> int:
    """Avisa as apostas que se decidiram (``apostas_ao_vivo`` na configuração).
    Vale com os alertas do grupo desligados: vai para a conversa de aviso."""
    if not cfg.get("apostas_ao_vivo", True):
        return 0
    novos = pending(conn, bet_alerts(rows))
    if novos:
        send("\n\n".join(t for _, t in novos))
        mark_sent(conn, [k for k, _ in novos])
    return len(novos)


def pending(conn: sqlite3.Connection, alerts: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Só os que ainda não foram enviados."""
    sent = {r[0] for r in conn.execute("SELECT key FROM alerts_sent")}
    seen, out = set(), []
    for k, t in alerts:
        if k not in sent and k not in seen:
            seen.add(k)
            out.append((k, t))
    return out


def mark_sent(conn: sqlite3.Connection, keys: list[str]) -> None:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    conn.executemany("INSERT OR IGNORE INTO alerts_sent (key, sent_at) VALUES (?, ?)", [(k, now) for k in keys])
    conn.commit()


def daily_summary(day: str, cards: list[dict[str, Any]], opps: dict[str, list[dict[str, Any]]],
                  alerta_carga: str | None, top: int = 5, tendencias: list[dict[str, Any]] | None = None) -> str:
    """Mensagem única com o dia: jogos, desfalques, oportunidades."""
    d = f"{day[8:10]}/{day[5:7]}"
    if not cards:
        return f"🏀 NBA {d}: sem jogos hoje."
    lines = [f"🏀 NBA {d}: {len(cards)} jogos", ""]
    for c in cards:
        fav = f" · favorito {c['favorito']} por {c['margem']:.0f}" if c.get("favorito") and c.get("margem") is not None else ""
        lines.append(f"• {c['fora']} @ {c['casa']} {c.get('status') or ''}{fav}")
        desf = [n for side in ("fora", "casa") for n in ((c.get("desfalques") or {}).get(side) or [])]
        if desf:
            lines.append(f"   desfalques: {', '.join(desf[:4])}{'…' if len(desf) > 4 else ''}")
    best = (opps.get("com_odd") or []) + (opps.get("sem_odd") or [])
    if best:
        lines += ["", "Melhores chances:"]
        for o in best[:top]:
            ev = f" · valor {100 * o['ev']:+.1f}%" if o.get("ev") is not None else ""
            ref = " (linha ref.)" if o.get("linha_ref") else ""
            lines.append(f"• {o['jogador']} {o['lado']} {o['linha']}{ref} {MK.get(o['mercado'], o['mercado'])}: "
                         f"{round(100 * o['chance'])}%{ev}")
    if tendencias:
        lines += ["", "Tendências do dia:"]
        for t in tendencias:
            odd = f" (odd {t['odd']:.2f})" if t.get("odd") else ""
            lines.append(f"• {t['frase']}{odd}")
    if alerta_carga:
        lines += ["", f"⚠ {alerta_carga}"]
    return "\n".join(lines)


# ---------- montar e enviar (CLI e o site na VPS) ----------

def _reports(conn: sqlite3.Connection, day: str) -> dict[str, list[dict[str, Any]]]:
    from ..ingest import last_refresh
    from . import destaques as dq
    from .painel import day_reports
    return day_reports(conn, day, dq.HOME_MARKETS, last_refresh(conn), None)


def compose_summary(conn: sqlite3.Connection, day: str, cfg: dict[str, Any]) -> str:
    from . import destaques as dq
    from . import tendencias as td
    from .linhas import markets_with_lines
    from .sistema import status_carga
    reports = _reports(conn, day)
    n = cfg.get("resumo_tendencias", 3)
    frases = []
    if n:
        com_linha = [m for m in markets_with_lines(conn, day) if m in td.NOMES]
        frases = td.day_trends(_all_reports(conn, day, com_linha), day)[:n]
    return daily_summary(day, dq.game_cards(reports, None), dq.opportunities(reports, None),
                         status_carga(conn)["alerta"], cfg.get("resumo_top", 5), frases)


def _all_reports(conn: sqlite3.Connection, day: str, mercados: list[str]) -> dict[str, list[dict[str, Any]]]:
    from ..ingest import last_refresh
    from .painel import day_reports
    return day_reports(conn, day, mercados, last_refresh(conn), None) if mercados else {}


def compose_alerts(conn: sqlite3.Connection, day: str, cfg: dict[str, Any],
                   live_games=None) -> list[tuple[str, str]]:
    """Alertas ainda não enviados: lesão e linha com valor dos favoritos (de
    todos: o grupo é um só) e, com jogo em andamento, quem vai bater a linha."""
    from . import destaques as dq
    from . import favoritos as fv
    from . import noticias as nt
    reports = _reports(conn, day)
    opps = dq.opportunities(reports, None)
    favs = fv.list_favorites(conn, todos=True)
    team_ids = {r["abbreviation"]: r["id"] for r in conn.execute("SELECT id, abbreviation FROM teams")}
    alerts = injury_alerts(nt.changes(conn, day)["mudancas"], favs, team_ids, cfg, day)
    alerts += value_alerts(opps["com_odd"], favs, cfg, day)
    try:  # placar ao vivo do CDN da NBA; fora do ar, segue com os outros
        if live_games is None:
            from ..sources.nba_live import NbaLiveSource
            live_games = NbaLiveSource().live_games()
        if any(g["status"] == 2 for g in live_games):
            from . import aovivo as av
            from .projecao import load_projection_params
            params = load_projection_params()
            live = {s: av.live_report(live_games, av.pre_from_report(reports[s]), s, params, "linha") for s in reports}
            alerts += live_alerts(live, favs, cfg, day)
    except Exception:  # noqa: BLE001
        pass
    return pending(conn, alerts)


def in_window(hour: int, janela: list[int] | tuple[int, int]) -> bool:
    """Hora dentro de [início, fim), que pode virar a meia-noite (12 → 3)."""
    ini, fim = janela
    return ini <= hour < fim if ini < fim else hour >= ini or hour < fim


def round_trip(conn: sqlite3.Connection, cfg: dict[str, Any], now_brt: datetime, day: str, send) -> dict[str, Any]:
    """Uma rodada do envio automático (o site chama a cada poucos minutos).
    ``send(texto)`` envia; ``day`` = dia dos jogos (horário da NBA)."""
    out: dict[str, Any] = {"alertas": 0, "resumo": False}
    if not cfg.get("habilitado"):
        return out
    chave = f"resumo:{day}"
    if now_brt.hour >= cfg.get("resumo_hora", 17) and pending(conn, [(chave, "")]):
        send(compose_summary(conn, day, cfg))
        mark_sent(conn, [chave])
        out["resumo"] = True
    if in_window(now_brt.hour, cfg.get("janela") or (12, 3)):
        novos = compose_alerts(conn, day, cfg)
        if novos:
            send("\n\n".join(t for _, t in novos))
            mark_sent(conn, [k for k, _ in novos])
            out["alertas"] = len(novos)
    return out


def stale_check(conn: sqlite3.Connection, cfg: dict[str, Any], now_brt: datetime, last_iso: str | None,
                send) -> str | None:
    """Aviso de dados atrasados: a carga parou (PC desligado, quando é ele que
    carrega, ou a NBA bloqueou a VPS). Um aviso por parada e outro quando
    volta. Só no horário da carga e depois de ``aviso_carga_horas`` do início
    dele (de manhã os dados são da madrugada). Vale com os alertas desligados.
    ``now_brt`` com fuso; ``last_iso`` = última carga (UTC, com fuso)."""
    horas = float(cfg.get("aviso_carga_horas", 2) or 0)
    if horas <= 0 or not last_iso:
        return None
    last = datetime.fromisoformat(last_iso)
    if last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    idade = (now_brt - last).total_seconds() / 3600
    quando = last.astimezone(now_brt.tzinfo).strftime("%d/%m %H:%M")
    ini, fim = cfg.get("janela_carga") or (10, 3)
    desde_ini = (now_brt.hour - ini) % 24 + now_brt.minute / 60
    if idade > horas:
        chave = f"carga-atrasada:{last_iso}"
        if in_window(now_brt.hour, (ini, fim)) and desde_ini >= horas and pending(conn, [(chave, "")]):
            send(f"⚠️ Garrafão: os dados não atualizam desde {quando} (há {idade:.0f} h). "
                 "Veja Administração → Sistema (a carga pode ter sido bloqueada ou o servidor caiu).")
            mark_sent(conn, [chave])
            return "atrasada"
        return None
    ultimo = conn.execute("SELECT key FROM alerts_sent WHERE key LIKE 'carga-atrasada:%'"
                          " ORDER BY sent_at DESC LIMIT 1").fetchone()
    if ultimo:
        ok = "carga-ok:" + ultimo[0].split(":", 1)[1]
        if pending(conn, [(ok, "")]):
            send(f"✅ Garrafão: os dados voltaram a atualizar (última carga {quando}).")
            mark_sent(conn, [ok])
            return "voltou"
    return None
