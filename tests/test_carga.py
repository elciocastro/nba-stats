"""Carga feita pelo site na VPS (nbastats/carga.py)."""

import subprocess
from datetime import datetime

from nbastats import carga


def _r(code=0, out="OK"):
    return subprocess.CompletedProcess([], code, out, "")


def test_horarios_iguais_ao_cron(conn):
    feitas = {}
    cmds = lambda h, m=0: [c for c, _, _ in carga.due(datetime(2026, 12, 11, h, m), conn, feitas)]  # noqa: E731
    assert cmds(4) == []                                             # madrugada: nada
    assert cmds(5, 2) == ["backup"]
    assert cmds(6, 1) == ["backup", "sync-daily"]
    assert cmds(10) == ["backup", "sync-daily", "calibracao", "atualizar"]
    assert cmds(13, 20) == ["backup", "sync-daily", "calibracao", "atualizar", "previsoes"]
    assert cmds(1, 5) == ["atualizar"]                              # 1h do dia seguinte: só a carga


def test_roda_uma_vez_por_horario_e_diaria_sobrevive_ao_reinicio(conn):
    rodou = []
    runner = lambda args, **kw: rodou.append(" ".join(args[1:])) or _r()  # noqa: E731
    feitas = {}
    carga.tick(datetime(2026, 12, 11, 13, 1), conn, feitas, runner)
    assert rodou == ["backup --se-faltar", "sync-daily", "calibracao", "atualizar", "previsoes"]
    carga.tick(datetime(2026, 12, 11, 13, 7), conn, feitas, runner)   # mesmo quarto de hora: nada
    assert len(rodou) == 5
    carga.tick(datetime(2026, 12, 11, 13, 16), conn, feitas, runner)  # próximo quarto de hora
    assert rodou[-1] == "atualizar" and len(rodou) == 6
    carga.tick(datetime(2026, 12, 11, 13, 31), conn, {}, runner)      # site reiniciou: diárias não repetem
    assert rodou[6:] == ["atualizar", "previsoes"]


def test_falha_registra_e_tenta_no_proximo_horario(conn):
    feitas = {}
    log = carga.tick(datetime(2026, 12, 11, 14, 0), conn, feitas, lambda a, **k: _r(1, "erro: 403"))
    assert any("FALHOU erro: 403" in x for x in log)
    # diária que falhou não fica marcada: na próxima subida do site tenta de novo
    assert [c for c, _, _ in carga.due(datetime(2026, 12, 11, 14, 5), conn, {})][:3] == ["backup", "sync-daily", "calibracao"]

    def lento(args, **kw):
        raise subprocess.TimeoutExpired(args, 1)
    assert carga.run("atualizar", lento) == (False, "tempo esgotado")
