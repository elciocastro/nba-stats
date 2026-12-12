"""Ao Vivo: normalização do placar da NBA (resposta real gravada) e projeção."""

import json
from pathlib import Path

import pytest

from nbastats.metrics import aovivo as av
from nbastats.sources.nba_live import NbaLiveSource, duration_seconds

FIX = json.loads((Path(__file__).parent / "fixtures" / "live_2026-11-14.json").read_text())


def _source():
    return NbaLiveSource(scoreboard=lambda: {"scoreboard": FIX["scoreboard"]},
                         boxscore=lambda gid: FIX["boxscore"] if gid == FIX["boxscore"]["_gameId"] else None)


def test_normaliza_placar_e_jogadores():
    games = _source().live_games()
    assert len(games) == 5 and games[0]["data"] == "2026-11-14"
    final = games[0]
    assert final["status"] == 3 and final["casa"] == "NOP" and final["jogadores"] == []  # sem box gravado
    live = next(g for g in games if g["game_id"] == int(FIX["boxscore"]["_gameId"]))
    assert live["status"] == 2 and live["periodo"] == 4 and live["relogio_seg"] == 451.0
    klay = next(p for p in live["jogadores"] if p["player_id"] == 202691)
    assert klay["minutos"] == 16.0 and klay["pts"] == 17 and klay["fg3m"] == 3 and klay["em_quadra"]
    assert duration_seconds("PT40M33.00S") == 2433 and duration_seconds("") == 0
    # o box score mais atual tem prioridade sobre o placar geral
    from nbastats.sources.nba_live import normalize_game
    sbg = next(g for g in FIX["scoreboard"]["games"] if g["gameStatus"] == 2)
    box = {"game": {**FIX["boxscore"]["game"], "gameClock": "PT02M00.00S", "period": 4,
                    "homeTeam": {**FIX["boxscore"]["game"]["homeTeam"], "score": 120}}}
    n = normalize_game(sbg, box, "2026-11-14")
    assert n["relogio_seg"] == 120 and n["placar_casa"] == 120


def test_minutos_que_faltam():
    assert av.game_minutes_left(1, 0, 0) == 48
    assert av.game_minutes_left(2, 2, 6 * 60) == 30           # 2º quarto, 6 min: 6 + 24
    assert av.game_minutes_left(2, 5, 120) == 2               # prorrogação
    assert av.game_minutes_left(3, 4, 0) == 0


MARKET = {"dist": "normal", "sd_k": 3.0, "sd_e": 0.3}
G = {"status": 2, "periodo": 3, "relogio_seg": 0, "placar_casa": 80, "placar_fora": 75}


def test_projecao_ao_vivo():
    pre = {"proj": 24.0, "min_esperado": 32.0}
    # fim do 3º: faltam 12 min de jogo, ele joga 2/3 do tempo -> 8 min restantes
    r = av.player_live(18, 24, 2, pre, 24.5, G, MARKET, {})
    assert r["restante"] == 8.0 and r["status"] in ("a caminho", "precisa acelerar")
    assert r["final"] == pytest.approx(18 + 8 * (0.7 * 0.75 + 0.3 * 0.75))
    assert av.player_live(25, 24, 2, pre, 24.5, G, MARKET, {})["status"] == "bateu"
    longe = av.player_live(5, 24, 2, pre, 24.5, G, MARKET, {})
    assert longe["status"] == "longe" and longe["chance"] < 0.2
    # blowout no 4º e faltas cortam os minutos
    blow = {**G, "periodo": 4, "relogio_seg": 600, "placar_casa": 110, "placar_fora": 85}
    r = av.player_live(18, 30, 5, pre, 24.5, blow, MARKET, {})
    assert set(r["alertas"]) == {"blowout", "faltas"} and r["restante"] < 2
    fim = av.player_live(18, 30, 2, pre, 24.5, {**G, "status": 3}, MARKET, {})
    assert fim["chance"] == 0 and fim["restante"] == 0


def test_relatorio_ao_vivo_por_mercado_e_alvo():
    games = _source().live_games()
    live = next(g for g in games if g["status"] == 2 and g["jogadores"])
    pid = live["jogadores"][0]["player_id"]
    pre = {pid: {"proj": 20.0, "min_esperado": 30.0, "linha": 25.5, "media": 15.0, "jogador": "X", "time": "MIA"}}
    out = av.live_report(games, pre, "pra", {"mercados": {"pra": MARKET}}, "media")
    row = next(g for g in out if g["game_id"] == live["game_id"])["jogadores"][0]
    assert row["alvo"] == 15.0 and row["atual"] == 17 + 0 + 2 and row["status"] == "bateu"


def test_api_ao_vivo(monkeypatch):
    from fastapi.testclient import TestClient

    from nbastats import db
    from nbastats.api import app as api
    conn = db.connect(":memory:", threads=True)
    db.init_db(conn)
    api._LIVE.update(t=0.0, dados=None)
    api.app.dependency_overrides[api.get_conn] = lambda: conn
    api.app.dependency_overrides[api.get_live] = _source
    monkeypatch.setenv("NBASTATS_PASSWORD", "")
    try:
        r = TestClient(api.app).get("/api/aovivo", params={"mercado": "pts"}).json()
        assert r["data"] == "2026-11-14" and len(r["jogos"]) == 5 and r["destaques"] == []  # base vazia
        assert TestClient(api.app).get("/api/aovivo", params={"alvo": "x"}).status_code == 400
    finally:
        api.app.dependency_overrides.clear()


def test_destaque_contra_a_media(conn):
    conn.execute("INSERT INTO teams (id, abbreviation) VALUES (1, 'AAA'), (2, 'BBB')")
    conn.execute("INSERT INTO players (id, first_name, last_name) VALUES (9, 'A', 'B')")
    for i in range(1, 4):
        conn.execute("INSERT INTO games (id, date, season, postseason, status, home_team_id, visitor_team_id)"
                     " VALUES (?, ?, 2026, 0, 'Final', 1, 2)", (i, f"2026-11-0{i}"))
        conn.execute("INSERT INTO player_game_stats (id, game_id, player_id, team_id, minutes, pts, reb, ast, fg3m)"
                     " VALUES (?, ?, 9, 1, 30, 20, 1, 8, 1)", (i, i))

    def box(ao_vivo=True, **v):
        p = {"player_id": 9, "min": 12, "pts": 0, "reb": 0, "ast": 0, "fg3m": 0, "pra": 0, **v}
        return av.mark_box(conn, {"data": "2026-11-10", "ao_vivo": ao_vivo,
                                  "times": [{"jogadores": [p]}]})["times"][0]["jogadores"][0]
    assert box(pts=21)["destaque"]["pts"] == "acima" and box(pts=21)["media"]["pts"] == 20
    assert box(pts=12)["destaque"]["pts"] == "ritmo"             # 12 em 12 min; o normal é 8
    assert "pts" not in box(pts=8)["destaque"]
    assert "pts" not in box(ao_vivo=False, pts=12)["destaque"]   # ritmo só com o jogo em andamento
    assert box(reb=3)["destaque"] == {}                          # acima da média 1, mas pouco


def test_linhas_acompanhadas(conn):
    g = {"game_id": 1, "status": 2, "status_texto": "Q2", "casa": "AAA", "fora": "BBB", "jogadores": [
        {"player_id": 9, "alvo": 9.5, "linha_ref": False, "chance": 0.4}, {"player_id": 8, "alvo": 5.5, "linha_ref": True}]}
    depois = {**g, "game_id": 2, "status": 1, "casa": "CCC", "fora": "DDD", "jogadores": []}
    pre = {7: {"jogador": "Z", "time": "CCC", "linha": 4.5, "linha_ref": False, "odd_over": 1.9, "proj": 5}}
    r = av.tracked([g, depois], pre, "ra")
    assert [(x["player_id"], x["jogo_status"]) for x in r] == [(9, 2), (7, 1)]
    assert r[1]["odd_over"] == 1.9 and r[1]["atual"] == 0


def _bet(**kw):
    return {"id": 1, "player_id": 9, "jogador": "A B", "market": "pts", "side": "over", "line": 24.5, "odd": 1.9,
            "units": 1, "bookmaker": "Bet365", "game_id": None, **kw}


def _jogo(status=2, periodo=3, jogadores=None, **kw):
    return {"game_id": 1, "data": "2026-12-12", "status": status, "status_texto": "Q3", "periodo": periodo,
            "relogio_seg": 0, "casa": "AAA", "fora": "BBB", "placar_casa": 80, "placar_fora": 75,
            "jogadores": jogadores if jogadores is not None else [], **kw}


def _jp(pts, minutos=24):
    return {"player_id": 9, "nome": "A B", "minutos": minutos, "pts": pts, "reb": 0, "ast": 0, "faltas": 1}


PRE = {"proj": 24.0, "min_esperado": 32.0, "time": "AAA"}


def test_aposta_ao_vivo_over_e_under():
    params = {"mercados": {"pts": MARKET}}
    g = _jogo(jogadores=[_jp(18)])
    r = {x["lado"]: x for x in av.bets_live([g], [_bet(), _bet(id=2, side="under")], {"pts": {9: PRE}}, params)}
    over, under = r["over"], r["under"]
    assert over["estado"] == under["estado"] == "ao vivo" and over["falta"] == 7 and under["falta"] == 6
    assert over["chance"] + under["chance"] == pytest.approx(1)
    # over ganha na hora em que passa; under perde na hora
    g = _jogo(jogadores=[_jp(25)])
    r = {x["lado"]: x for x in av.bets_live([g], [_bet(), _bet(id=2, side="under")], {"pts": {9: PRE}}, params)}
    assert r["over"]["estado"] == "ganhou" and r["over"]["chance"] == 1
    assert r["under"]["estado"] == "perdeu" and r["under"]["chance"] == 0


def test_aposta_no_fim_do_jogo():
    params = {"mercados": {"pts": MARKET}}
    fim = _jogo(status=3, periodo=4, jogadores=[_jp(20, 30)])
    bets = [_bet(), _bet(id=2, side="under"), _bet(id=3, line=20), _bet(id=4, player_id=7)]
    r = {x["id"]: x for x in av.bets_live([fim], bets, {"pts": {9: PRE, 7: {**PRE}}}, params)}
    assert r[1]["estado"] == "perdeu" and r[2]["estado"] == "ganhou" and r[3]["estado"] == "devolvida"
    assert r[4]["estado"] == "anulada"                  # do time, mas não entrou em quadra
    # sem box score do jogo encerrado: não decide (a conferência decide depois)
    assert av.bets_live([_jogo(status=3)], [_bet()], {"pts": {9: PRE}}, params)[0]["estado"] == "encerrado"


def test_aposta_antes_do_jogo_e_sem_jogo_hoje():
    params = {"mercados": {"pts": MARKET}}
    antes = _jogo(status=1, periodo=0)
    r = av.bets_live([antes], [_bet()], {"pts": {9: PRE}}, params)
    assert r[0]["estado"] == "pre" and r[0]["chance"] is None and r[0]["jogo"] == "BBB @ AAA"
    assert av.bets_live([antes], [_bet()], {}, params, {9: "CCC"}) == []      # o time dele não joga hoje
    assert av.bets_live([antes], [_bet()], {}, params, {9: "AAA"})[0]["final"] is None  # sem projeção


def test_api_apostas_ao_vivo(monkeypatch):
    from fastapi.testclient import TestClient

    from nbastats import db
    from nbastats.api import app as api
    conn = db.connect(":memory:", threads=True)
    db.init_db(conn)
    api._LIVE.update(t=0.0, dados=None)
    api.app.dependency_overrides[api.get_conn] = lambda: conn
    api.app.dependency_overrides[api.get_live] = _source
    monkeypatch.setenv("NBASTATS_PASSWORD", "")
    try:
        r = TestClient(api.app).get("/api/aovivo/apostas").json()
        assert r == {"data": "2026-11-14", "apostas": []}
    finally:
        api.app.dependency_overrides.clear()
