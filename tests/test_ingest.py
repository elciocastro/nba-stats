import pytest
from conftest import GAMES, STATS

from nbastats.ingest import sync_range, sync_schedule, sync_season
from nbastats.ingest.sync import parse_minutes
from nbastats.metrics import boxscore


def _count(conn, table):
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


@pytest.mark.parametrize("raw,expected", [("34:30", 34.5), ("34", 34.0), ("", 0.0), (None, 0.0), ("x", 0.0)])
def test_parse_minutes(raw, expected):
    assert parse_minutes(raw) == expected


def test_sync_season_carrega_tudo(conn, source):
    result = sync_season(conn, source, 2026)
    assert result == {"games": 3, "stats": 10, "players": 0}
    assert _count(conn, "teams") == 2
    assert _count(conn, "players") == 4
    assert ("games", {"season": 2026}) in source.calls


def test_sync_e_idempotente(conn, source):
    sync_season(conn, source, 2026)
    sync_season(conn, source, 2026)
    assert _count(conn, "games") == 3
    assert _count(conn, "player_game_stats") == 10
    assert _count(conn, "sync_log") == 2


def test_sync_atualiza_linha_existente(conn, source):
    sync_season(conn, source, 2026)
    source.games = lambda **_: [{"id": 100, "date": "2026-11-01", "season": 2026,
                                 "status": "Final", "home_team_score": 120,
                                 "visitor_team_score": 100}]
    sync_range(conn, source, "2026-11-01", "2026-11-01")
    assert conn.execute("SELECT home_team_score FROM games WHERE id=100").fetchone()[0] == 120


def test_falha_fica_no_log(conn, source):
    def boom(**_):
        raise RuntimeError("api fora")

    source.stats = boom
    with pytest.raises(RuntimeError):
        sync_season(conn, source, 2026)
    row = conn.execute("SELECT status, error FROM sync_log").fetchone()
    assert row["status"] == "error" and "api fora" in row["error"]


def test_perfil_vazio_nao_apaga_o_existente(conn, source):
    sync_season(conn, source, 2026)
    sem_posicao = {**STATS[0], "player": {"id": 1, "first_name": "Novato", "last_name": "Sobe"}}
    source.stats = lambda **_: [sem_posicao]
    sync_season(conn, source, 2026)
    row = conn.execute("SELECT position, draft_year FROM players WHERE id = 1").fetchone()
    assert (row["position"], row["draft_year"]) == ("G", 2025)


def test_agenda_grava_jogo_futuro(conn, source):
    sync_season(conn, source, 2026)
    assert sync_schedule(conn, source, ["2026-11-07"]) == {"games": 1, "stats": 0}
    row = conn.execute("SELECT status, home_team_score FROM games WHERE id = 103").fetchone()
    assert (row["status"], row["home_team_score"]) == ("7:30 pm ET", None)
    assert conn.execute("SELECT kind FROM sync_log ORDER BY id DESC").fetchone()[0] == "schedule"
    # o box score continua no último jogo disputado, não no agendado
    assert boxscore(conn, "GSW", "CHI")["jogo"]["id"] == 102


def test_agenda_nao_apaga_placar_final(conn, source):
    sync_season(conn, source, 2026)
    source.schedule = lambda *, date: [{**GAMES[0], "home_team_score": None,
                                       "visitor_team_score": None}]
    sync_schedule(conn, source, ["2026-11-01"])
    assert conn.execute("SELECT home_team_score FROM games WHERE id = 100").fetchone()[0] == 110


def test_jogo_sem_jogadores_espera_a_proxima_carga(conn, source):
    """Logo depois do fim, o log dos times já vem fechado e o dos jogadores não
    (visto em 05/12/2026): o jogo só entra quando os jogadores vierem juntos."""
    from conftest import STATS
    so_dois = [s for s in STATS if s["game"]["id"] != 102]
    source.stats = lambda **_: so_dois
    r = sync_range(conn, source, "2026-11-01", "2026-11-10")
    assert r["games"] == 2 and conn.execute("SELECT COUNT(*) FROM games WHERE id = 102").fetchone()[0] == 0
    source.stats = lambda **_: list(STATS)                        # na carga seguinte, vêm os jogadores
    assert sync_range(conn, source, "2026-11-01", "2026-11-10")["games"] == 3
