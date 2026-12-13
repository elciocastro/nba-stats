from datetime import date

import pytest

from nbastats.ingest import range_start, refresh, stale_dates, sync_range


def test_sem_carga_anterior_usa_a_janela(conn):
    assert range_start(conn, date(2026, 11, 30), 2) == "2026-11-28"


def test_carga_em_dia_mantem_a_janela(conn, source):
    sync_range(conn, source, "2026-11-27", "2026-11-30")
    assert range_start(conn, date(2026, 11, 30), 2) == "2026-11-28"


def test_carga_parada_busca_os_dias_que_faltaram(conn, source):
    """Caso real: parou em 26/11, voltou em 30/11 e o dia 27 nunca foi buscado."""
    sync_range(conn, source, "2026-11-24", "2026-11-26")
    refresh(conn, source, None, today=date(2026, 11, 30))
    start = conn.execute("SELECT json_extract(params, '$.start_date') FROM sync_log"
                         " WHERE kind = 'range' ORDER BY id DESC").fetchone()[0]
    assert start == "2026-11-25"
    jogos = [p for nome, p in source.calls if nome == "games"][-1]
    assert jogos["start_date"] == "2026-11-25" and jogos["end_date"] == "2026-11-30"


def test_carga_com_erro_nao_conta(conn, source):
    sync_range(conn, source, "2026-11-24", "2026-11-26")
    source.games = lambda **_: (_ for _ in ()).throw(RuntimeError("timeout"))
    with pytest.raises(RuntimeError):
        sync_range(conn, source, "2026-11-28", "2026-11-30")
    assert range_start(conn, date(2026, 11, 30), 2) == "2026-11-25"


def _preso(conn, gid=62600001, dia="2026-12-11"):
    """Caso real: final da Copa (fora do LeagueGameLog) lida no 3º quarto."""
    conn.execute("INSERT INTO games (id, date, season, postseason, status, home_team_id, visitor_team_id)"
                 " VALUES (?, ?, 2026, 0, '3rd Qtr', 1, 2)", (gid, dia))


def test_jogo_preso_no_meio_relê_a_agenda_do_dia(conn, source):
    _preso(conn)
    source.schedule = lambda *, date: ([{"id": 62600001, "date": date, "season": 2026, "status": "Final",
                                         "postseason": False, "home_team": {"id": 1}, "visitor_team": {"id": 2},
                                         "home_team_score": 94, "visitor_team_score": 84}]
                                       if date == "2026-12-11" else [])
    refresh(conn, source, None, today=date(2026, 12, 13))
    jogo = conn.execute("SELECT status, home_team_score, visitor_team_score FROM games"
                        " WHERE id = 62600001").fetchone()
    assert tuple(jogo) == ("Final", 94, 84)
    assert stale_dates(conn, date(2026, 12, 13)) == []


def test_dias_presos_so_os_da_ultima_semana(conn):
    _preso(conn, 1, "2026-12-11")
    _preso(conn, 2, "2026-12-01")   # velho demais
    _preso(conn, 3, "2026-12-13")   # hoje: a agenda normal já relê
    conn.execute("INSERT INTO games (id, date, season, postseason, status, home_team_id, visitor_team_id,"
                 " home_team_score, visitor_team_score) VALUES (4, '2026-12-10', 2026, 0, 'Final/OT', 1, 2, 120, 118)")
    assert stale_dates(conn, date(2026, 12, 13)) == ["2026-12-11"]
