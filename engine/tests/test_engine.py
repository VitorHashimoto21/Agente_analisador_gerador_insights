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


# ---------------- IA generativa (cliente simulado) e memória ----------------
import json as _json
import re as _re
from types import SimpleNamespace

from agente800xa import genai, memory


class FakeLLM:
    """Imita OllamaClient.messages.create devolvendo JSON no formato pedido."""
    def __init__(self):
        self.messages = self
        self.prompts = []

    def create(self, model, max_tokens, system, messages):
        txt = messages[0]["content"]
        self.prompts.append(txt)
        body = _json.loads(txt.split("DADOS:\n", 1)[1])
        if "causas" in body:
            out = {"causas": {c["id"]: {"insight": f"IA: {c['titulo']} afeta {c['ativos_afetados']} ativos.",
                                        "por_que_importa": "impacto", "acao_imediata": "agir", "como_fazer": ["a", "b", "c"],
                                        "risco_se_nao_agir": "risco", "confianca": "alta"} for c in body["causas"]}}
        else:
            out = {"resumo_executivo": "Resumo IA.", "roadmap_intro": "Intro IA.", "destaques": ["x"]}
        return SimpleNamespace(content=[SimpleNamespace(text="```json\n" + _json.dumps(out, ensure_ascii=False) + "\n```")])


def test_genai_enrich_and_memory(cols, tmp_path):
    kdir = str(tmp_path / "conhecimento")
    a = analyze_client([cols["Laplace"]])
    memory.record_feedback(kdir, "Laplace", "dns", "down", "o passo de flushdns não se aplica aqui")
    ids = [i["id"] for ph in a["pages"]["roadmap"]["phases"] for i in ph["items"]]
    les = memory.lessons(kdir, ids, "Laplace", "2026-11-01")
    assert "dns" in les and "não se aplica" in les["dns"]["feedback"][0]
    fake = FakeLLM()
    root = str(tmp_path)
    out = genai.enrich(a, root, str(tmp_path / "cache"), les, log=lambda *_: None, client=fake)
    assert out["genai"]["available"] and out["genai"]["summary"] == "Resumo IA."
    items = [i for ph in out["pages"]["roadmap"]["phases"] for i in ph["items"]]
    assert all(i.get("ai", {}).get("insight", "").startswith("IA:") for i in items)
    assert any("não se aplica" in p for p in fake.prompts)          # feedback chegou ao prompt
    n_calls = len(fake.prompts)
    genai.enrich(analyze_client([cols["Laplace"]]), root, str(tmp_path / "cache"), les, log=lambda *_: None, client=fake)
    assert len(fake.prompts) == n_calls                              # segunda vez: cache, sem chamar o modelo
    memory.record_analysis(kdir, out)
    assert memory.stats(kdir)["analyses"] == 1


# ---------------- IA local (Qwen3 8B pelo Ollama), com um servidor Ollama simulado ----------------
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer


class _FakeOllama(BaseHTTPRequestHandler):
    """Responde como o Ollama: /api/tags lista o qwen3:8b e /api/chat devolve o JSON pedido."""
    bodies = []

    def log_message(self, *a):
        pass

    def _send(self, obj):
        data = _json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._send({"models": [{"name": "qwen3:8b"}]})

    fail_gpu = False   # simula GPU sem suporte: erro 500 enquanto o pedido não for só CPU (num_gpu=0)

    def do_POST(self):
        req = _json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        _FakeOllama.bodies.append(req)
        if _FakeOllama.fail_gpu and req["options"].get("num_gpu") != 0:
            self.send_response(500)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        user = req["messages"][-1]["content"]
        body = _json.loads(user.split("DADOS:\n", 1)[1].rsplit("\n/no_think", 1)[0])
        if "causas" in body:   # 8B às vezes devolve "como_fazer" como texto: o agente deve normalizar
            out = {"causas": {c["id"]: {"insight": f"Local: {c['titulo']}", "por_que_importa": "impacto",
                                        "acao_imediata": "agir", "como_fazer": "1. a\n2. b\n3. c",
                                        "risco_se_nao_agir": "risco", "confianca": "média"} for c in body["causas"]}}
        else:
            out = {"resumo_executivo": "Resumo local.", "roadmap_intro": "Intro local.", "destaques": ["y"]}
        self._send({"message": {"role": "assistant", "content": "<think></think>" + _json.dumps(out, ensure_ascii=False)}})


@pytest.fixture
def fake_ollama():
    _FakeOllama.bodies = []
    _FakeOllama.fail_gpu = False
    srv = HTTPServer(("127.0.0.1", 0), _FakeOllama)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def _local_root(tmp_path, url):
    os.makedirs(tmp_path / "config", exist_ok=True)
    with open(tmp_path / "config" / "ia.json", "w", encoding="utf-8") as fh:
        _json.dump({"enabled": True, "url": url}, fh)
    return str(tmp_path)


def test_genai_local_qwen(cols, tmp_path, fake_ollama, monkeypatch):
    for v in ("AGENTE_LLM_MODEL", "OLLAMA_HOST"):
        monkeypatch.delenv(v, raising=False)
    root = _local_root(tmp_path, fake_ollama)
    cfg = genai.load_config(root)
    assert cfg["model"] == "qwen3:8b" and cfg["url"] == fake_ollama
    out = genai.enrich(analyze_client([cols["Laplace"]]), root, str(tmp_path / "cache"), {}, log=lambda *_: None)
    g = out["genai"]
    assert g["available"] and g["summary"] == "Resumo local." and "local" in g["model"]
    items = [i for ph in out["pages"]["roadmap"]["phases"] for i in ph["items"]]
    assert all(i["ai"]["insight"].startswith("Local:") for i in items)
    assert all(i["ai"]["como_fazer"] == ["1. a", "2. b", "3. c"] for i in items)   # texto virou lista
    chats = _FakeOllama.bodies
    assert all(b["model"] == "qwen3:8b" and b["format"] == "json" and b["options"]["num_ctx"] >= 8192 for b in chats)
    assert len(chats) == 1 + -(-len(items) // genai.CHUNK)                    # resumo + lotes de 3


def test_genai_local_without_ollama_falls_back(cols, tmp_path, monkeypatch):
    for v in ("AGENTE_LLM_MODEL", "OLLAMA_HOST"):
        monkeypatch.delenv(v, raising=False)
    root = _local_root(tmp_path, "http://127.0.0.1:9")   # porta fechada
    a = genai.enrich(analyze_client([cols["Laplace"]]), root, str(tmp_path / "c"), {}, log=lambda *_: None)
    assert a["genai"]["available"] is False and "ollama" in a["genai"]["reason"].lower()


def test_genai_local_model_missing(tmp_path, fake_ollama):
    assert genai.OllamaClient(fake_ollama).check("qwen3:8b") is None
    assert "ollama pull qwen3:14b" in genai.OllamaClient(fake_ollama).check("qwen3:14b")


def test_genai_local_gpu_failure_falls_back_to_cpu(fake_ollama):
    _FakeOllama.fail_gpu = True
    c = genai.OllamaClient(fake_ollama)
    msg = [{"role": "user", "content": "x\n\nDADOS:\n{}"}]
    for _ in range(2):
        r = c.create("qwen3:8b", 100, "sys", msg)
        assert "Resumo local." in r.content[0].text
    gpus = [b["options"].get("num_gpu") for b in _FakeOllama.bodies]
    assert gpus == [None, 0, 0]          # 1ª falha na GPU, repete na CPU e as seguintes já vão direto na CPU


def test_genai_config_ignores_old_cloud_settings(tmp_path, monkeypatch):
    """ia.json de versões antigas (com Claude) passa a usar o qwen3:8b local, sem quebrar."""
    for v in ("AGENTE_LLM_MODEL", "OLLAMA_HOST"):
        monkeypatch.delenv(v, raising=False)
    os.makedirs(tmp_path / "config")
    with open(tmp_path / "config" / "ia.json", "w", encoding="utf-8") as fh:
        _json.dump({"enabled": True, "provider": "claude", "api_key": "x", "model": "claude-sonnet-5-5"}, fh)
    cfg = genai.load_config(str(tmp_path))
    assert cfg == {"enabled": True, "model": "qwen3:8b", "url": "http://localhost:11434"}
