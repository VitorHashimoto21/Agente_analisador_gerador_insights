"""IA generativa (Claude Opus 5.5, Anthropic) para escrever insights e o roadmap sob medida para cada causa e cliente.

BRANCH DE TESTE (teste/ia-claude-opus): serve para avaliar qualidade, tempo e custo da IA; a versão principal não tem IA.

- O motor de regras continua decidindo O QUE é problema, a prioridade e a fase. A IA escreve o texto
  individual de cada causa (insight, por que importa, ação imediata, como fazer, risco de não agir)
  usando os dados da coleta, o contexto do relatório Word da ABB e a memória de experiências/feedback.
- Configuração: variável ANTHROPIC_API_KEY ou config/ia.json {"enabled": true, "api_key": "...", "model": "...", "effort": "low"}.
- Cada análise registra os tokens usados e o custo em US$ (preços da tabela PRICES), mostrado no app.
- Sem chave, sem internet ou em caso de erro, o agente mantém os textos das regras (nunca quebra a análise).
- Respostas ficam em cache (output/.cache/genai): reanalisar sem mudanças não chama a API de novo.
- O que vai para a API: um resumo estruturado da análise (causas, contagens, nomes de ativos, trechos do
  relatório). Os arquivos originais não são enviados.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

DEFAULT_MODEL = "claude-opus-5-5"
DEFAULT_EFFORT = "low"   # tarefa simples (reescrever fatos já calculados): low é mais rápido e barato
CHUNK = 6
# US$ por milhão de tokens (entrada, saída) - API da Anthropic. O raciocínio do modelo conta como saída.
PRICES = {"claude-opus-5-5": (4.00, 20.00), "claude-sonnet-5-5": (2.00, 10.00), "claude-haiku-5-5": (0.10, 0.50)}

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
    cfg = {"enabled": True, "api_key": "", "model": DEFAULT_MODEL, "effort": DEFAULT_EFFORT}
    p = os.path.join(root, "config", "ia.json")
    if os.path.exists(p):
        try:
            with open(p, encoding="utf-8") as fh:
                cfg.update({k: v for k, v in json.load(fh).items() if v not in (None, "")})
        except (OSError, json.JSONDecodeError):
            pass
    if os.environ.get("ANTHROPIC_API_KEY"):
        cfg["api_key"] = os.environ["ANTHROPIC_API_KEY"]
    if os.environ.get("AGENTE_LLM_MODEL"):
        cfg["model"] = os.environ["AGENTE_LLM_MODEL"]
    return cfg


def _parse_json(text: str) -> dict:
    text = text.strip()
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("resposta sem JSON")
    return json.loads(m.group(0))


class Writer:
    def __init__(self, cfg: dict, cache_dir: str | None, client=None, log=print):
        self.cfg, self.cache_dir, self.log = cfg, cache_dir, log
        self.client = client
        self.calls = 0
        self.usage = {"input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0}
        self._lock = threading.Lock()
        if self.client is None:
            import anthropic  # importa só quando a IA está ligada
            self.client = anthropic.Anthropic(api_key=cfg["api_key"], max_retries=2, timeout=180)

    def ask(self, payload: dict, instruction: str, max_tokens: int) -> dict:
        body = json.dumps(payload, ensure_ascii=False, sort_keys=True)
        key = hashlib.sha1((self.cfg["model"] + str(self.cfg.get("effort")) + instruction + body).encode()).hexdigest()
        cp = os.path.join(self.cache_dir, key + ".json") if self.cache_dir else None
        if cp and os.path.exists(cp):
            with open(cp, encoding="utf-8") as fh:
                return json.load(fh)
        # Opus 5.5: raciocínio adaptativo sempre ligado; o "effort" controla profundidade, tempo e custo.
        # fallbacks="default": se o modelo recusar por política, a API refaz o pedido num modelo alternativo.
        msg = self.client.beta.messages.create(
            model=self.cfg["model"], max_tokens=max_tokens, system=SYSTEM,
            messages=[{"role": "user", "content": instruction + "\n\nDADOS:\n" + body}],
            output_config={"effort": self.cfg.get("effort") or DEFAULT_EFFORT},
            betas=["server-side-fallback-2026-07-01"], fallbacks="default")
        u = getattr(msg, "usage", None)
        if u is not None:
            tin, tout = int(getattr(u, "input_tokens", 0) or 0), int(getattr(u, "output_tokens", 0) or 0)
            pin, pout = PRICES.get(getattr(msg, "model", ""), PRICES.get(self.cfg["model"], (0.0, 0.0)))
            with self._lock:
                self.usage["input_tokens"] += tin
                self.usage["output_tokens"] += tout
                self.usage["cost_usd"] += (tin * pin + tout * pout) / 1e6
        with self._lock:
            self.calls += 1
        if getattr(msg, "stop_reason", None) == "refusal":
            raise ValueError("o modelo recusou o pedido")
        text = "".join(b.text for b in msg.content if getattr(b, "type", "text") == "text")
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
    info = {"available": False, "model": cfg.get("model")}
    if not cfg.get("enabled", True):
        info["reason"] = "IA generativa desligada nas configurações."
        analysis["genai"] = info
        return analysis
    if not cfg.get("api_key") and client is None:
        info["reason"] = "Sem chave da API da Anthropic. Configure em “IA generativa…” no app para ativar os textos da IA."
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
    chunks = [payloads[k:k + CHUNK] for k in range(0, len(payloads), CHUNK)]
    log(f"[ia] gerando textos com {cfg['model']}: {len(items)} causas em {len(chunks)} lote(s)")
    t0 = time.monotonic()
    try:
        with ThreadPoolExecutor(max_workers=3) as ex:
            fut_sum = ex.submit(w.ask, {**header, "fases": [{"fase": ph["title"], "acoes": [i["title"] for i in ph["items"]]}
                                                            for ph in rm["phases"]],
                                        "temas": analysis["pages"]["visao_geral"]["themes"][:6]}, SUMMARY_INSTR, 4000)
            futs = [ex.submit(w.ask, {**header, "causas": ch}, CAUSE_INSTR, 12000) for ch in chunks]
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
    info.update({"available": True, "causes_written": n, "api_calls": w.calls, "effort": cfg.get("effort"),
                 "seconds": round(time.monotonic() - t0, 1),
                 "usage": {k: (round(v, 4) if isinstance(v, float) else v) for k, v in w.usage.items()},
                 "summary": summary.get("resumo_executivo", ""), "roadmap_intro": summary.get("roadmap_intro", ""),
                 "highlights": summary.get("destaques", []),
                 "lessons_used": sum(1 for p in payloads if "aprendizados" in p)})
    analysis["genai"] = info
    log(f"[ia] {n} causas com texto da IA ({w.calls} chamada(s) à API; o resto veio do cache); "
        f"{w.usage['input_tokens']} tokens de entrada, {w.usage['output_tokens']} de saída, US$ {w.usage['cost_usd']:.4f}")
    return analysis
