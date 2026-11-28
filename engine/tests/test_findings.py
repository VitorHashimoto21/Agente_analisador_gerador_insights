"""Testes das regras de análise das evidências (findings.py).

Usam dados SINTÉTICOS, com nomes de máquinas, áreas, horários e formatos diferentes dos 3 clientes da
base, para garantir que as regras valem para qualquer cliente. No fim, um teste com os dados reais.
Rodar da pasta engine/:  python -m pytest -q tests
"""
import os

import pandas as pd
import pytest

from agente800xa import findings as fx


def rows(*recs):
    """recs: (kpi, device, result, fields)."""
    return pd.DataFrame([{"client": "Teste", "kpi": k, "kpi_result": r, "device": d, "result": r, "fields": f,
                          "L2": None, "L3": None, "L4": None} for k, d, r, f in recs])


RN = "RNRP Event Logs, xA"
LOG = "Important Windows Log Events, xA"
TS = "Double Time Synchronization, xA"
RU = "ABB Software Rollups, xA"


# ---------------------------------------------------------------- 1. RNRP
def test_rnrp_switch_comum_em_um_caminho():
    nodes = ["SRV-A1", "SRV-A2", "WS-07", "WS-08"]
    rs = rows(*[(RN, n, "Error", {"RNRP node errors": f"03/02 08:1{i}:00.100 Netw_down area=5 path=0,03/02 08:1{i}:02.000 Netw_up area=5 path=0"})
                for i, n in enumerate(nodes)])
    r = fx.rnrp(rs)
    assert r and "4 nós perderam o caminho 0 da área 5" in r["text"][0]
    assert "switch" in r["action"] and "03/02 08:10–08:13" in r["action"]


def test_rnrp_formato_com_espaco_e_mes_de_um_digito():
    nodes = ["N1", "N2", "N3"]
    rs = rows(*[(RN, n, "Error", {"RNRP node errors": f"7/3 22:0{i}:10.5 Netw_down area=1 path=1"}) for i, n in enumerate(nodes)])
    r = fx.rnrp(rs)
    assert r and "07/03 22:00–22:02" in r["text"][0]


def test_rnrp_dois_caminhos_juntos_em_varios_nos_e_no_isolado():
    ev = lambda t, p: f"10/11 {t}:00.0 Netw_down area=9 path={p}"
    rs = rows(
        *[(RN, n, "Error", {"RNRP node errors": ",".join([ev("01:00", 0), ev("01:00", 1)])}) for n in ("X1", "X2", "X3")],
        (RN, "SOLO", "Error", {"RNRP node errors": ",".join([ev("05:30", 0), ev("05:30", 1)])}),
    )
    r = fx.rnrp(rs)
    txt = " ".join(r["text"])
    assert "perderam os dois caminhos da área 9 juntos" in txt
    assert "SOLO" in txt and "próprio nó" in txt


def test_rnrp_quedas_espalhadas_nao_inventam_causa_comum():
    rs = rows(*[(RN, f"H{i}", "Error", {"RNRP node errors": f"0{i + 1}/05 1{i}:00:00.0 Netw_down area=2 path=0"}) for i in range(4)])
    assert fx.rnrp(rs) is None   # nada simultâneo: fica o texto padrão do catálogo


# ---------------------------------------------------------------- 2 e 3. Log do Windows
def test_log_contagem_identica_e_passos_so_do_que_existe():
    desc = "The Foo Bar Service service terminated unexpectedly."
    rs = rows(
        (LOG, "PC-1", "Error", {"EventID": "7031", "Source": "Service Control Manager", "Count": "640", "Description": desc}),
        (LOG, "PC-2", "Error", {"Event ID": "7031", "Source": "Service Control Manager", "Count": "640", "Description": desc}),
        (LOG, "PC-3", "Error", {"Event ID": "41", "Source": "Microsoft-Windows-Kernel-Power", "Count": "3", "Type": "Critical"}),
        (LOG, "PC-4", "Error", {"Event ID": "999", "Source": "VendorX", "Count": "2"}),
    )
    r = fx.windows_log(rs)
    txt = " ".join(r["text"])
    assert "PC-1 e PC-2 têm exatamente a mesma contagem" in txt and "Foo Bar Service" in txt
    steps = " ".join(r["steps"])
    assert "Kernel-Power" in steps and "PC-3" in steps          # existe nos dados -> passo aparece
    assert "driver de vídeo" not in steps and "DCOM" not in steps   # não existe -> passo não aparece
    assert "VendorX" in steps                                    # fonte desconhecida cai em "outras"


def test_log_teto_da_coleta_nao_vira_contagem_identica():
    rs = rows(*[(LOG, n, "Error", {"Source": "DCOM", "Event ID": "10016", "Count": "2501"}) for n in ("A", "B")])
    r = fx.windows_log(rs)
    txt = " ".join(r["text"])
    assert "mesma contagem" not in txt and "limite da coleta" in txt


def test_log_concentracao():
    rs = rows(*[(LOG, f"M{i}", "Error", {"Source": "Application Error", "Count": "1"}) for i in range(9)],
              (LOG, "QUENTE", "Error", {"Source": "Application Error", "Count": "900"}))
    r = fx.windows_log(rs)
    assert any("QUENTE concentra" in t for t in r["text"]) and "QUENTE" in r["action"]


# ---------------------------------------------------------------- 4. Fonte de tempo
def test_tempo_fonte_na_internet_qualquer_servidor_publico():
    rs = rows(
        *[(TS, f"OP{i}", "Passed", {"SNTP Server Location": "pool.ntp.org,0x9"}) for i in range(3)],
        (TS, "DC1", "Passed", {"SNTP Server Location": "10.0.0.5"}),
    )
    r = fx.time_source(rs)
    assert r["assets"] == ["OP0", "OP1", "OP2"]
    assert "3 de 4 nós buscam a hora em servidor da internet (pool.ntp.org)" in r["text"][0]
    assert "10.0.0.5" in r["action"]


def test_tempo_so_fontes_internas_nao_gera_achado():
    rs = rows(*[(TS, f"N{i}", "Passed", {"SNTP Server Location": "192.168.1.10 dc01.planta.local"}) for i in range(3)])
    assert fx.time_source(rs) is None


# ---------------------------------------------------------------- 5. Rollups
def test_rollups_campanha():
    recs = []
    for n in ("S1", "S2", "S3", "S4"):
        for p in ("Pacote A 1.0-0", "Pacote B 1.0-0"):
            recs.append((RU, n, "Warning", {"Name": p, "LatestRollup": p.replace("1.0-0", "1.0-3")}))
    recs.append((RU, "S1", "Warning", {"Name": "Pacote C 2.0", "LatestRollup": "Pacote C 2.0-1"}))
    r = fx.rollups(rows(*recs))
    assert "9 pendências se resumem a 3 pacotes" in r["text"][0] and "todos os 4 nós" in r["text"][0]
    assert "Pacote A 1.0-3" in r["action"] and "Pacote C 2.0" in r["steps"][-1]


# ---------------------------------------------------------------- robustez
def test_dados_vazios_ou_estranhos_nao_quebram():
    vazio = rows()
    assert fx.analyze(vazio) == {}
    lixo = rows((RN, "Z", "Error", {"RNRP node errors": None}), (LOG, "Z", "Error", {"Count": "abc"}),
                (TS, "Z", "Passed", {}), (RU, "Z", "Warning", "não é dict"))
    fx.analyze(lixo)   # não pode levantar exceção


# ---------------------------------------------------------------- dados reais (3 clientes)
RAW = os.path.join(os.path.dirname(__file__), "..", "..", "data", "800xA", "brutos")


@pytest.mark.skipif(not os.path.isdir(RAW), reason="sem a base de referência")
def test_achados_nos_clientes_reais():
    from agente800xa.agent import analyze_client
    from agente800xa.ingest import load_collections
    cache = os.path.join(os.path.dirname(__file__), "..", "..", "output", ".cache")
    cols = {c.client: c for c in load_collections(RAW, cache_dir=cache, verbose=False)}
    lap = analyze_client([cols["Laplace"]])
    items = {i["id"]: i for ph in lap["pages"]["roadmap"]["phases"] for i in ph["items"]}
    assert "caminho 1 da área 20" in items["rnrp"]["why"]
    assert "IV-259K-01 e IV-259K-02 têm exatamente a mesma contagem" in items["eventos_log"]["why"]
    hal = analyze_client([cols["Halliday"]])
    items = {i["id"]: i for ph in hal["pages"]["roadmap"]["phases"] for i in ph["items"]}
    assert "time.windows.com" in items["tempo"]["why"]
    assert "campanha" in items["rollups"]["action"]
