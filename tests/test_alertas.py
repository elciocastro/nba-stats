import io
import json

import pytest

from nbastats import notificar
from nbastats.metrics import alertas as al

FAVS = {"jogador": [{"entity_id": 7}], "time": [{"entity_id": 99}], "jogo": []}


def test_alerta_de_lesao_so_de_favoritos():
    def ch(tipo, pid, nome, time, antes, agora, motivo=None):
        return {"tipo": tipo, "player_id": pid, "jogador": nome, "time": time, "antes": antes, "agora": agora, "motivo": motivo}
    changes = [ch("entrou", 7, "Ana", "AAA", None, "Out", "joelho"),
               ch("entrou", 8, "Beto", "BBB", None, "Out"),
               ch("piorou", 9, "Caio", "CCC", "Probable", "Questionable"),
               {"tipo": "saiu", "player_id": 7, "jogador": "Ana", "time": "AAA", "antes": "Out", "agora": None, "motivo": None}]
    out = al.injury_alerts(changes, FAVS, {"CCC": 99}, {}, "2026-11-15")
    textos = [t for _, t in out]
    assert len(out) == 3 and "Ana (AAA): Out" in textos[0] and "Caio" in textos[1] and "saiu" in textos[2]
    assert len(al.injury_alerts(changes, FAVS, {}, {"so_favoritos": False}, "2026-11-15")) == 4


def test_alerta_de_valor():
    opps = [{"player_id": 7, "jogador": "Ana", "time": "AAA", "adversario": "BBB", "mercado": "pts", "linha": 20.5,
             "linha_ref": False, "lado": "over", "chance": 0.6, "ev": 0.08, "proj": 23.1},
            {"player_id": 7, "jogador": "Ana", "time": "AAA", "adversario": "BBB", "mercado": "reb", "linha": 5.5,
             "linha_ref": False, "lado": "under", "chance": 0.55, "ev": 0.01, "proj": 5.0},
            {"player_id": 8, "jogador": "Beto", "time": "BBB", "adversario": "AAA", "mercado": "pts", "linha": 10.5,
             "linha_ref": False, "lado": "over", "chance": 0.7, "ev": 0.2, "proj": 13.0}]
    out = al.value_alerts(opps, FAVS, {"ev_minimo": 0.05}, "2026-11-15")
    assert len(out) == 1 and "over 20.5 pontos" in out[0][1] and "+8.0%" in out[0][1]


def test_nao_repete(conn):
    alerts = [("a", "x"), ("b", "y"), ("a", "x")]
    assert al.pending(conn, alerts) == [("a", "x"), ("b", "y")]
    al.mark_sent(conn, ["a"])
    assert al.pending(conn, alerts) == [("b", "y")]


def test_resumo_do_dia():
    cards = [{"fora": "AAA", "casa": "BBB", "status": "7:30 pm ET", "favorito": "BBB", "margem": 6.2,
              "desfalques": {"fora": ["Ana"], "casa": []}}]
    opps = {"com_odd": [], "sem_odd": [{"jogador": "Caio", "lado": "over", "linha": 20.5, "linha_ref": True,
                                         "mercado": "pra", "chance": 0.66, "ev": None}]}
    jogos, esc, pal = al.summary_blocks("2026-11-15", cards, opps, "Dados desatualizados")
    assert "15/11 · 1 jogo" in jogos and "• 21h30 AAA @ BBB · BBB favorito por 6" in jogos and "⚠ Dados" in jogos
    assert "AAA @ BBB\n   AAA: fora Ana" in esc
    assert "• Caio: over 20.5 (linha ref.) PRA · chance 66%" in pal
    assert al.summary_blocks("2026-11-15", [], {}, None) == ["🏀 NBA 15/11: sem jogos hoje."]
    assert "AAA: fora Ana" in al.daily_summary("2026-11-15", cards, opps, None)   # tudo numa mensagem


def test_escalacoes_por_status():
    assert al._desfalques(["Bia (Questionable)", "Ana (Out)", "Caio (Doubtful)", "Davi"]) == \
        {"fora": ["Ana", "Davi"], "dúvida": ["Bia", "Caio"]}
    assert al._hora_brt("10:00 pm ET") == "0h00" and al._hora_brt("Final") == "Final"


def test_telegram(monkeypatch):
    monkeypatch.delenv("NBASTATS_TELEGRAM_TOKEN", raising=False)
    with pytest.raises(notificar.NaoConfigurado):
        notificar.enviar("oi")
    monkeypatch.setenv("NBASTATS_TELEGRAM_TOKEN", "t")
    monkeypatch.setenv("NBASTATS_TELEGRAM_CHAT", "c")
    sent = []

    class Resp(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def opener(req, timeout):
        sent.append(json.loads(req.data))
        return Resp(b'{"ok": true}')
    assert notificar.enviar("a\n" * 3000, opener=opener) == 2 and sent[0]["chat_id"] == "c"
    assert all(len(p) <= notificar.LIMITE for p in notificar.partes("x" * 10 + "\n" + "y" * 5000))


def test_alertas_ao_vivo():
    jogo = {"status": 2, "fora": "AAA", "casa": "BBB", "placar_fora": 50, "placar_casa": 48}
    p = {"player_id": 7, "jogador": "Ana", "alvo": 20.5, "linha_ref": False, "atual": 15, "minutos": 20,
         "final": 24.0, "chance": 0.8, "status": "a caminho"}
    live = {"pts": [{**jogo, "jogadores": [p, {**p, "player_id": 8, "jogador": "Beto"},
                                           {**p, "status": "bateu", "atual": 21}]}],
            "reb": [{**jogo, "status": 3, "jogadores": [p]}]}
    out = al.live_alerts(live, FAVS, {}, "2026-11-15")
    assert [k.split(":")[-1] for k, _ in out] == ["caminho", "bateu"]
    assert "a caminho de 20.5 pontos" in out[0][1] and "chance 80%" in out[0][1]
    assert al.live_alerts(live, FAVS, {"ao_vivo_chance_min": 0.9}, "x")[0][0].endswith("bateu")
    assert al.live_alerts(live, FAVS, {"ao_vivo": False}, "x") == []


def test_grupo_da_configuracao_vale_mais_que_o_env(monkeypatch):
    monkeypatch.setenv("NBASTATS_TELEGRAM_TOKEN", "t")
    monkeypatch.setenv("NBASTATS_TELEGRAM_CHAT", "do-env")
    assert notificar.telegram_config("-1001") == ("t", "-1001")
    assert notificar.telegram_config("") == ("t", "do-env")
    monkeypatch.delenv("NBASTATS_TELEGRAM_CHAT")
    with pytest.raises(notificar.NaoConfigurado):
        notificar.telegram_config(None)


def test_procura_grupos(monkeypatch):
    monkeypatch.setenv("NBASTATS_TELEGRAM_TOKEN", "t")
    upd = {"ok": True, "result": [
        {"message": {"chat": {"id": -1001, "type": "supergroup", "title": "Garrafão"}}},
        {"my_chat_member": {"chat": {"id": -1001, "type": "supergroup", "title": "Garrafão"}}},
        {"message": {"chat": {"id": 55, "type": "private", "first_name": "Ana"}}}]}

    class Resp(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): return False
    assert notificar.grupos(opener=lambda url, timeout: Resp(json.dumps(upd).encode())) == [
        {"id": "-1001", "titulo": "Garrafão", "tipo": "grupo"}, {"id": "55", "titulo": "Ana", "tipo": "privado"}]


@pytest.mark.parametrize("hora,dentro", [(11, False), (12, True), (23, True), (0, True), (2, True), (3, False)])
def test_janela_vira_a_meia_noite(hora, dentro):
    assert al.in_window(hora, [12, 3]) is dentro
    assert al.in_window(hora, [10, 20]) is (10 <= hora < 20)


def test_rodada_do_site(conn, monkeypatch):
    from datetime import datetime
    enviados = []
    monkeypatch.setattr(al, "compose_summary_blocks", lambda c, d, cfg: [f"resumo {d}"])
    novos = [[("k1", "alerta 1")], []]
    monkeypatch.setattr(al, "compose_alerts", lambda c, d, cfg: novos.pop(0) if novos else [])
    cfg = {"habilitado": True, "resumo_hora": 17, "janela": [12, 3]}
    assert al.round_trip(conn, {**cfg, "habilitado": False}, datetime(2026, 12, 8, 18), "2026-12-08", enviados.append) \
        == {"alertas": 0, "resumo": False} and not enviados
    r = al.round_trip(conn, cfg, datetime(2026, 12, 8, 16), "2026-12-08", enviados.append)   # antes das 17h: só alertas
    assert r == {"alertas": 1, "resumo": False} and enviados == ["alerta 1"]
    r = al.round_trip(conn, cfg, datetime(2026, 12, 8, 17, 5), "2026-12-08", enviados.append)
    assert r["resumo"] and enviados[-1] == "resumo 2026-12-08"
    al.round_trip(conn, cfg, datetime(2026, 12, 8, 17, 20), "2026-12-08", enviados.append)    # resumo uma vez por dia
    assert enviados.count("resumo 2026-12-08") == 1
    assert al.round_trip(conn, cfg, datetime(2026, 12, 9, 4), "2026-12-09", enviados.append) == {"alertas": 0, "resumo": False}


def test_aviso_de_dados_atrasados(conn):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    brt = ZoneInfo("America/Sao_Paulo")
    cfg = {"aviso_carga_horas": 2, "janela_carga": [10, 3]}
    enviados = []
    ultima = "2026-12-11T04:15:14+00:00"                               # 01:15 em Brasília
    check = lambda h, m=0, last=ultima, c=cfg: al.stale_check(  # noqa: E731
        conn, c, datetime(2026, 12, 11, h, m, tzinfo=brt), last, enviados.append)
    assert check(1, 30) is None                                       # carga recente
    assert check(8) is None and check(11) is None                     # fora do horário / começo do dia
    assert check(12, 5) == "atrasada" and "desde 11/12 01:15" in enviados[-1]
    assert check(14) is None and len(enviados) == 1                   # um aviso por parada
    assert check(17, 35, "2026-12-11T20:30:17+00:00") == "voltou" and enviados[-1].startswith("✅")
    assert check(17, 50, "2026-12-11T20:45:00+00:00") is None and len(enviados) == 2
    assert check(14, 0, ultima, {**cfg, "aviso_carga_horas": 0}) is None   # desligado


def test_procura_conversa_privada(monkeypatch):
    monkeypatch.setenv("NBASTATS_TELEGRAM_TOKEN", "t")
    upd = {"ok": True, "result": [{"message": {"chat": {"id": 55, "type": "private", "first_name": "Ana", "last_name": "B"}}}]}

    class Resp(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): return False
    assert notificar.grupos(opener=lambda url, timeout: Resp(json.dumps(upd).encode())) == [
        {"id": "55", "titulo": "Ana B", "tipo": "privado"}]


def test_aviso_das_apostas(conn):
    base = {"jogador": "A B", "lado": "over", "linha": 24.5, "mercado": "pts", "odd": 1.9, "unidades": 1, "atual": 25,
            "placar": "BBB 75 x 80 AAA", "periodo": 3, "relogio_seg": 125, "jogo_status": 2}
    rows = [{**base, "id": 1, "estado": "ganhou"}, {**base, "id": 2, "estado": "ao vivo"},
            {**base, "id": 3, "estado": "devolvida", "jogo_status": 3}]
    msgs = al.bet_alerts(rows)
    assert [k for k, _ in msgs] == ["aposta:1", "aposta:3"]
    assert "Ganhou: A B over 24.5 pontos @ 1.90 (1u) · fez 25, 3º quarto, 2:05" in msgs[0][1]
    enviados = []
    assert al.bets_round(conn, {}, rows, enviados.append) == 2
    assert al.bets_round(conn, {}, rows, enviados.append) == 0 and len(enviados) == 1   # não repete
    assert al.bets_round(conn, {"apostas_ao_vivo": False}, [{**base, "id": 9, "estado": "perdeu"}], enviados.append) == 0


def test_resumo_com_tendencias():
    t = [{"frase": "Sengun passou de 9,5 rebotes em 9 dos últimos 10 jogos", "odd": 1.9}]
    txt = al.daily_summary("2026-12-12", [{"fora": "MIA", "casa": "HOU"}], {}, None, 5, t)
    assert "📈 Tendências do dia\n\n• Sengun passou de 9,5 rebotes em 9 dos últimos 10 jogos (odd 1.90)" in txt
