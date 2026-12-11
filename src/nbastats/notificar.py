"""Envio pelo Telegram (Bot API, só biblioteca padrão). Token e chat no .env."""

from __future__ import annotations

import json
import os
import urllib.request

LIMITE = 4000  # o Telegram aceita até 4096 caracteres por mensagem


class NaoConfigurado(Exception):
    pass


def telegram_config(chat: str | None = None) -> tuple[str, str]:
    """Token só do .env (é a senha do bot); o chat (grupo) vem da configuração
    (Administração → Alertas) ou, sem ela, do .env."""
    token = os.getenv("NBASTATS_TELEGRAM_TOKEN", "").strip()
    chat = str(chat or os.getenv("NBASTATS_TELEGRAM_CHAT", "")).strip()
    if not token:
        raise NaoConfigurado("Falta NBASTATS_TELEGRAM_TOKEN no .env.")
    if not chat:
        raise NaoConfigurado("Falta o grupo do Telegram (Administração → Alertas).")
    return token, chat


def partes(texto: str, limite: int = LIMITE) -> list[str]:
    """Quebra em mensagens menores, nas linhas."""
    out, cur = [], ""
    for line in texto.splitlines():
        if len(cur) + len(line) + 1 > limite and cur:
            out.append(cur)
            cur = ""
        cur = f"{cur}\n{line}" if cur else line[:limite]
    return out + ([cur] if cur else [])


def enviar(texto: str, opener=urllib.request.urlopen, chat: str | None = None) -> int:
    token, chat = telegram_config(chat)
    n = 0
    for p in partes(texto):
        req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage",
                                     data=json.dumps({"chat_id": chat, "text": p, "disable_web_page_preview": True}).encode(),
                                     headers={"Content-Type": "application/json"})
        with opener(req, timeout=20) as r:
            if json.loads(r.read() or b"{}").get("ok") is not True:
                raise RuntimeError("Telegram recusou a mensagem.")
        n += 1
    return n


def grupos(opener=urllib.request.urlopen) -> list[dict[str, object]]:
    """Grupos e conversas privadas em que o bot recebeu mensagem nas últimas
    24 h (o Telegram só guarda isso): para achar o número sem procurar na mão."""
    token, _ = telegram_config("-")
    with opener(f"https://api.telegram.org/bot{token}/getUpdates", timeout=20) as r:
        data = json.load(r)
    out: dict[int, dict[str, object]] = {}
    for u in data.get("result", []):
        for k in ("message", "my_chat_member", "channel_post"):
            c = (u.get(k) or {}).get("chat")
            if c and c.get("type") in ("group", "supergroup", "channel"):
                out[c["id"]] = {"id": str(c["id"]), "titulo": c.get("title") or "", "tipo": "grupo"}
            elif c and c.get("type") == "private":
                nome = " ".join(x for x in (c.get("first_name"), c.get("last_name")) if x)
                out[c["id"]] = {"id": str(c["id"]), "titulo": nome or c.get("username") or "", "tipo": "privado"}
    return list(out.values())
