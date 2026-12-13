"""Total e handicap do jogo como contexto."""

from datetime import datetime, timezone

from nbastats.metrics import alertas as al
from nbastats.metrics import jogo_linhas as jl

NOW = datetime(2026, 12, 3, 20, tzinfo=timezone.utc)
CFG = {"casas": ["draftkings", "fanduel"], "idade_max_min": 90, "total_alto_pts": 6}


def _ins(conn, book, total, spread, upd="2026-12-03T19:45:00+00:00"):
    conn.execute("INSERT INTO game_odds (id, date, home_team_id, visitor_team_id, book, total, spread_home, starts_at,"
                 " updated_at) VALUES (?, '2026-12-03', 1, 2, ?, ?, ?, '2026-12-04T01:00:00+00:00', ?)",
                 (book, book, total, spread, upd))


def test_casa_preferida_e_linha_velha(conn):
    _ins(conn, "fanduel", 222.5, 8.5)
    _ins(conn, "draftkings", 221.5, 7.5, upd="2026-12-03T10:00:00+00:00")   # velha
    r = jl.game_lines(conn, "2026-12-03", CFG, NOW)
    assert r[(1, 2)]["book"] == "fanduel"


def test_leitura_da_linha():
    linha = {"book": "draftkings", "total": 236.5, "spread_home": 7.5, "ml_home": 4.3, "ml_away": 1.22}
    c = jl.context(linha, "PHI", "ORL", -2.0, 228.0, CFG)
    assert c["total_nivel"] == "alto" and c["total_vs_media"] == 8.5
    assert c["favorito"] == "ORL" and c["margem"] == 7.5 and c["dif_modelo"] == 5.5
    assert (c["pts_casa"], c["pts_fora"]) == (114.5, 122.0)
    assert jl.context({**linha, "total": 220.0, "spread_home": -3}, "PHI", "ORL", None, 228.0, CFG)["total_nivel"] == "baixo"
    assert jl.context(None, "A", "B", 1, 220, CFG) is None


def test_resumo_mostra_total_e_handicap():
    cards = [{"fora": "ORL", "casa": "PHI", "status": "7:30 pm ET", "desfalques": {},
              "linhas_jogo": {"total": 236.5, "total_nivel": "alto", "favorito": "ORL", "margem": 7.5}}]
    jogos = al.summary_blocks("2026-12-03", cards, {}, None)[0]
    assert "• 21h30 ORL @ PHI · total 236.5 (alto), casa: ORL -7.5" in jogos
