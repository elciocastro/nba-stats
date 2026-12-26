"""Escada de linhas."""

import pytest

from nbastats.metrics import escada
from nbastats.metrics import linhas as ln

MKT = {"dist": "normal", "sd_k": 3.0, "sd_e": 0.3}
PARAMS = {"mercados": {"pts": MKT}, "escada": {"degraus": 2, "passo": {"pts": 2}}}


def _p(**kw):
    hist = [{"season": 2026, "pts": v} for v in (30, 25, 22, 28, 18, 26, 24, 21, 27, 29)] + \
           [{"season": 2025, "pts": 20} for _ in range(10)]
    p = {"player_id": 1, "proj": 25.0, "linha": 24.5, "linha_ref": False, "p_over": 0.55, "temporada_atual": 2026,
         "historico_total": hist,
         "casas": [{"casa": "draftkings", "linha": 24.5, "odd_over": 1.9, "odd_under": 1.9},
                   {"casa": "fanduel", "linha": 26.5, "odd_over": 2.3, "odd_under": 1.6}]}
    return {**p, **kw}


def test_degraus_em_volta_da_linha_e_chance_coerente_com_a_tela():
    e = escada.ladder(_p(), "pts", PARAMS)
    assert [d["linha"] for d in e] == [20.5, 22.5, 24.5, 26.5, 28.5]
    principal = next(d for d in e if d["principal"])
    assert principal["p_over"] == pytest.approx(0.55, abs=0.002)        # igual à chance mostrada na tela
    chances = [d["p_over"] for d in e]
    assert chances == sorted(chances, reverse=True)                      # linha mais alta, chance menor
    assert principal["justa_over"] == pytest.approx(1 / principal["p_over"], abs=0.01)


def test_linha_de_outra_casa_entre_os_degraus_entra():
    p = _p(casas=[{"casa": "draftkings", "linha": 24.5, "odd_over": 1.9, "odd_under": 1.9},
                  {"casa": "betmgm", "linha": 25.5, "odd_over": 2.1, "odd_under": 1.7},
                  {"casa": "pinnacle", "linha": 40.5, "odd_over": 9.0, "odd_under": 1.01}])   # fora da escada
    e = escada.ladder(p, "pts", PARAMS)
    assert [d["linha"] for d in e] == [20.5, 22.5, 24.5, 25.5, 26.5, 28.5]
    assert next(d for d in e if d["linha"] == 25.5)["casa"]["nome"] == "betmgm"


def test_taxas_de_acerto_e_odd_da_casa_no_degrau():
    e = {d["linha"]: d for d in escada.ladder(_p(), "pts", PARAMS)}
    assert e[24.5]["l10"] == 60 and e[24.5]["temporada"] == 60 and e[24.5]["l20"] == 30
    c = e[26.5]["casa"]
    assert c["nome"] == "fanduel" and c["odd_over"] == 2.3
    assert c["ev_over"] == pytest.approx(e[26.5]["p_over"] * 2.3 - 1, abs=0.001)
    assert e[22.5]["casa"] is None


def test_sem_linha_da_casa_usa_a_projecao_pura_e_nao_desce_de_meio():
    p = _p(linha=1.5, proj=1.6, linha_ref=True, casas=[])
    e = escada.ladder(p, "pts", {"mercados": {"pts": MKT}, "escada": {"degraus": 2, "passo": {"pts": 1}}})
    assert [d["linha"] for d in e] == [0.5, 1.5, 2.5, 3.5]
    assert next(d for d in e if d["principal"])["p_over"] == pytest.approx(ln.prob_over(1.6, 1.5, MKT), abs=0.001)
    assert escada.ladder(_p(proj=None), "pts", PARAMS) == []
