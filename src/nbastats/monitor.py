"""Aviso de site fora do ar (roda no cron do computador a cada 5 min).

Duas falhas seguidas (10 min) viram um aviso; um só, até o site voltar, e
outro quando volta. Canais: notificação do Windows (computador com WSL) e
Telegram, se configurado. Também escreve no log do cron.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import urllib.request
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

POWERSHELL = "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"


def checar(url: str, abrir=urllib.request.urlopen, timeout: float = 20) -> str | None:
    """None se o site respondeu bem; senão, o motivo."""
    try:
        with abrir(urllib.request.Request(url, headers={"User-Agent": "nbastats-monitor"}), timeout=timeout) as r:
            return None if r.status == 200 else f"HTTP {r.status}"
    except urllib.error.HTTPError as e:
        return f"HTTP {e.code}"
    except Exception as e:  # noqa: BLE001 - DNS, conexão recusada, timeout, certificado...
        return type(e).__name__ + (f": {e.reason}" if getattr(e, "reason", None) else "")


def passo(estado: dict[str, Any], motivo: str | None, agora: str,
          falhas_para_avisar: int = 2) -> tuple[dict[str, Any], str | None]:
    """Atualiza o estado com o resultado da checagem; devolve a mensagem a enviar (ou None)."""
    e = {"falhas": 0, "fora_desde": None, "avisado": False, **estado}
    if motivo is None:
        msg = f"✅ Site de volta (fora desde {e['fora_desde']})." if e["avisado"] else None
        return {"falhas": 0, "fora_desde": None, "avisado": False}, msg
    e["falhas"] += 1
    e["fora_desde"] = e["fora_desde"] or agora
    if e["falhas"] >= falhas_para_avisar and not e["avisado"]:
        e["avisado"] = True
        return e, f"🔴 Site fora do ar desde {e['fora_desde']}: {motivo}"
    return e, None


def avisar_windows(texto: str) -> bool:
    exe = POWERSHELL if Path(POWERSHELL).exists() else shutil.which("powershell.exe")
    if not exe:
        return False
    t = texto.replace("'", "''")
    cmd = ("Add-Type -AssemblyName System.Windows.Forms; $n = New-Object System.Windows.Forms.NotifyIcon;"
           " $n.Icon = [System.Drawing.SystemIcons]::Warning; $n.Visible = $true;"
           f" $n.ShowBalloonTip(15000, 'Garrafão', '{t}', 'Warning'); Start-Sleep 16; $n.Dispose()")
    try:  # não espera a notificação sumir
        subprocess.Popen([exe, "-NoProfile", "-WindowStyle", "Hidden", "-Command", cmd],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return True
    except OSError:
        return False


def avisar(texto: str) -> list[str]:
    canais = []
    if avisar_windows(texto):
        canais.append("windows")
    if os.getenv("NBASTATS_TELEGRAM_TOKEN") and os.getenv("NBASTATS_TELEGRAM_CHAT"):
        from . import notificar
        try:
            notificar.enviar(texto)
            canais.append("telegram")
        except Exception:  # noqa: BLE001
            pass
    return canais


def monitorar(url: str, arquivo: str | Path, checar_fn: Callable[[str], str | None] = checar,
              avisar_fn: Callable[[str], list[str]] = avisar) -> dict[str, Any]:
    p = Path(arquivo)
    try:
        estado = json.loads(p.read_text())
    except (OSError, ValueError):
        estado = {}
    motivo = checar_fn(url)
    agora = datetime.now(timezone.utc).astimezone().strftime("%d/%m %H:%M")
    estado, msg = passo(estado, motivo, agora)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(estado))
    return {"ok": motivo is None, "motivo": motivo, "mensagem": msg, "canais": avisar_fn(msg) if msg else []}
