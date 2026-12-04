from datetime import date

import pytest

from nbastats.ingest import range_start, refresh, sync_range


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
