"""Tendências do dia em frases."""

from nbastats.metrics import tendencias as td

CFG = td.load_config("nao-existe.yaml")


def _j(jogos, over, empates=0):
    return {"jogos": jogos, "over": over, "empates": empates, "pct": round(100 * over / jogos)}


def _p(**kw):
    p = {"player_id": 9, "jogador": "Sengun", "time": "HOU", "adversario": "MIA", "game_id": 1, "linha": 9.5,
         "linha_ref": False, "casa": "draftkings", "odd_over": 1.9, "odd_under": 1.9, "p_over": 0.6, "p_under": 0.4,
         "ev_over": 0.14, "ev_under": -0.24, "temporada_atual": 2026, "historico_total": [],
         "janelas": {"26/27": _j(20, 12), "H2H": _j(2, 2), "L5": _j(5, 4), "L10": _j(10, 9), "L20": _j(20, 12)}}
    return {**p, **kw}


def _rep(*ps):
    return {"reb": [{"jogo": {"home": "HOU", "visitor": "MIA"}, "jogadores": list(ps)}]}


def test_frase_principal_e_reforcos():
    r = td.day_trends(_rep(_p()), "2026-12-12", CFG)
    assert len(r) == 1 and r[0]["frase"] == "Sengun passou de 9.5 rebotes em 9 dos últimos 10 jogos"
    assert r[0]["lado"] == "over" and r[0]["odd"] == 1.9 and r[0]["concorda"]
    assert r[0]["reforcos"] == []                 # 2 de 2 no H2H é pouca amostra
    assert r[0]["fato"] == {"tipo": "L10", "k": 9, "n": 10} and r[0]["em_casa"] is True


def test_under_h2h_e_cinco_de_cinco():
    p = _p(janelas={"26/27": _j(20, 10), "H2H": _j(5, 0), "L5": _j(5, 0), "L10": _j(10, 4), "L20": _j(20, 10)})
    r = td.day_trends(_rep(p), "2026-12-12", CFG)[0]
    assert r["lado"] == "under" and r["frase"] == "Sengun ficou abaixo de 9.5 rebotes em 5 de 5 jogos contra o MIA"
    assert r["reforcos"] == ["5 de 5 nos últimos 5"] and not r["concorda"]
    assert r["fato"]["tipo"] == "H2H" and r["reforcos_d"] == [{"tipo": "L5", "k": 5, "n": 5}]


def test_h2h_sozinho_fica_de_fora_quando_desligado():
    so_h2h = _p(janelas={"H2H": _j(5, 0), "L10": _j(10, 5)})
    com_l5 = _p(player_id=10, janelas={"H2H": _j(5, 0), "L5": _j(5, 0), "L10": _j(10, 5)})
    cfg = {**CFG, "h2h_sozinho": False}
    r = td.day_trends(_rep(so_h2h, com_l5), "2026-12-12", cfg)
    assert [x["player_id"] for x in r] == [10] and r[0]["tipo"] == "H2H"


def test_peso_por_tipo_muda_a_frase_principal():
    p = _p(janelas={"H2H": _j(5, 0), "L5": _j(5, 0), "L10": _j(10, 5)})
    pesos = {**CFG["pesos"], "H2H": 0.5}
    assert td.day_trends(_rep(p), "2026-12-12", {**CFG, "pesos": pesos})[0]["tipo"] == "L5"


def test_config_do_projeto_e_nome_antigo(tmp_path):
    cfg = td.load_config()
    assert cfg["pesos"]["local"] > cfg["pesos"]["L10"] > cfg["pesos"]["H2H"] > cfg["pesos"]["L5"]
    velho = tmp_path / "t.yaml"
    velho.write_text("peso_l5: 0.7\n", encoding="utf-8")
    assert td.load_config(velho)["pesos"]["L5"] == 0.7


def test_linha_de_referencia_e_sem_tendencia_ficam_de_fora():
    fraco = _p(janelas={"L10": _j(10, 6)})
    assert td.day_trends(_rep(_p(linha_ref=True), fraco), "2026-12-12", CFG) == []


def test_em_casa_e_sem_descanso():
    casa = [{"season": 2026, "em_casa": True, "reb": 12, "date": f"2026-11-{d:02d}", "descanso": 2} for d in range(1, 10)]
    b2b = [{"season": 2025, "em_casa": False, "reb": 4, "date": "2025-03-01", "descanso": 0} for _ in range(5)]
    hist = [{**casa[0], "date": "2026-12-11"}] + casa[1:] + b2b   # jogou ontem: hoje é o 2º seguido
    p = _p(janelas={"L10": _j(10, 5)}, historico_total=hist)
    r = td.day_trends(_rep(p), "2026-12-12", CFG)[0]
    assert r["frase"] == "Sengun passou de 9.5 rebotes em 9 de 9 jogos em casa na temporada"
    assert r["contra"] == ["5 de 5 sem descanso"]


def test_wilson_pesa_a_amostra():
    assert td.wilson(9, 10) > td.wilson(3, 3) and td.wilson(0, 0) == 0


def test_api_tendencias_do_dia(monkeypatch):
    from fastapi.testclient import TestClient

    from nbastats import db
    from nbastats.api import app as api
    conn = db.connect(":memory:", threads=True)
    db.init_db(conn)
    api.app.dependency_overrides[api.get_conn] = lambda: conn
    monkeypatch.setenv("NBASTATS_PASSWORD", "")
    try:
        r = TestClient(api.app).get("/api/tendencias/dia", params={"data": "2026-12-12"}).json()
        assert r == {"data": "2026-12-12", "frases": []}
    finally:
        api.app.dependency_overrides.clear()
