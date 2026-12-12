"""Carga feita pelo próprio site (VPS), no lugar do cron do computador.

Mesmos horários do deploy/cron.sh (horário de Brasília):
  backup        uma vez por dia, a partir das 5h (data/backup, 14 cópias)
  atualizar     a cada 15 min, das 10h às 2h59
  sync-daily    uma vez por dia, a partir das 6h
  calibracao    uma vez por dia, a partir das 7h
  previsoes     de hora em hora, das 12h às 22h

Cada tarefa roda como `nbastats <comando>` num processo separado (a memória
volta ao fim), uma de cada vez. As diárias ficam marcadas no banco
(alerts_sent, chave "tarefa:...") para não repetir depois de reiniciar.
Se a NBA bloquear a VPS, a carga falha, o aviso de dados atrasados chega pelo
Telegram e dá para voltar a carga para o PC (README, "Carga").
"""

from __future__ import annotations

import sqlite3
import subprocess
from datetime import datetime

from .metrics.alertas import in_window, mark_sent, pending

JANELA_ATUALIZAR = (10, 3)
TIMEOUT_S = {"atualizar": 600, "sync-daily": 1200, "calibracao": 1800, "previsoes": 600, "backup": 600}
ARGS = {"backup": ["backup", "--se-faltar"]}  # a VPS é a dona dos dados: cópia diária lá mesmo


def due(agora: datetime, conn: sqlite3.Connection, feitas: dict[str, str]) -> list[tuple[str, str, bool]]:
    """Tarefas que devem rodar agora: (comando, marca do horário, diária?).
    ``feitas`` guarda a última marca de cada tarefa nesta execução do site."""
    dia, h = agora.date().isoformat(), agora.hour
    cand = []
    if h >= 5:
        cand.append(("backup", dia, True))
    if h >= 6:
        cand.append(("sync-daily", dia, True))
    if h >= 7:
        cand.append(("calibracao", dia, True))
    if in_window(h, JANELA_ATUALIZAR):
        cand.append(("atualizar", f"{dia}T{h:02d}:{agora.minute // 15 * 15:02d}", False))
    if 12 <= h <= 22:
        cand.append(("previsoes", f"{dia}T{h:02d}", False))
    out = []
    for cmd, marca, diaria in cand:
        if feitas.get(cmd) == marca:
            continue
        if diaria and not pending(conn, [(f"tarefa:{cmd}:{marca}", "")]):
            feitas[cmd] = marca
            continue
        out.append((cmd, marca, diaria))
    return out


def run(cmd: str, runner=subprocess.run) -> tuple[bool, str]:
    """Roda `nbastats <cmd>`; devolve (deu certo, última linha da saída)."""
    try:
        r = runner(["nbastats", *ARGS.get(cmd, [cmd])], capture_output=True, text=True, timeout=TIMEOUT_S.get(cmd, 600))
    except subprocess.TimeoutExpired:
        return False, "tempo esgotado"
    linhas = [x for x in (r.stdout + r.stderr).splitlines() if x.strip()]
    return r.returncode == 0, (linhas[-1] if linhas else "")[:300]


def tick(agora: datetime, conn: sqlite3.Connection, feitas: dict[str, str], runner=subprocess.run) -> list[str]:
    """Uma volta do agendador: roda o que estiver devido, em ordem."""
    log = []
    for cmd, marca, diaria in due(agora, conn, feitas):
        ok, msg = run(cmd, runner)
        feitas[cmd] = marca  # mesmo com falha: tenta no próximo horário, não a cada minuto
        if ok and diaria:
            mark_sent(conn, [f"tarefa:{cmd}:{marca}"])
        log.append(f"{cmd}: {'ok' if ok else 'FALHOU'} {msg}")
    return log
