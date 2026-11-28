"""Testes do motor. Rodar da pasta engine/:  python -m pytest -q tests

Usa as planilhas em data/800xA/brutos. O teste de tendência cria, SÓ EM MEMÓRIA, uma segunda coleta
sintética (cópia de uma real com mudanças conhecidas) para validar o check de histórico.
"""
import copy
import os
from datetime import timedelta

import pandas as pd
import pytest

from agente800xa import trend
from agente800xa.agent import analyze_client, health_index
from agente800xa.catalog import group_of, meta
from agente800xa.ingest import load_collections

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RAW = os.path.join(ROOT, "data", "800xA", "brutos")
CACHE = os.path.join(ROOT, "output", ".cache")


@pytest.fixture(scope="module")
def cols():
    cs = load_collections(RAW, cache_dir=CACHE, verbose=False)
    assert cs, "sem planilhas em data/800xA/brutos"
    return {c.client: c for c in cs}


def test_catalog_groups():
    assert group_of("System Disk Utilization, xA") == group_of("800xA Temp Disk Utilization, xA") == "disco"
    assert group_of("Audit Logon", "Security", "Policy Settings") == "sec_auditoria"
    assert group_of("KPI novo qualquer, xA", "Performance", "Computer", "Components").startswith("outros:")
    assert meta(group_of("KPI novo qualquer, xA", "Performance", "Computer", "Components"))["title"]


def test_single_collection_has_no_trend(cols):
    r = trend.compare([cols["Laplace"]], health_index)
    assert r["available"] is False and "reason" in r


def test_trend_with_two_collections(cols):
    c1 = cols["Laplace"]
    c2 = copy.deepcopy(c1)
    c2.collected_at = c1.collected_at + timedelta(days=30)
    rows = c2.rows.copy()
    # resolve: todos os erros de DNS; novo problema: disco de um computador vira Error
    rows.loc[rows.kpi.str.startswith("DNS") & rows.result.eq("Error"), "result"] = "Passed"
    disk = rows.index[(rows.kpi == "System Disk Utilization, xA") & rows.result.eq("Passed")][0]
    rows.loc[disk, "result"] = "Error"
    c2.rows = rows
    r = trend.compare([c1, c2], health_index)
    assert r["available"] and r["collections"] == 2
    assert r["new_count"] >= 1 and r["resolved_count"] >= 1
    assert any(g["group"] == "disco" for g in r["new_by_group"])
    assert any(g["group"] == "dns" for g in r["resolved_by_group"])
    assert all(x["streak"] >= 2 for x in r["recurring"])
    res = analyze_client([c1, c2])
    assert res["trend"]["available"] and res["collections_found"] == 2


def test_analysis_structure(cols):
    a = analyze_client([cols["Halliday"]])
    assert set(a["pages"]) == {"visao_geral", "saude", "riscos", "atualizacoes", "manutencao", "roadmap"}
    s = a["summary"]
    assert s["computers"] == 46 and 0 < s["health_index"] <= 100
    pri = a["pages"]["visao_geral"]["priorities"]
    assert pri and all(p["insight"] and p["action"] for p in pri)
    # redundância: dois KPIs de disco viram uma causa só
    disco = [g for g in a["groups"] if g["id"] == "disco"]
    assert len(disco) == 1 and disco[0]["n_kpis"] >= 2


# ---------------- biblioteca, contexto Word e roadmap ----------------
import shutil
import tempfile

from agente800xa import library
from agente800xa.context import read_report
from agente800xa.roadmap import PHASES


def test_word_context():
    r = read_report(os.path.join(RAW, "Cliente_Laplace_Performance_Detailed_AllResults_English.docx"))
    assert r.client == "Laplace" and r.sid == "SID67890"
    assert r.nodes.get("Number of nodes") == "13" and len(r.not_collected) == 2
    assert any(f["recommendation"] for f in r.findings)


def test_library_never_overwrites(tmp_path):
    lib = str(tmp_path / "lib")
    x = os.path.join(RAW, "Cliente_Laplace_-_todos_os_KPIs.xlsx")
    w = os.path.join(RAW, "Cliente_Laplace_Performance_Detailed_AllResults_English.docx")
    assert len(library.add_files(lib, [x, w], log=lambda *_: None, cache_dir=CACHE)) == 2
    assert library.add_files(lib, [x], log=lambda *_: None, cache_dir=CACHE) == []  # repetido: ignorado
    # mesmo nome, conteúdo diferente: guarda com sufixo, sem sobrescrever
    alt = tmp_path / "Cliente_Laplace_Performance_Detailed_AllResults_English.docx"
    shutil.copy(w, alt)
    with open(alt, "ab") as fh:
        fh.write(b"\0")
    new = library.add_files(lib, [str(alt)], log=lambda *_: None, cache_dir=CACHE)
    assert len(new) == 1 and new[0]["file"].endswith("_v2.docx")
    cs = library.collections(lib)
    assert len(cs) == 1 and cs[0]["excel"] and len(cs[0]["word"]) == 2


def test_roadmap_with_context(cols):
    ctx = read_report(os.path.join(RAW, "Cliente_Laplace_Performance_Detailed_AllResults_English.docx"))
    a = analyze_client([cols["Laplace"]], contexts=[ctx])
    rm = a["pages"]["roadmap"]
    assert [p["key"] for p in rm["phases"]] == [p[0] for p in PHASES]
    items = [i for p in rm["phases"] for i in p["items"]]
    assert items and all(i["steps"] and i["owner"] and i["window"] for i in items)
    assert any(i["id"] == "coleta" for i in items)          # nós não coletados (do Word) viram ação imediata
    assert any(i["abb"] for i in items)                      # recomendações ABB do Word anexadas
    assert a["context"]["company"]["Name of Plant"] == "Laplace Plant"
