"""Aviso de site fora do ar."""

import json
import urllib.error

from nbastats import monitor as mo


def test_avisa_uma_vez_depois_de_duas_falhas_e_quando_volta():
    e, msg = mo.passo({}, None, "05/12 10:00")
    assert msg is None and e["falhas"] == 0
    e, msg = mo.passo(e, "HTTP 502", "05/12 10:05")          # uma falha: pode ser um reinício
    assert msg is None and e["falhas"] == 1
    e, msg = mo.passo(e, "HTTP 502", "05/12 10:10")
    assert msg == "🔴 Site fora do ar desde 05/12 10:05: HTTP 502"
    e, msg = mo.passo(e, "timeout", "05/12 10:15")            # continua fora: não repete
    assert msg is None and e["avisado"]
    e, msg = mo.passo(e, None, "05/12 10:20")
    assert msg == "✅ Site de volta (fora desde 05/12 10:05)." and e == {"falhas": 0, "fora_desde": None, "avisado": False}
    e, msg = mo.passo({"falhas": 1, "fora_desde": "x", "avisado": False}, None, "y")  # falha solta: sem aviso
    assert msg is None


class _Resp:
    def __init__(self, status):
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_checar():
    assert mo.checar("http://site", abrir=lambda req, timeout: _Resp(200)) is None

    def erro(req, timeout):
        raise urllib.error.HTTPError("u", 503, "x", {}, None)
    assert mo.checar("http://site", abrir=erro) == "HTTP 503"

    def sem_rede(req, timeout):
        raise urllib.error.URLError("Name or service not known")
    assert mo.checar("http://site", abrir=sem_rede) == "URLError: Name or service not known"


def test_monitorar_guarda_o_estado(tmp_path):
    f, enviados = tmp_path / "m.json", []
    avisar = lambda t: enviados.append(t) or ["teste"]  # noqa: E731
    for motivo in ("HTTP 502", "HTTP 502", None):
        r = mo.monitorar("u", f, checar_fn=lambda u, m=motivo: m, avisar_fn=avisar)
    assert r["ok"] and len(enviados) == 2 and enviados[0].startswith("🔴") and enviados[1].startswith("✅")
    assert json.loads(f.read_text())["falhas"] == 0
