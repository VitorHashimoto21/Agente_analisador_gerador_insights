"""Testes do relatório executivo em PDF (report.py): sempre UMA página, com as 4 seções, para qualquer cliente.
Rodar da pasta engine/:  python -m pytest -q tests
"""
import os
import re

import pytest

from agente800xa import report

SECTIONS = ["Estado da planta", "Indicadores de sa", "Principais riscos", "Recomenda"]


def pages(path) -> int:
    data = open(path, "rb").read()
    return len(re.findall(rb"/Type\s*/Page[^s]", data))


def fake_analysis(n_themes=8, n_items=40, long_text=False, context=True):
    txt = ("Texto muito longo com símbolos → ≥ ✦ “aspas” e acentuação çãõ. " * (12 if long_text else 1)).strip()
    item = lambda i, ph: {"order": i, "title": f"Ação {i} {txt[:120]}", "level": ["crítica", "alta", "média", "baixa"][i % 4],
                          "phase": ph, "action": txt, "owner": "TI/OT do cliente", "effort": "baixo"}
    return {
        "client": "Cliente Teste", "collected_at": "2027-03-05T10:00:00",
        "summary": {"health_index": 81.2, "computers": 120, "controllers": 40, "assets_with_issues": 90, "critical_assets": 12,
                    "errors": 12345, "warnings": 678, "groups": 33, "obsolete_assets": 7},
        "context": {"company": {"Name of Plant": "Planta X"}, "nodes": {"Number of nodes": "160", "Analyzed nodes": "150",
                                                                        "Devices not collected": "10"}} if context else None,
        "predictive": {"text": txt},
        "pages": {
            "visao_geral": {"headline": txt, "themes": [{"theme": f"Tema {k}", "health": 40 + 7 * k, "errors": k, "warnings": k,
                                                          "assets_affected": k, "top_group": txt[:200]} for k in range(n_themes)],
                            "priorities": [{"title": f"Risco {k} {txt[:150]}", "level": "crítica", "insight": txt, "impact": txt,
                                            "affected_assets": 10, "assets_checked": 20, "scope": "ativos"} for k in range(9)]},
            "roadmap": {"phases": [{"key": "agora", "items": [item(i, "agora") for i in range(1, n_items // 2)]},
                                   {"key": "planejar", "items": [item(i, "planejar") for i in range(n_items // 2, n_items)]}]},
        },
    }


def test_textos_enormes_continuam_em_uma_pagina(tmp_path):
    p = report.build(fake_analysis(n_themes=12, long_text=True), str(tmp_path / "grande.pdf"))
    assert pages(p) == 1


def test_analise_quase_vazia_nao_quebra(tmp_path):
    a = {"client": "Vazio", "summary": {"health_index": 100}, "pages": {}}
    p = report.build(a, str(tmp_path / "vazio.pdf"))
    assert pages(p) == 1


def test_estado_da_saude_segue_os_limites_do_app():
    assert report.health_state(95)[0] == "Bom"
    assert report.health_state(80)[0] == "Atenção"
    assert report.health_state(60)[0] == "Crítico"


def test_texto_fora_do_padrao_do_pdf_e_trocado():
    assert report._t("a → b ≥ c ✦ <x>") == "a -&gt; b &gt;= c  &lt;x&gt;"


RAW = os.path.join(os.path.dirname(__file__), "..", "..", "data", "800xA", "brutos")


@pytest.mark.skipif(not os.path.isdir(RAW), reason="sem a base de referência")
def test_relatorio_dos_clientes_reais(tmp_path):
    from agente800xa.agent import analyze_client
    from agente800xa.ingest import load_collections
    cache = os.path.join(os.path.dirname(__file__), "..", "..", "output", ".cache")
    for c in load_collections(RAW, cache_dir=cache, verbose=False):
        p = report.build(analyze_client([c]), str(tmp_path / f"{c.client}.pdf"))
        assert pages(p) == 1 and os.path.getsize(p) > 2000
