"""Roadmap de ações: o que fazer primeiro, quando e como, de acordo com o contexto do cliente.

Fases:
  agora     Imediato (0-7 dias)         críticos de esforço baixo/médio, ganhos rápidos e lacunas de coleta
  curto     Curto prazo (até 30 dias)
  medio     Médio prazo (1-3 meses)
  planejar  Planejamento (3-12 meses)   modernização, migrações, trocas de hardware

Cada item traz: por que (insight + impacto), o que fazer, como fazer (passo a passo do playbook),
responsável, se precisa de parada, ordem sugerida (servidores/clientes/controladores) e as
recomendações do relatório Word da ABB para os KPIs envolvidos.
"""
from __future__ import annotations

from . import playbook

PHASES = [
    ("agora", "Imediato", "0 a 7 dias"),
    ("curto", "Curto prazo", "até 30 dias"),
    ("medio", "Médio prazo", "1 a 3 meses"),
    ("planejar", "Planejamento", "3 a 12 meses"),
]
_ORDER = [p[0] for p in PHASES]
_RULE = {
    ("crítica", "baixo"): "agora", ("crítica", "médio"): "agora", ("crítica", "alto"): "curto",
    ("alta", "baixo"): "agora", ("alta", "médio"): "curto", ("alta", "alto"): "medio",
    ("média", "baixo"): "curto", ("média", "médio"): "medio", ("média", "alto"): "planejar",
    ("baixa", "baixo"): "medio", ("baixa", "médio"): "planejar", ("baixa", "alto"): "planejar",
}


def _earlier(phase: str) -> str:
    i = _ORDER.index(phase)
    return _ORDER[max(0, i - 1)]


def _order_note(item: dict, roles: dict, types: dict) -> str:
    assets = item.get("assets", [])
    servers = [a for a in assets if any(k in roles.get(a, "") for k in ("Server", "Aspect", "Connectivity"))]
    clients = [a for a in assets if a in roles and a not in servers]
    ctrls = [a for a in assets if types.get(a) == "Controlador"]
    notes = []
    w = item["window_key"]
    if w == "parada":
        notes.append("Precisa de parada programada: alinhe a data com a operação e faça backup completo antes.")
    if w in ("reinicio", "parada") and servers and clients:
        notes.append(f"Comece pelos {len(clients)} computadores cliente/estações; depois os {len(servers)} servidores, "
                     "um de cada vez em cada par redundante, conferindo o par antes de seguir.")
    elif w in ("reinicio", "parada") and servers:
        notes.append("Nos servidores redundantes, aplique um de cada vez e confira o par antes do próximo.")
    if ctrls and w == "parada":
        notes.append("Nos controladores redundantes, trate primeiro o processador backup e depois o primário.")
    if item.get("scope") != "sistema" and len(assets) >= 10 and item["owner"] in (playbook.OWNERS["seg"], playbook.OWNERS["ti"]):
        notes.append(f"Como afeta {item.get('affected_assets', len(assets))} ativos, aplique de forma centralizada "
                     "(GPO, WSUS ou script) em vez de máquina a máquina.")
    return " ".join(notes)


def _abb(context, kpis: list[str], limit=4) -> list[dict]:
    if context is None:
        return []
    out, seen = [], set()
    for k in kpis:
        for f in context.for_kpi(k):
            rec = f.get("recommendation", "").strip()
            if not rec or rec in seen:
                continue
            seen.add(rec)
            out.append({"kpi": k, "finding": f["finding"], "recommendation": rec, "impact": f.get("impact", ""),
                        "reference": f.get("reference", ""), "nodes": f.get("nodes", [])[:20]})
            if len(out) >= limit:
                return out
    return out


def build(merged_groups: list[dict], context, obsolescence: list, trend: dict, roles: dict, types: dict) -> dict:
    recurring_kpis = {r["kpi"] for r in (trend.get("recurring") or [])} if trend.get("available") else set()
    items = []
    for g in merged_groups:
        ids = g["id"].split("+")
        pbs = [playbook.get(i) for i in ids]
        if g.get("steps") and not g.get("member_actions"):   # passo a passo montado com as evidências (findings.py)
            steps = list(g["steps"])
        elif g.get("member_actions"):   # causas agrupadas: um passo por área + validação
            steps = [f"{m['title']}: {m['action']}" for m in g["member_actions"]]
            steps.append("Aplique primeiro em um nó piloto, rode 'gpupdate /force', valide a comunicação do 800xA e então em todos."
                         if g["theme"] == "Segurança" else "Valide em um ativo piloto antes de aplicar nos demais.")
            steps.append("Confirme o resultado na próxima coleta do MCS.")
        else:
            steps = list(dict.fromkeys(s for p in pbs for s in p["steps"]))
        win_rank = {"sem": 0, "reinicio": 1, "parada": 2}
        pb = max(pbs, key=lambda p: win_rank[p["window_key"]])
        kpis = [k["kpi"] for k in g.get("kpis", [])]
        phase = _RULE.get((g["level"], g["effort"]), "medio")
        recurring = bool(recurring_kpis & set(kpis))
        if recurring:
            phase = _earlier(phase)
        item = {
            "id": g["id"], "title": g["title"], "level": g["level"], "theme": g["theme"], "phase": phase,
            "why": g["insight"], "impact": g["impact"], "action": g["action"], "steps": steps,
            "owner": pb["owner"], "window": pb["window"], "window_key": pb["window_key"], "effort": g["effort"],
            "assets": g.get("assets", []), "affected_assets": g.get("affected_assets"), "scope": g.get("scope"),
            "recurring": recurring, "score": g["score"], "merged": g.get("merged", []),
            "abb": _abb(context, kpis),
        }
        item["order_note"] = _order_note(item, roles, types)
        items.append(item)

    # lacuna de dados: nós não coletados (contexto do Word)
    if context is not None and context.not_collected:
        names = [n["name"] for n in context.not_collected]
        items.append({
            "id": "coleta", "title": f"Completar a coleta: {len(names)} nó(s) ficaram fora da análise", "level": "alta",
            "theme": "Dados", "phase": "agora",
            "why": f"O relatório da ABB indica {context.nodes.get('Analyzed nodes', '?')} de {context.nodes.get('Number of nodes', '?')} nós analisados. "
                   "Problemas nesses nós não aparecem em nenhuma página.",
            "impact": "Sem dados desses nós, o agente e o modelo não conseguem avaliá-los.",
            "action": "Corrigir o acesso do coletor MCS-DC a esses nós e refazer a coleta.",
            "steps": ["Confira se os nós estão ligados e acessíveis pela rede do coletor.",
                      "Verifique credenciais/permissões do MCS-DC e o firewall (WMI/RPC) nesses nós.",
                      "Refaça a coleta e envie o novo Excel e Word para o agente."],
            "owner": playbook.OWNERS["ti"], "window": playbook.WINDOWS["sem"], "window_key": "sem", "effort": "baixo",
            "assets": names, "affected_assets": len(names), "scope": "ativos", "recurring": False, "score": 25.0,
            "merged": [], "abb": [], "order_note": "",
        })

    # obsolescência crítica que ainda não virou item
    crit_obs = [o for o in obsolescence if o["level"] >= 3]
    if crit_obs and not any(i["id"].startswith("so_obsoleto") or "so_obsoleto" in i["id"] for i in items):
        items.append({
            "id": "obsolescencia", "title": f"Modernizar {len(crit_obs)} equipamento(s) fora do homologado", "level": "alta",
            "theme": "Atualizações", "phase": "planejar", "why": "Equipamentos fora do homologado ou sem suporte.",
            "impact": "Sem suporte não há correções de segurança.", "action": "Incluir no plano de modernização.",
            "steps": playbook.get("so_obsoleto")["steps"], "owner": playbook.OWNERS["ambos"],
            "window": playbook.WINDOWS["parada"], "window_key": "parada", "effort": "alto",
            "assets": [o["asset"] for o in crit_obs], "affected_assets": len(crit_obs), "scope": "ativos",
            "recurring": False, "score": 15.0, "merged": [], "abb": [], "order_note": "",
        })

    lvl = {"crítica": 0, "alta": 1, "média": 2, "baixa": 3}
    phases = []
    n = 0
    for key, title, window in PHASES:
        its = sorted([i for i in items if i["phase"] == key], key=lambda i: (lvl.get(i["level"], 9), -i["score"]))
        for i in its:
            n += 1
            i["order"] = n
        phases.append({"key": key, "title": title, "window": window, "items": its})
    now = phases[0]["items"]
    summary = (f"{len(items)} ações em 4 fases. Para os próximos 7 dias: {len(now)} ação(ões)"
               + (f", começando por “{now[0]['title']}”." if now else ".")
               + (" Ações marcadas como recorrentes foram antecipadas porque o problema se repete entre coletas."
                  if any(i["recurring"] for i in items) else ""))
    return {"summary": summary, "phases": phases, "total": len(items),
            "has_context": context is not None}
