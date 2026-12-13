"""Criar aposta (múltipla) com correlação."""

import math

import pytest

from nbastats.metrics import multipla as mp

CFG = {**mp.DEFAULTS, "simulacoes": 40000}


def test_pearson_e_cholesky():
    assert mp.pearson([1, 2, 3, 4], [2, 4, 6, 8]) == pytest.approx(1)
    assert mp.pearson([1, 2, 3, 4], [8, 6, 4, 2]) == pytest.approx(-1)
    assert mp.pearson([1, 1, 1], [1, 2, 3]) is None and mp.pearson([1], [1]) is None
    assert mp._cholesky([[1, 1.2], [1.2, 1]]) is None


def test_chance_do_conjunto():
    ind = mp.joint_probability([0.5, 0.5], [[1, 0], [0, 1]], CFG["simulacoes"])
    assert ind == pytest.approx(0.25, abs=0.01)
    junto = mp.joint_probability([0.5, 0.5], [[1, 0.8], [0.8, 1]], CFG["simulacoes"])
    assert junto == pytest.approx(0.25 + math.asin(0.8) / (2 * math.pi), abs=0.01)   # fórmula fechada da normal
    assert mp.joint_probability([0.5, 0.5], [[1, -0.9], [-0.9, 1]], CFG["simulacoes"]) < 0.1
    assert mp.joint_probability([0.6], [[1]]) == 0.6 and mp.joint_probability([], []) == 0
    # contraditória (não fecha): encolhe em vez de quebrar
    assert 0 <= mp.joint_probability([0.5] * 3, [[1, .95, -.95], [.95, 1, .95], [-.95, .95, 1]], 2000) <= 0.5


def _logs():
    a = {g: {"team_id": 1, "pts": 10 + g, "pra": 20 + 2 * g, "ast": 5} for g in range(20)}
    b = {g: {"team_id": 1, "ast": 3 + g % 5, "pts": 30 - g} for g in range(20)}
    return {1: a, 2: b}


def test_correlacao_dos_pares():
    logs = _logs()
    perna = lambda pid, m, lado="over": {"player_id": pid, "mercado": m, "lado": lado}  # noqa: E731
    mesmo = mp.pair_correlation(perna(1, "pts"), perna(1, "pra"), logs, CFG)
    assert mesmo["tipo"] == "mesmo jogador" and mesmo["r_bruto"] == pytest.approx(1)
    assert mesmo["r"] == pytest.approx(20 / 30, abs=0.01)                       # encolhida pela amostra
    assert mp.pair_correlation(perna(1, "pts"), perna(1, "pra", "under"), logs, CFG)["r"] < 0   # under inverte
    time = mp.pair_correlation(perna(1, "pts"), perna(2, "pts"), logs, CFG)
    assert time["tipo"] == "mesmo time" and time["r"] < 0
    sem = mp.pair_correlation(perna(1, "pts"), perna(3, "pts"), logs, CFG)
    assert sem == {"r": 0.0, "r_bruto": None, "jogos": 0, "tipo": "jogos diferentes"}


def test_monta_a_multipla(conn):
    params = {"mercados": {"pts": {"dist": "normal", "sd_k": 3.0, "sd_e": 0.3}}, "multipla": {"simulacoes": 4000}}
    rep = {"pts": [{"jogo": {}, "jogadores": [
        {"player_id": 1, "jogador": "A", "time": "X", "adversario": "Y", "game_id": 10, "proj": 25, "linha": 24.5,
         "linha_ref": False, "odd_over": 1.9, "odd_under": 1.9},
        {"player_id": 2, "jogador": "B", "time": "Z", "adversario": "W", "game_id": 11, "proj": 10, "linha": 9.5,
         "linha_ref": True}]}]}
    legs = [{"player_id": 1, "mercado": "pts", "lado": "over", "linha": 24.5, "odd": 1.9},
            {"player_id": 2, "mercado": "pts", "lado": "under", "linha": 9.5, "odd": 1.8}]
    r = mp.build(conn, "2026-12-12", legs, rep, params, odd=3.6)
    assert [p["jogador"] for p in r["pernas"]] == ["A", "B"] and r["pares"][0]["tipo"] == "jogos diferentes"
    assert r["chance"] == pytest.approx(r["chance_independente"], abs=0.02)      # jogos diferentes: independentes
    assert r["odd_produto"] == 3.42 and r["ev"] == pytest.approx(r["chance"] * 3.6 - 1, abs=1e-3)
    falta = mp.build(conn, "2026-12-12", [{**legs[0], "player_id": 99}], rep, params)
    assert falta["chance"] is None and falta["faltando"] == [99]


def test_api_multipla(monkeypatch):
    from fastapi.testclient import TestClient

    from nbastats import db
    from nbastats.api import app as api
    conn = db.connect(":memory:", threads=True)
    db.init_db(conn)
    api.app.dependency_overrides[api.get_conn] = lambda: conn
    monkeypatch.setenv("NBASTATS_PASSWORD", "")
    c = TestClient(api.app)
    try:
        perna = {"player_id": 1, "mercado": "pts", "lado": "over", "linha": 20.5}
        r = c.post("/api/multipla", json={"data": "2026-12-12", "pernas": [perna]}).json()
        assert r["data"] == "2026-12-12" and r["chance"] is None and r["faltando"] == [1]
        assert c.post("/api/multipla", json={"pernas": [{**perna, "lado": "x"}]}).status_code == 400
    finally:
        api.app.dependency_overrides.clear()


def test_api_registra_multipla(monkeypatch):
    from fastapi.testclient import TestClient

    from nbastats import db
    from nbastats.api import app as api
    conn = db.connect(":memory:", threads=True)
    db.init_db(conn)
    api.app.dependency_overrides[api.get_conn] = lambda: conn
    monkeypatch.setenv("NBASTATS_PASSWORD", "")
    c = TestClient(api.app)
    pernas = [{"player_id": 1, "mercado": "pts", "lado": "over", "linha": 20.5, "odd": 1.9},
              {"player_id": 2, "mercado": "reb", "lado": "under", "linha": 8.5, "odd": 1.8}]
    try:
        r = c.post("/api/multiplas", json={"data": "2026-12-12", "pernas": pernas, "odd": 3.3, "unidades": 1, "confirmar": True})
        assert r.status_code == 200 and r.json()["chance"] is None             # sem projeção nesse banco vazio
        lista = c.get("/api/multiplas").json()["multiplas"]
        assert len(lista) == 1 and [p["market"] for p in lista[0]["pernas"]] == ["pts", "reb"]
        uma = {"data": "2026-12-12", "pernas": pernas[:1], "odd": 3, "confirmar": True}
        assert c.post("/api/multiplas", json=uma).status_code == 400
        assert c.delete(f"/api/multiplas/{lista[0]['id']}").json() == {"ok": True}
    finally:
        api.app.dependency_overrides.clear()
