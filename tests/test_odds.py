from datetime import datetime, timezone

import pytest

from nbastats.ingest import refresh, sync_odds
from nbastats.metrics import linhas as ln
from nbastats.metrics import valor as vl
from nbastats.sources.propline import PropLine, decimal

NOW = datetime(2026, 12, 3, 20, tzinfo=timezone.utc)
CFG = {"casas": ["draftkings", "fanduel"], "idade_max_min": 90}


def _m(key="player_points", linha=20.5, over=-110, under=-110, **kw):
    return {"key": key, "line_type": "main", "period": None, "suspended_at": None, **kw, "outcomes": [
        {"name": n, "point": linha, "price": v, "player_id": "nba:7"} for n, v in (("Over", over), ("Under", under))]}


def _fonte(*mercados, casa="draftkings", live=False, inicio="2026-12-04T01:00:00Z"):
    ev = [{"commence_time": inicio, "live": live, "bookmakers": [{"key": casa, "markets": list(mercados)}]}]
    return PropLine("x", CFG["casas"], get=lambda: ev)


class Fixa:
    def __init__(self, odds):
        self._o = odds

    def odds(self):
        if isinstance(self._o, Exception):
            raise self._o
        return self._o


def _o(casa="draftkings", over=2.0, linha=20.5):
    return {"date": "2026-12-03", "player_id": 7, "market": "pts", "book": casa, "line": linha,
            "odd_over": over, "odd_under": 1.8, "starts_at": "2026-12-04T01:00:00+00:00"}


def test_odd_americana_em_decimal():
    assert decimal(100) == 2.0 and decimal(-110) == 1.909 and decimal(150) == 2.5


def test_propline_normaliza_e_filtra():
    r = _fonte(_m()).odds(now=NOW)
    assert len(r) == 1 and r[0]["date"] == "2026-12-03"  # 01h UTC do dia 4 = dia 3 nos EUA
    assert (r[0]["player_id"], r[0]["market"], r[0]["line"]) == (7, "pts", 20.5)
    assert _fonte(_m(line_type="alternate"), _m(suspended_at="x"), _m(key="outro")).odds(now=NOW) == []
    assert _fonte(_m(over=300, under=300)).odds(now=NOW) == []            # margem impossível
    assert _fonte(_m(), live=True).odds(now=NOW) == []
    assert _fonte(_m(), inicio="2026-12-03T19:00:00Z").odds(now=NOW) == []  # já começou
    assert _fonte(_m(), casa="outra").odds(now=NOW) == []
    duas = _fonte(_m(linha=25.5, over=200, under=-280), _m()).odds(now=NOW)
    assert [d["line"] for d in duas] == [20.5]                            # a mais equilibrada


def test_gravacao_idempotente_e_atualiza(conn):
    for over in (2.0, 2.0, 2.1):
        assert sync_odds(conn, Fixa([_o(over=over)]), now=NOW)["stats"] == 1
    assert [tuple(r) for r in conn.execute("SELECT odd_over FROM odds")] == [(2.1,)]


def test_ordem_das_casas_e_odd_velha(conn):
    sync_odds(conn, Fixa([_o("fanduel"), _o("draftkings")]), now=NOW)
    r = ln.odds_for(conn, "2026-12-03", "pts", CFG, NOW)
    assert [o["casa"] for o in r[7]] == ["draftkings", "fanduel"]
    assert ln.odds_for(conn, "2026-12-03", "pts", CFG, NOW.replace(hour=22)) == {}  # 2 h sem atualizar
    sync_odds(conn, Fixa([_o()]), now=datetime(2026, 12, 4, 0, 50, tzinfo=timezone.utc))
    depois = ln.odds_for(conn, "2026-12-03", "pts", CFG, datetime(2026, 12, 9, tzinfo=timezone.utc))
    assert [o["casa"] for o in depois[7]] == ["draftkings"]                # fechamento continua valendo


def test_digitada_vale_mais():
    auto = {7: [{"casa": "draftkings", "linha": 20.5, "odd_over": 2.0, "odd_under": 1.8}]}

    def linha(salvas):
        rep = [{"jogadores": [{"player_id": 7, "proj": 22, "l10": 21}]}]
        return ln.attach_lines(rep, "pts", salvas, {"mercados": {"pts": {"dist": "normal"}}}, auto)[0]["jogadores"][0]
    a = linha({})
    assert (a["linha"], a["casa"], a["linha_ref"]) == (20.5, "draftkings", False)
    m = linha({7: {"line": 22.5, "odd_over": None, "odd_under": None, "source": "manual"}})
    assert (m["linha"], m["casa"], m["odds_casas"]) == (22.5, "manual", [])
    assert [c["casa"] for c in m["casas"]] == ["draftkings"]  # a comparação aparece mesmo com a digitada


def test_valor_escolhe_a_melhor_casa():
    casas = [{"casa": c, "linha": li, "odd_over": o, "odd_under": 1.5, "p_over": p, "p_under": 1 - p, "p_push": 0}
             for c, li, o, p in (("draftkings", 20.5, 1.9, 0.6), ("fanduel", 19.5, 1.9, 0.66))]
    p = {"player_id": 7, "jogador": "A", "time": "X", "adversario": "Y", "linha": 20.5, "linha_ref": False, "l10": 20,
         "p_over": 0.6, "p_under": 0.4, "odd_over": 1.9, "odd_under": 1.5, "odds_casas": casas}
    r = vl.value_bets({"pts": [{"jogadores": [p]}]})
    assert [(x["casa"], x["linha"], x["lado"]) for x in r["com_odd"]] == [("fanduel", 19.5, "over")]
    assert r["sem_odd"] == []


def test_falha_das_odds_nao_derruba_a_carga(conn, source):
    from datetime import date
    r = refresh(conn, source, None, today=date(2026, 11, 6), odds_source=Fixa(RuntimeError("fora do ar")))
    assert r["pulado"] is False and r["odds"] is None
    assert conn.execute("SELECT status FROM sync_log WHERE kind = 'odds'").fetchone()[0] == "error"


def test_busca_da_vps_nao_mexe_no_sync_log(conn):
    sync_odds(conn, Fixa([_o()]), now=NOW, registrar=False)
    conn.rollback()  # gravado de verdade: não fica numa transação aberta
    assert conn.execute("SELECT COUNT(*) FROM odds").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM sync_log").fetchone()[0] == 0


def test_compara_as_casas():
    normal = {"dist": "normal", "sd_k": 3.0, "sd_e": 0.3}
    odds = [{"casa": "draftkings", "linha": 20.5, "odd_over": 1.9, "odd_under": 1.9},
            {"casa": "fanduel", "linha": 19.5, "odd_over": 1.8, "odd_under": 2.0},
            {"casa": "betmgm", "linha": 20.5, "odd_over": 1.95, "odd_under": 1.85}]
    c = {o["casa"]: o for o in ln.compare_books(21.0, odds, normal)}
    # cada lado marca só a casa de maior valor esperado (linha diferente entra na conta)
    for lado in ("over", "under"):
        best = max(c.values(), key=lambda o: o[f"ev_{lado}"])["casa"]
        assert [k for k, o in c.items() if o[f"melhor_{lado}"]] == [best]
    assert c["fanduel"]["melhor_over"]  # projeção 21: 19,5 a 1,80 vale mais que 20,5 a 1,95
    assert c["draftkings"]["p_over"] == c["betmgm"]["p_over"] and c["betmgm"]["ev_over"] > c["draftkings"]["ev_over"]
    assert not ln.compare_books(21.0, odds[:1], normal)[0]["melhor_over"]  # uma casa só: nada a comparar
    assert ln.compare_books(None, odds, normal)[0]["ev_over"] is None


def test_mistura_com_a_chance_da_casa():
    assert ln.market_prob(1.9, 1.9) == pytest.approx(0.5)
    assert ln.market_prob(None, 1.9) is None
    assert ln.blend(0.7, 1.9, 1.9, 0.3) == pytest.approx(0.3 * 0.7 + 0.7 * 0.5)
    assert ln.blend(0.7, None, None, 0.3) == 0.7                       # sem as duas odds: só o modelo
    assert ln.model_weight({}) == 1.0 and ln.model_weight({"mistura_mercado": {"peso_modelo": 0.3}}) == 0.3
    params = {"mercados": {"pts": {"dist": "normal"}}, "mistura_mercado": {"peso_modelo": 0.3}}
    auto = {7: [{"casa": "draftkings", "linha": 20.5, "odd_over": 1.9, "odd_under": 1.9}]}
    p = ln.attach_lines([{"jogadores": [{"player_id": 7, "proj": 26, "l10": 21}]}], "pts", {}, params, auto)[0]["jogadores"][0]
    assert p["p_over_modelo"] > 0.7 and p["p_over_mercado"] == 0.5
    assert p["p_over"] == pytest.approx(0.3 * p["p_over_modelo"] + 0.35, abs=0.002)
    assert p["casas"][0]["p_over"] == p["p_over"] and p["casas"][0]["p_over_modelo"] == p["p_over_modelo"]
    rep = [{"jogadores": [{"player_id": 8, "proj": 26, "l10": 21}]}]
    sem_odd = ln.attach_lines(rep, "pts", {}, params, {})[0]["jogadores"][0]
    assert sem_odd["p_over"] == sem_odd["p_over_modelo"]              # linha ref: só o modelo


def test_historico_guarda_so_o_que_mudou(conn):
    from datetime import timedelta
    for i, (over, linha) in enumerate([(2.0, 20.5), (2.0, 20.5), (1.8, 20.5), (1.9, 19.5)]):
        sync_odds(conn, Fixa([_o(over=over, linha=linha)]), now=NOW + timedelta(minutes=15 * i))
    sync_odds(conn, Fixa([_o(over=1.9, linha=19.5)]), now=NOW + timedelta(hours=1))   # repetida: nada
    hist = [tuple(r) for r in conn.execute("SELECT line, odd_over FROM odds_history ORDER BY seen_at")]
    assert hist == [(20.5, 2.0), (20.5, 1.8), (19.5, 1.9)]


def test_historico_guarda_so_os_ultimos_dias(conn):
    from datetime import timedelta
    velho, novo = _o(over=2.0, linha=20.5), _o(over=1.9, linha=21.5)
    velho["date"], novo["date"] = "2026-11-10", NOW.date().isoformat()
    sync_odds(conn, Fixa([velho]), now=NOW - timedelta(days=30))
    sync_odds(conn, Fixa([novo]), now=NOW, historico_dias=14)
    assert [r[0] for r in conn.execute("SELECT date FROM odds_history")] == [NOW.date().isoformat()]
    assert conn.execute("SELECT COUNT(*) FROM odds").fetchone()[0] == 2   # a linha final do dia velho fica


def _jogo_ev(live=False, inicio="2026-12-04T01:00:00Z"):
    def tot(p, o, u):
        return {"key": "totals", "line_type": "main", "period": None, "outcomes": [
            {"name": "Over", "point": p, "price": o}, {"name": "Under", "point": p, "price": u}]}
    mercados = [tot(115.5, -105, -125), tot(221.5, -110, -110), tot(106.5, -110, -120),
                {"key": "spreads", "line_type": "main", "period": None, "outcomes": [
                    {"name": "ORL Magic", "point": -7.5, "price": -123}, {"name": "PHI 76ers", "point": 7.5, "price": -105}]},
                {"key": "h2h", "line_type": "main", "period": None, "outcomes": [
                    {"name": "PHI 76ers", "price": 331}, {"name": "ORL Magic", "price": -463}]},
                {"key": "totals", "line_type": "alternate", "period": None, "outcomes": []}]
    return [{"commence_time": inicio, "live": live, "home_team": "Philadelphia 76ers",
             "home_team_id": "nba:1610612755", "away_team_id": "nba:1610612753",
             "bookmakers": [{"key": "draftkings", "markets": mercados}, {"key": "outra", "markets": mercados}]}]


def test_linhas_do_jogo_da_propline(conn):
    chamadas = []
    fonte = PropLine("x", CFG["casas"], get=lambda: chamadas.append(1) or _jogo_ev())
    g = fonte.games(now=NOW)
    assert g == [{"date": "2026-12-03", "home_team_id": 1610612755, "visitor_team_id": 1610612753, "book": "draftkings",
                  "total": 221.5, "total_over": 1.909, "total_under": 1.909, "spread_home": 7.5, "spread_home_odd": 1.952,
                  "spread_away_odd": 1.813, "ml_home": 4.31, "ml_away": 1.216, "starts_at": "2026-12-04T01:00:00+00:00"}]
    assert fonte.odds(now=NOW) == [] and len(chamadas) == 1          # props e jogo: uma chamada só
    assert PropLine("x", CFG["casas"], get=lambda: _jogo_ev(live=True)).games(now=NOW) == []
    futuro = PropLine("x", CFG["casas"], get=lambda: _jogo_ev(inicio="2099-01-01T01:00:00Z"))  # a carga usa a hora real
    r = sync_odds(conn, futuro, now=NOW, registrar=False)
    assert r["games"] == 1 and conn.execute("SELECT total, spread_home FROM game_odds").fetchone()[:] == (221.5, 7.5)
