"""Registro de apostas: resultado, conferência automática e desempenho."""

import pytest

from nbastats.ingest import sync_season
from nbastats.metrics.apostas import (
    add_bet,
    delete_bet,
    list_bets,
    outcome,
    performance,
    profit,
    settle_bets,
)


@pytest.mark.parametrize("side,line,actual,played,expected", [
    ("over", 24.5, 25, True, "ganha"), ("over", 24.5, 24, True, "perdida"),
    ("under", 5.5, 5, True, "ganha"), ("under", 5.5, 6, True, "perdida"),
    ("over", 25.0, 25, True, "devolvida"), ("under", 25.0, 25, True, "devolvida"),
    ("over", 24.5, None, False, "anulada"),
])
def test_resultado(side, line, actual, played, expected):
    assert outcome(side, line, actual, played) == expected


def test_jogador_que_nao_jogou_pode_contar_como_perdida():
    assert outcome("over", 10.5, None, False, void_if_dnp=False) == "perdida"


def test_lucro():
    assert profit("ganha", 1.90, 2) == pytest.approx(1.8)
    assert profit("perdida", 1.90, 2) == -2
    assert profit("devolvida", 1.90, 2) == 0 and profit("anulada", 1.90, 2) == 0


def test_validacao(conn):
    with pytest.raises(ValueError):
        add_bet(conn, day="2026-11-05", player_id=1, market="pts", side="acima", line=1, odd=1.9, units=1)
    with pytest.raises(ValueError):
        add_bet(conn, day="2026-11-05", player_id=1, market="pts", side="over", line=1, odd=1.0, units=1)


@pytest.fixture
def loaded(conn, source):
    sync_season(conn, source, 2026)
    return conn


def test_confere_sozinho_e_mede(loaded):
    # 11-05 (jogo 102): Novato Sobe 25 pts, 8 reb; Novato Cai 5 pts; Nao Jogou 0 min
    a = add_bet(loaded, day="2026-11-05", player_id=1, market="pts", side="over", line=19.5,
                odd=2.0, units=1, prob=0.6, proj=21.0)
    b = add_bet(loaded, day="2026-11-05", player_id=2, market="pts", side="over", line=10.5,
                odd=1.9, units=2, prob=0.55, game_id=102)
    c = add_bet(loaded, day="2026-11-05", player_id=4, market="pts", side="over", line=0.5,
                odd=1.9, units=1, game_id=102)
    d = add_bet(loaded, day="2026-11-05", player_id=1, market="pra", side="under", line=41.0,
                odd=1.9, units=1, game_id=102)  # 25 + 8 + 8 = 41: devolvida
    e = add_bet(loaded, day="2026-11-09", player_id=1, market="pts", side="over", line=1, odd=1.9,
                units=1)  # sem jogo: fica pendente
    assert settle_bets(loaded) == {"ganha": 1, "perdida": 1, "anulada": 1, "devolvida": 1}
    bets = {x["id"]: x for x in list_bets(loaded)}
    assert (bets[a]["status"], bets[a]["actual"], bets[a]["profit_units"], bets[a]["game_id"]) == ("ganha", 25, 1.0, 102)
    assert (bets[b]["status"], bets[b]["profit_units"]) == ("perdida", -2)
    assert bets[c]["status"] == "anulada" and bets[d]["status"] == "devolvida"
    assert bets[e]["status"] == "pendente"
    assert bets[a]["ev"] == pytest.approx(0.2) and bets[a]["jogador"] == "Novato Sobe"
    assert settle_bets(loaded) == {}  # idempotente: só confere pendentes

    perf = performance(loaded)
    g = perf["geral"]
    assert (g["apostas"], g["pendentes"], g["conferidas"], g["ganhas"]) == (5, 1, 3, 1)
    assert g["acerto_pct"] == 50.0 and g["lucro_unidades"] == -1.0
    assert g["roi_pct"] == pytest.approx(-100 / 4)          # -1 u em 4 u apostadas
    assert g["chance_media_pct"] == pytest.approx(57.5)
    assert perf["unidades"]["2 u"]["lucro_unidades"] == -2
    assert perf["faixa_chance"]["60–65%"]["ganhas"] == 1
    assert perf["curva"] == [{"data": "2026-11-05", "lucro_acumulado": -1.0}]

    delete_bet(loaded, e)
    assert len(list_bets(loaded)) == 4
    assert len(list_bets(loaded, status="ganha")) == 1


def test_etiquetas_por_usuario_e_desempenho(conn):
    from nbastats.metrics.apostas import list_bets, performance
    add_bet(conn, day="2026-11-05", player_id=1, market="pts", side="over", line=1, odd=1.9, units=1,
            tags=["Matchup (DvP)", "H2H", "H2H", " "], user_id=7)
    add_bet(conn, day="2026-11-05", player_id=1, market="pts", side="over", line=1, odd=1.9, units=1, user_id=8)
    conn.execute("UPDATE bets SET status = 'ganha', profit_units = 0.9")
    assert list_bets(conn, user_id=7)[0]["etiquetas"] == ["Matchup (DvP)", "H2H"]
    assert len(list_bets(conn)) == 2 and len(list_bets(conn, user_id=8)) == 1
    et = performance(conn)["etiqueta"]
    assert et["H2H"]["apostas"] == 1 and et["sem etiqueta"]["apostas"] == 1
    assert performance(conn, user_id=8)["geral"]["apostas"] == 1


def test_limites_do_jogo_responsavel(conn):
    from nbastats.metrics.apostas import limits
    cfg = {"jogo_responsavel": {"limite_unidades_dia": 2, "limite_unidades_semana": 3, "aviso_sequencia_perdas": 2}}
    for day in ("2026-11-01", "2026-11-05", "2026-11-05"):
        add_bet(conn, day=day, player_id=1, market="pts", side="over", line=1, odd=1.9, units=1)
    conn.execute("UPDATE bets SET status = 'perdida', settled_at = date WHERE id IN (2, 3)")
    lim = limits(conn, "2026-11-05", cfg)
    assert lim["dia"]["unidades"] == 2 and lim["semana"]["unidades"] == 3 and lim["sequencia_perdas"] == 2
    assert len(lim["avisos"]) == 1 and "derrotas" in lim["avisos"][0]
    lim = limits(conn, "2026-11-05", cfg, extra_units=1)
    assert len(lim["avisos"]) == 3
    assert limits(conn, "2026-11-20", cfg)["semana"]["unidades"] == 0


def test_jogo_em_andamento_nao_confere(loaded):
    add_bet(loaded, day="2026-11-05", player_id=1, market="pts", side="over", line=19.5, odd=1.9, units=1)
    loaded.execute("UPDATE games SET status = '3rd Qtr'")
    assert settle_bets(loaded) == {}
    loaded.execute("UPDATE games SET status = 'Final/OT'")
    assert sum(settle_bets(loaded).values()) == 1


def _odd(conn, book, line, over, under, starts="2026-11-05T23:00:00+00:00", updated="2026-11-05T22:50:00+00:00"):
    conn.execute("INSERT INTO odds VALUES (?, '2026-11-05', 1, 'pts', ?, ?, ?, ?, ?, ?)",
                 (f"x:{book}", book, line, over, under, starts, updated))


def test_clv_contra_a_odd_de_fechamento(conn):
    from datetime import datetime, timedelta, timezone

    from nbastats.metrics.apostas import _attach_clv, closing_value, implied_mean
    from nbastats.metrics.linhas import prob_over
    normal = {"dist": "normal", "sd_k": 3.0, "sd_e": 0.3}
    mu = implied_mean(0.6, 20.5, normal)                       # a média inversa volta à chance
    assert prob_over(mu, 20.5, normal) == pytest.approx(0.6, abs=1e-6) and mu > 20.5

    depois, idade = datetime(2026, 11, 6, tzinfo=timezone.utc), timedelta(minutes=90)
    linha = {"book": "fanduel", "line": 19.5, "odd_over": 1.8, "odd_under": 2.0,
             "starts_at": "2026-11-05T23:00:00+00:00", "updated_at": "2026-11-05T22:50:00+00:00"}
    justa = (1 / 1.8) / (1 / 1.8 + 1 / 2.0)                    # 52,6% sem a margem
    c = closing_value({"side": "over", "line": 19.5, "odd": 2.0, "bookmaker": None}, [linha],
                      ["fanduel"], normal, depois, idade)
    assert c["clv_pct"] == pytest.approx(100 * (justa * 2.0 - 1), abs=0.1) and c["fechada"]
    assert c["linha_dif"] == 0 and c["odd"] == 1.8
    # pegou o over em 18,5 e fechou em 19,5: ganhou um ponto e o CLV é maior
    melhor = closing_value({"side": "over", "line": 18.5, "odd": 2.0, "bookmaker": None}, [linha],
                           ["fanduel"], normal, depois, idade)
    assert melhor["linha_dif"] == 1.0 and melhor["clv_pct"] > c["clv_pct"]
    under = closing_value({"side": "under", "line": 19.5, "odd": 1.9, "bookmaker": None}, [linha],
                          ["fanduel"], normal, depois, idade)
    assert under["clv_pct"] < 0 and under["linha_dif"] == 0  # pegou 1,90 e fechou 2,00
    assert not closing_value({"side": "over", "line": 19.5, "odd": 2.0, "bookmaker": None}, [linha], ["fanduel"],
                             normal, datetime(2026, 11, 5, 20, tzinfo=timezone.utc), idade)["fechada"]
    velha = {**linha, "updated_at": "2026-11-05T19:00:00+00:00"}  # a casa tirou 4 h antes: não serve
    assert closing_value({"side": "over", "line": 19.5, "odd": 2.0, "bookmaker": None}, [velha], ["fanduel"],
                         normal, depois, idade) is None

    # a casa da aposta vale mais que a ordem do config; sem odd, sem CLV
    _odd(conn, "draftkings", 19.5, 1.9, 1.9)
    _odd(conn, "fanduel", 20.5, 1.9, 1.9)
    a = add_bet(conn, day="2026-11-05", player_id=1, market="pts", side="over", line=19.5, odd=2.0, units=1,
                bookmaker="FanDuel")
    b = add_bet(conn, day="2026-11-05", player_id=1, market="pts", side="over", line=19.5, odd=2.0, units=1,
                bookmaker="Bet365")
    add_bet(conn, day="2026-11-05", player_id=1, market="reb", side="over", line=5.5, odd=2.0, units=1)
    bets = [dict(r) for r in conn.execute("SELECT * FROM bets ORDER BY id")]
    _attach_clv(conn, bets, depois)
    assert bets[0]["id"] == a and bets[0]["clv"]["casa"] == "fanduel" and bets[0]["clv"]["linha_dif"] == 1.0
    assert bets[1]["id"] == b and bets[1]["clv"]["casa"] == "draftkings"
    assert bets[1]["clv"]["clv_pct"] == pytest.approx(0.0, abs=0.1)   # 2,00 contra 50% justo
    assert bets[2]["clv"] is None
    g = performance(conn)["geral"]
    assert g["clv_n"] == 2 and g["clv_positivo_pct"] == 50


def test_clv_antes_do_jogo_usa_a_odd_de_agora():
    from datetime import datetime, timedelta, timezone

    from nbastats.metrics.apostas import closing_value
    r = {"book": "fanduel", "line": 9.5, "odd_over": 1.9, "odd_under": 1.9,
         "starts_at": "2026-11-06T23:00:00+00:00", "updated_at": "2026-11-06T12:00:00+00:00"}
    c = closing_value({"side": "under", "line": 9.5, "odd": 1.9, "bookmaker": None}, [r], ["fanduel"],
                      {"dist": "nb", "r": 10.0}, datetime(2026, 11, 6, 12, 30, tzinfo=timezone.utc),
                      timedelta(minutes=90))
    assert not c["fechada"] and c["linha_dif"] == 0 and str(c["linha_dif"]) == "0.0"


def test_multipla_regras_do_resultado():
    from nbastats.metrics.apostas import parlay_outcome
    g, p, d = {"status": "ganha", "odd": 1.9}, {"status": "perdida"}, {"status": "devolvida", "odd": 2.0}
    assert parlay_outcome(6.0, [g, g, p]) == ("perdida", 6.0)
    assert parlay_outcome(6.0, [g, {"status": "pendente"}]) == ("pendente", None)
    assert parlay_outcome(6.0, [g, g]) == ("ganha", 6.0)
    assert parlay_outcome(6.0, [g, d]) == ("ganha", 3.0)                    # sai da conta: 6 / 2
    assert parlay_outcome(6.0, [g, {"status": "anulada"}]) == ("ganha", 6.0)  # sem a odd da perna: fica
    assert parlay_outcome(6.0, [d, d]) == ("devolvida", 1.0)


def test_multipla_confere_com_as_apostas(loaded):
    from nbastats.metrics.apostas import add_parlay, delete_parlay, list_parlays
    # 11-05 (jogo 102): Novato Sobe 25 pts / PRA 41; Veterano 25 pts; Nao Jogou 0 min
    perna = lambda pid, m, s, ln, odd=1.9: {"player_id": pid, "market": m, "side": s, "line": ln, "odd": odd}  # noqa: E731
    a = add_parlay(loaded, day="2026-11-05", legs=[perna(1, "pts", "over", 19.5), perna(3, "pts", "over", 20.5)],
                   odd=3.4, units=1, prob=0.4, prob_ind=0.3)
    b = add_parlay(loaded, day="2026-11-05", legs=[perna(1, "pts", "over", 19.5), perna(2, "pts", "over", 10.5)],
                   odd=3.4, units=2)
    c = add_parlay(loaded, day="2026-11-05", legs=[perna(1, "pts", "over", 19.5), perna(4, "pts", "over", 0.5, 2.0)],
                   odd=3.8, units=1)
    e = add_parlay(loaded, day="2026-11-09", legs=[perna(1, "pts", "over", 1), perna(3, "pts", "over", 1)],
                   odd=2.0, units=1)
    assert settle_bets(loaded) == {"múltipla ganha": 2, "múltipla perdida": 1}
    m = {x["id"]: x for x in list_parlays(loaded)}
    assert (m[a]["status"], m[a]["profit_units"], m[a]["ev"]) == ("ganha", pytest.approx(2.4), pytest.approx(0.36))
    assert [lg["status"] for lg in m[a]["pernas"]] == ["ganha", "ganha"] and m[a]["pernas"][0]["actual"] == 25
    assert (m[b]["status"], m[b]["profit_units"]) == ("perdida", -2)
    assert (m[c]["status"], m[c]["odd_final"], m[c]["profit_units"]) == ("ganha", 1.9, pytest.approx(0.9))  # anulada sai
    assert m[e]["status"] == "pendente"
    assert settle_bets(loaded) == {}
    perf = performance(loaded)["multiplas"]
    assert (perf["apostas"], perf["ganhas"], perf["lucro_unidades"]) == (4, 2, pytest.approx(1.3))
    assert performance(loaded)["geral"]["apostas"] == 0                       # simples à parte
    with pytest.raises(ValueError):
        add_parlay(loaded, day="2026-11-05", legs=[perna(1, "pts", "over", 1)], odd=2, units=1)
    delete_parlay(loaded, e)
    assert len(list_parlays(loaded)) == 3


def test_multipla_conta_no_limite(loaded):
    from nbastats.metrics.apostas import add_parlay, limits
    add_parlay(loaded, day="2026-11-05", legs=[{"player_id": 1, "market": "pts", "side": "over", "line": 1},
                                               {"player_id": 3, "market": "pts", "side": "over", "line": 1}],
               odd=2, units=2)
    lim = limits(loaded, "2026-11-05", {"jogo_responsavel": {"limite_unidades_dia": 2.5}}, extra_units=1)
    assert lim["dia"]["unidades"] == 3 and lim["avisos"]
