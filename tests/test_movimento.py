"""Movimento da linha e alvos (watchlist)."""

import pytest

from nbastats.metrics import alvos as alv
from nbastats.metrics import movimento as mv


def _h(conn, book, seen, line, oo, ou, pid=7, market="pts"):
    conn.execute("INSERT INTO odds_history (id, date, player_id, market, book, line, odd_over, odd_under, seen_at)"
                 " VALUES (?, '2026-12-12', ?, ?, ?, ?, ?, ?, ?)", (f"{book}{seen}{pid}", pid, market, book, line, oo, ou, seen))


def test_abertura_e_agora(conn):
    _h(conn, "fanduel", "2026-12-12T14:00", 25.5, 1.9, 1.9)
    _h(conn, "draftkings", "2026-12-12T13:00", 25.5, 1.91, 1.91)
    _h(conn, "draftkings", "2026-12-12T18:00", 24.5, 1.95, 1.87)
    _h(conn, "draftkings", "2026-12-12T13:00", 9.5, 2.0, 1.8, pid=8)
    _h(conn, "draftkings", "2026-12-12T15:00", 9.5, 1.8, 2.0, pid=8)
    r = mv.moves(conn, "2026-12-12", "pts", {"casas": ["draftkings", "fanduel"], "movimento_min_pp": 4})
    assert r[7]["casa"] == "draftkings" and r[7]["dif_linha"] == -1 and r[7]["mexeu"] and r[7]["versoes"] == 2
    assert r[7]["abertura"]["linha"] == 25.5 and r[7]["atual"]["linha"] == 24.5
    assert r[8]["dif_linha"] == 0 and r[8]["dif_pp"] == pytest.approx(5.3, abs=0.1) and r[8]["mexeu"]  # a odd andou
    assert mv.summarize([]) is None


ROW = {"player_id": 7, "time": "NYK", "adversario": "MIA", "p_over": 0.55, "p_under": 0.45, "casas": [
    {"casa": "draftkings", "linha": 24.5, "odd_over": 1.95, "odd_under": 1.87, "ev_over": 0.07, "ev_under": -0.16},
    {"casa": "fanduel", "linha": 25.5, "odd_over": 2.05, "odd_under": 1.78, "ev_over": 0.02, "ev_under": -0.1,
     "p_over": 0.5, "p_under": 0.5}]}


def _w(**kw):
    return {"id": 1, "jogador": "Jalen Brunson", "player_id": 7, "market": "pts", "side": "over", "kind": "odd",
            "value": 2.0, "active": 1, **kw}


def test_alvos_por_tipo():
    assert alv.best_now(_w(), ROW)["casa"] == "fanduel" and alv.hit(_w(), alv.best_now(_w(), ROW))
    assert not alv.hit(_w(value=2.1), alv.best_now(_w(value=2.1), ROW))
    linha = _w(kind="linha", value=24.5)
    assert alv.best_now(linha, ROW)["casa"] == "draftkings" and alv.hit(linha, alv.best_now(linha, ROW))
    under = _w(kind="linha", side="under", value=26)
    assert not alv.hit(under, alv.best_now(under, ROW))
    ev = _w(kind="ev", value=0.05)
    assert alv.hit(ev, alv.best_now(ev, ROW)) and alv.best_now(ev, {"casas": []}) is None
    assert alv.describe(linha) == "linha 24,5 ou menos para o over"


def test_rodada_avisa_uma_vez(conn):
    conn.execute("INSERT INTO players (id, first_name, last_name) VALUES (7, 'Jalen', 'Brunson')")
    wid = alv.add_watch(conn, player_id=7, market="pts", side="over", kind="odd", value=2.0, user_id=None)
    alv.add_watch(conn, player_id=7, market="pts", side="over", kind="odd", value=3.0)
    reps = {"pts": [{"jogadores": [ROW]}]}
    enviados = []
    assert alv.watch_round(conn, {}, reps, enviados.append) == 1
    assert "🎯 Alvo atingido: Jalen Brunson (NYK x MIA) over 25.5 pontos @ 2.05 na FanDuel" in enviados[0]
    assert "· chance 50%" in enviados[0] and "(você pediu: odd do over 2 ou mais)" in enviados[0]
    assert alv.watch_round(conn, {}, reps, enviados.append) == 0 and len(enviados) == 1
    w = {x["id"]: x for x in alv.list_watches(conn)}
    assert w[wid]["active"] == 0 and w[wid]["triggered_msg"]
    assert alv.watch_round(conn, {"alvos": False}, reps, enviados.append) == 0
    with pytest.raises(ValueError):
        alv.add_watch(conn, player_id=7, market="pts", side="over", kind="odd", value=0.9)


def test_api_alvos_e_movimento(monkeypatch):
    from fastapi.testclient import TestClient

    from nbastats import db
    from nbastats.api import app as api
    conn = db.connect(":memory:", threads=True)
    db.init_db(conn)
    api.app.dependency_overrides[api.get_conn] = lambda: conn
    monkeypatch.setenv("NBASTATS_PASSWORD", "")
    c = TestClient(api.app)
    try:
        r = c.post("/api/alvos", json={"player_id": 7, "mercado": "pts", "lado": "over", "tipo": "linha", "valor": 24.5})
        assert r.status_code == 200
        ruim = {"player_id": 7, "mercado": "x", "lado": "over", "tipo": "odd", "valor": 2}
        assert c.post("/api/alvos", json=ruim).status_code == 400
        lista = c.get("/api/alvos").json()["alvos"]
        assert len(lista) == 1 and lista[0]["descricao"] == "linha 24,5 ou menos para o over" and lista[0]["agora"] is None
        assert c.delete(f"/api/alvos/{lista[0]['id']}").json() == {"ok": True} and c.get("/api/alvos").json()["alvos"] == []
        assert c.get("/api/movimento", params={"player_id": 7, "mercado": "pts", "data": "2026-12-12"}).json()["casas"] == []
    finally:
        api.app.dependency_overrides.clear()
