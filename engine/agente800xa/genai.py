"""IA generativa para escrever insights e o roadmap sob medida para cada causa e cliente.

Dois provedores:
- "claude": Claude (Anthropic), na nuvem, com chave da API.
- "local":  Qwen3 8B rodando no próprio computador pelo Ollama (https://ollama.com). Nada sai da máquina,
            não há custo por uso e funciona sem internet depois de baixar o modelo (`ollama pull qwen3:8b`).

- O motor de regras continua decidindo O QUE é problema, a prioridade e a fase. A IA escreve o texto
  individual de cada causa (insight, por que importa, ação imediata, como fazer, risco de não agir)
  usando os dados da coleta, o contexto do relatório Word da ABB e a memória de experiências/feedback.
- Configuração: config/ia.json {"enabled": true, "provider": "claude" | "local", "api_key": "...", "model": "...",
  "local_model": "qwen3:8b", "local_url": "http://localhost:11434"}. Variáveis de ambiente: ANTHROPIC_API_KEY,
  AGENTE_LLM_PROVIDER, AGENTE_LLM_MODEL e OLLAMA_HOST.
- Sem chave ou Ollama, sem internet ou em caso de erro, o agente mantém os textos das regras (nunca quebra a análise).
- Respostas ficam em cache (output/.cache/genai): reanalisar sem mudanças não chama a IA de novo.
- O que vai para a API (só no provedor "claude"): um resumo estruturado da análise (causas, contagens, nomes de ativos, trechos do
  relatório). Os arquivos originais não são enviados.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

DEFAULT_MODEL = "claude-sonnet-5-5"
DEFAULT_LOCAL_MODEL = "qwen3:8b"
DEFAULT_LOCAL_URL = "http://localhost:11434"
CHUNK = 6          # causas por chamada no Claude
CHUNK_LOCAL = 3    # modelo de 8B: lotes menores dão JSON mais confiável e cabem no contexto
LOCAL_CTX = 16384  # janela de contexto pedida ao Ollama (o padrão dele corta o prompt)

SYSTEM = """Você é um engenheiro especialista em ABB System 800xA (servidores, clientes, AC 800M, redes RNRP, \
segurança IEC 62443) que escreve para gestores de manutenção e técnicos de uma planta industrial.
Regras:
- Escreva em português do Brasil, claro e direto, sem jargão desnecessário.
- Use SOMENTE os fatos fornecidos (contagens, nomes de ativos, KPIs, evidências, textos do relatório ABB).
  Não invente ativos, números, versões, datas nem resultados.
- Seja específico para ESTE cliente: cite números, ativos ou padrões dos dados quando ajudarem.
- Quando houver recomendação da ABB, use-a como base (traduzida e adaptada) e diga que vem do relatório ABB.
- Considere os "aprendizados" (experiências anteriores e feedback dos usuários): evite repetir o que o \
usuário disse que não ajudou e aproveite o que funcionou.
- Responda apenas com um objeto JSON válido, sem texto fora dele."""


def load_config(root: str) -> dict:
    cfg = {"enabled": True, "provider": "claude", "api_key": "", "model": DEFAULT_MODEL,
           "local_model": DEFAULT_LOCAL_MODEL, "local_url": DEFAULT_LOCAL_URL}
    p = os.path.join(root, "config", "ia.json")
    if os.path.exists(p):
        try:
            with open(p, encoding="utf-8") as fh:
                cfg.update({k: v for k, v in json.load(fh).items() if v not in (None, "")})
        except (OSError, json.JSONDecodeError):
            pass
    if os.environ.get("ANTHROPIC_API_KEY"):
        cfg["api_key"] = os.environ["ANTHROPIC_API_KEY"]
    if os.environ.get("AGENTE_LLM_PROVIDER"):
        cfg["provider"] = os.environ["AGENTE_LLM_PROVIDER"]
    if os.environ.get("OLLAMA_HOST"):
        h = os.environ["OLLAMA_HOST"]
        cfg["local_url"] = h if h.startswith("http") else "http://" + h
    cfg["provider"] = "local" if str(cfg["provider"]).lower() in ("local", "ollama", "qwen") else "claude"
    if os.environ.get("AGENTE_LLM_MODEL"):
        cfg["local_model" if cfg["provider"] == "local" else "model"] = os.environ["AGENTE_LLM_MODEL"]
    return cfg


def active_model(cfg: dict) -> str:
    return cfg["local_model"] if cfg.get("provider") == "local" else cfg["model"]


def model_label(cfg: dict) -> str:
    return f"{cfg['local_model']} (local, Ollama)" if cfg.get("provider") == "local" else cfg["model"]


class OllamaClient:
    """Cliente mínimo do Ollama com a mesma interface usada do SDK da Anthropic (client.messages.create).

    Usa só a biblioteca padrão (urllib): a IA local não exige nenhum pacote a mais no Python.
    """

    def __init__(self, base_url: str = DEFAULT_LOCAL_URL, timeout: float = 1800, num_ctx: int = LOCAL_CTX):
        self.base_url, self.timeout, self.num_ctx = base_url.rstrip("/"), timeout, num_ctx
        self.messages = self
        self.cpu_only = False  # vira True se a GPU falhar; vale para as próximas chamadas desta análise

    def _req(self, path: str, body: dict | None = None, timeout: float | None = None) -> dict:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base_url + path, data=data, headers={"Content-Type": "application/json"},
                                     method="POST" if body is not None else "GET")
        with urllib.request.urlopen(req, timeout=timeout or self.timeout) as r:
            return json.loads(r.read().decode("utf-8"))

    def installed_models(self) -> list[str]:
        return [m.get("name", "") for m in self._req("/api/tags", timeout=5).get("models", [])]

    def check(self, model: str) -> str | None:
        """None se o Ollama responde e tem o modelo; senão, o motivo em português."""
        try:
            names = self.installed_models()
        except (urllib.error.URLError, OSError, ValueError):
            return (f"Ollama não encontrado em {self.base_url}. Instale o Ollama (ollama.com) e deixe-o aberto, "
                    f"ou rode instalar_ia_local.bat.")
        want = model if ":" in model else model + ":latest"
        if want not in names and model not in names:
            return f"O modelo {model} não está no Ollama. Rode: ollama pull {model}"
        return None

    def create(self, model: str, max_tokens: int, system: str, messages: list) -> SimpleNamespace:
        msgs = [{"role": "system", "content": system}]
        for m in messages:
            # "/no_think" desliga o modo de raciocínio do Qwen3: mais rápido e devolve só o JSON
            extra = "\n/no_think" if m["role"] == "user" else ""
            msgs.append({"role": m["role"], "content": m["content"] + extra})
        body = {"model": model, "messages": msgs, "stream": False, "format": "json", "think": False,
                "options": {"num_ctx": self.num_ctx, "num_predict": max_tokens, "temperature": 0.3}}
        if self.cpu_only:
            body["options"]["num_gpu"] = 0
        try:
            out = self._req("/api/chat", body)
        except urllib.error.HTTPError as exc:
            # GPU sem suporte (driver antigo, VRAM pequena...) derruba o Ollama com erro 500 ao carregar o
            # modelo. Tenta de novo só na CPU (num_gpu=0): mais lento, mas funciona em qualquer máquina.
            if exc.code != 500 or self.cpu_only:
                raise
            self.cpu_only = True
            body["options"]["num_gpu"] = 0
            out = self._req("/api/chat", body)
        return SimpleNamespace(content=[SimpleNamespace(text=(out.get("message") or {}).get("content", ""))])


def _parse_json(text: str) -> dict:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("resposta sem JSON")
    return json.loads(m.group(0))


class Writer:
    def __init__(self, cfg: dict, cache_dir: str | None, client=None, log=print):
        self.cfg, self.cache_dir, self.log = cfg, cache_dir, log
        self.client = client
        self.model = active_model(cfg)
        self.calls = 0
        if self.client is None:
            if cfg.get("provider") == "local":
                self.client = OllamaClient(cfg.get("local_url") or DEFAULT_LOCAL_URL)
            else:
                import anthropic  # importa só quando a IA está ligada
                self.client = anthropic.Anthropic(api_key=cfg["api_key"], max_retries=2, timeout=180)

    def ask(self, payload: dict, instruction: str, max_tokens: int) -> dict:
        body = json.dumps(payload, ensure_ascii=False, sort_keys=True)
        key = hashlib.sha1((self.model + instruction + body).encode()).hexdigest()
        cp = os.path.join(self.cache_dir, key + ".json") if self.cache_dir else None
        if cp and os.path.exists(cp):
            with open(cp, encoding="utf-8") as fh:
                return json.load(fh)
        msg = self.client.messages.create(
            model=self.model, max_tokens=max_tokens, system=SYSTEM,
            messages=[{"role": "user", "content": instruction + "\n\nDADOS:\n" + body}])
        self.calls += 1
        text = "".join(getattr(b, "text", "") for b in msg.content)
        data = _parse_json(text)
        if cp:
            os.makedirs(self.cache_dir, exist_ok=True)
            with open(cp, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False)
        return data


CAUSE_INSTR = """Para CADA causa em "causas", escreva textos individuais. Devolva:
{"causas": {"<id da causa>": {
   "insight": "2 a 4 frases: o que está acontecendo neste cliente, com números/ativos/padrões dos dados",
   "por_que_importa": "1 a 2 frases sobre o impacto na operação/segurança desta planta",
   "acao_imediata": "1 frase: a primeira ação concreta",
   "como_fazer": ["3 a 6 passos práticos e ordenados, adaptados ao contexto (servidores/clientes/controladores, parada, ABB)"],
   "risco_se_nao_agir": "1 frase",
   "confianca": "alta | média | baixa (baixa se os dados forem incertos ou incompletos)"
}}}
Use exatamente os ids recebidos."""

SUMMARY_INSTR = """Escreva um resumo executivo da análise deste cliente. Devolva:
{"resumo_executivo": "4 a 6 frases para o gestor: situação geral, 2-3 temas que mais pesam, o que fazer primeiro e o que o modelo preditivo indica",
 "roadmap_intro": "2 a 3 frases apresentando o roadmap: lógica das fases e as primeiras ações",
 "destaques": ["3 a 5 frases curtas com os achados mais importantes"]}"""


def _clean_text(t: dict) -> dict:
    """Modelos menores às vezes trocam os tipos (lista vira texto e vice-versa): padroniza para a interface."""
    out = {}
    for k, v in t.items():
        if k == "como_fazer":
            if isinstance(v, str):
                v = [p.strip(" -•\t") for p in re.split(r"\n+", v) if p.strip(" -•\t")]
            out[k] = [str(p) for p in (v or [])]
        elif isinstance(v, list):
            out[k] = " ".join(str(p) for p in v)
        else:
            out[k] = "" if v is None else str(v)
    return out


def _cause_payload(item: dict, group_by_id: dict) -> dict:
    ids = item["id"].split("+")
    gs = [group_by_id[i] for i in ids if i in group_by_id]
    ev = [e for g in gs for e in g.get("evidence", [])][:6]
    kpis = [{"kpi": k["kpi"], "erros": k.get("errors"), "avisos": k.get("warnings")} for g in gs for k in g.get("kpis", [])][:12]
    return {
        "id": item["id"], "titulo": item["title"], "tema": item.get("theme"), "nivel": item["level"], "fase_roadmap": item["phase"],
        "insight_das_regras": item["why"], "impacto_das_regras": item.get("impact"), "acao_das_regras": item.get("action"),
        "passos_do_playbook": item.get("steps", [])[:8], "responsavel": item.get("owner"), "janela": item.get("window"),
        "ordem_no_contexto": item.get("order_note"), "recorrente": item.get("recurring"),
        "ativos_afetados": item.get("affected_assets"), "exemplos_de_ativos": (item.get("assets") or [])[:12],
        "kpis": kpis, "evidencias": ev,
        "relatorio_abb": [{"kpi": a["kpi"], "achado": a["finding"], "recomendacao": a["recommendation"][:700],
                           "impacto": a.get("impact", "")[:300]} for a in item.get("abb", [])][:3],
    }


def enrich(analysis: dict, root: str, cache_dir: str, lessons: dict, log=print, client=None) -> dict:
    """Acrescenta textos da IA em analysis (campo "ai" nas causas/roadmap e analysis["genai"])."""
    cfg = load_config(root)
    local = cfg.get("provider") == "local"
    info = {"available": False, "model": model_label(cfg), "provider": cfg.get("provider")}
    if not cfg.get("enabled", True):
        info["reason"] = "IA generativa desligada nas configurações."
        analysis["genai"] = info
        return analysis
    if local and client is None:
        reason = OllamaClient(cfg.get("local_url") or DEFAULT_LOCAL_URL).check(cfg["local_model"])
        if reason:
            info["reason"] = reason + " Textos das regras mantidos."
            analysis["genai"] = info
            return analysis
    if not local and not cfg.get("api_key") and client is None:
        info["reason"] = "Sem chave da API da Anthropic. Configure em “IA generativa…” no app (ou escolha a IA local Qwen3 8B, sem chave) para ativar os textos da IA."
        analysis["genai"] = info
        return analysis
    try:
        w = Writer(cfg, os.path.join(cache_dir, "genai"), client=client, log=log)
    except ImportError:
        info["reason"] = "Biblioteca 'anthropic' não instalada (pip install anthropic)."
        analysis["genai"] = info
        return analysis

    rm = analysis["pages"]["roadmap"]
    items = [i for ph in rm["phases"] for i in ph["items"]]
    group_by_id = {g["id"]: g for g in analysis.get("groups", [])}
    ctx = analysis.get("context") or {}
    header = {
        "cliente": analysis["client"], "data_coleta": (analysis.get("collected_at") or "")[:10],
        "planta": (ctx.get("company") or {}).get("Name of Plant"), "nos": ctx.get("nodes"),
        "indice_saude": analysis["summary"]["health_index"], "resumo": analysis["summary"],
        "tendencia": {k: analysis["trend"].get(k) for k in ("available", "direction", "health_delta", "new_count",
                                                            "resolved_count", "forecast", "reason")},
        "analise_preditiva": analysis["predictive"]["text"],
    }
    payloads = [_cause_payload(i, group_by_id) for i in items]
    for p in payloads:
        if p["id"] in lessons:
            p["aprendizados"] = lessons[p["id"]]
    size = CHUNK_LOCAL if local else CHUNK
    chunks = [payloads[k:k + size] for k in range(0, len(payloads), size)]
    log(f"[ia] gerando textos com {model_label(cfg)}: {len(items)} causas em {len(chunks)} lote(s)")
    try:
        # local: uma chamada por vez (a GPU/CPU é uma só; em paralelo só enfileira e estoura o tempo)
        with ThreadPoolExecutor(max_workers=1 if local else 3) as ex:
            fut_sum = ex.submit(w.ask, {**header, "fases": [{"fase": ph["title"], "acoes": [i["title"] for i in ph["items"]]}
                                                            for ph in rm["phases"]],
                                        "temas": analysis["pages"]["visao_geral"]["themes"][:6]}, SUMMARY_INSTR, 1500)
            futs = [ex.submit(w.ask, {**header, "causas": ch}, CAUSE_INSTR, 6000) for ch in chunks]
            summary = fut_sum.result()
            texts = {}
            for f in futs:
                texts.update(f.result().get("causas", {}))
    except Exception as exc:  # rede, chave inválida, limite, JSON inválido...
        info["reason"] = f"Não foi possível usar a IA ({type(exc).__name__}: {str(exc)[:200]}). Textos das regras mantidos."
        log("[ia] " + info["reason"])
        analysis["genai"] = info
        return analysis

    n = 0
    for i in items:
        t = texts.get(i["id"])
        if isinstance(t, dict) and t.get("insight"):
            t = texts[i["id"]] = _clean_text(t)
            i["ai"] = t
            n += 1
            for gid in i["id"].split("+"):
                if gid in group_by_id and "+" not in i["id"]:
                    group_by_id[gid]["ai"] = t
    for g in analysis["pages"]["visao_geral"].get("priorities", []):
        if g["id"] in texts:
            g["ai"] = texts[g["id"]]
    for page in ("saude", "riscos", "atualizacoes", "manutencao"):
        key = "opportunities" if page == "manutencao" else "groups"
        for g in analysis["pages"][page].get(key, []):
            if g["id"] in texts:
                g["ai"] = texts[g["id"]]
    info.update({"available": True, "causes_written": n, "api_calls": w.calls,
                 "summary": summary.get("resumo_executivo", ""), "roadmap_intro": summary.get("roadmap_intro", ""),
                 "highlights": summary.get("destaques", []),
                 "lessons_used": sum(1 for p in payloads if "aprendizados" in p)})
    analysis["genai"] = info
    log(f"[ia] {n} causas com texto da IA ({w.calls} chamada(s) à API; o resto veio do cache)")
    return analysis
