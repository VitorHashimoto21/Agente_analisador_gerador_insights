"""Memória de experiências do agente (o que ele "aprende" entre análises).

Dois arquivos na pasta `conhecimento/` (não são apagados ao limpar a biblioteca):
  experiencias.jsonl  uma linha por análise de coleta: causas encontradas, nível, alcance e o que foi
                      resolvido/novo em relação à coleta anterior (quando há histórico).
  feedback.jsonl      avaliações do usuário sobre os textos gerados (útil / não ajudou + comentário).

Antes de gerar textos, o agente busca aqui as experiências e o feedback ligados às mesmas causas e os
envia para a IA generativa, que adapta os novos textos a esse histórico.
"""
from __future__ import annotations

import json
import os
from datetime import datetime


def _path(kdir, name):
    os.makedirs(kdir, exist_ok=True)
    return os.path.join(kdir, name)


def _read(path):
    if not os.path.exists(path):
        return []
    out = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    return out


def record_analysis(kdir: str, analysis: dict) -> None:
    """Registra (ou atualiza) a experiência desta coleta."""
    p = _path(kdir, "experiencias.jsonl")
    date = (analysis.get("collected_at") or "")[:10]
    rows = [r for r in _read(p) if not (r.get("client") == analysis["client"] and r.get("date") == date)]
    tr = analysis.get("trend") or {}
    rows.append({
        "client": analysis["client"], "date": date, "recorded_at": datetime.now().isoformat(timespec="seconds"),
        "health_index": analysis["summary"]["health_index"],
        "causes": [{"id": g["id"], "title": g["title"], "level": g["level"], "affected": g.get("affected_assets"),
                    "assets_checked": g.get("assets_checked")} for g in analysis.get("groups", [])],
        "resolved_since_previous": [g["group"] for g in tr.get("resolved_by_group", [])] if tr.get("available") else [],
        "new_since_previous": [g["group"] for g in tr.get("new_by_group", [])] if tr.get("available") else [],
    })
    with open(p, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def record_feedback(kdir: str, client: str, cause: str, rating: str, comment: str = "", text: str = "") -> dict:
    fb = {"ts": datetime.now().isoformat(timespec="seconds"), "client": client, "cause": cause,
          "rating": rating, "comment": comment.strip(), "text": text[:600]}
    with open(_path(kdir, "feedback.jsonl"), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(fb, ensure_ascii=False) + "\n")
    return fb


def lessons(kdir: str, cause_ids: list[str], client: str, date: str, limit: int = 6) -> dict:
    """Experiências e feedback relevantes para as causas (outros clientes e coletas anteriores)."""
    exps = _read(_path(kdir, "experiencias.jsonl"))
    fbs = _read(_path(kdir, "feedback.jsonl"))
    out = {}
    for cid in cause_ids:
        parts = cid.split("+")
        seen = []
        for e in exps:
            if e.get("client") == client and e.get("date") == date:
                continue
            for c in e.get("causes", []):
                if c["id"] in parts:
                    later = [x for x in exps if x.get("client") == e["client"] and x.get("date", "") > e.get("date", "")]
                    outcome = ""
                    if later:
                        nxt = min(later, key=lambda x: x["date"])
                        outcome = ("resolvido na coleta seguinte" if c["id"] not in {y["id"] for y in nxt.get("causes", [])}
                                   else "ainda presente na coleta seguinte")
                    seen.append(f"{e['client']} ({e['date']}): {c['title']}, nível {c['level']}, "
                                f"{c.get('affected')} de {c.get('assets_checked')} ativos" + (f"; {outcome}" if outcome else ""))
        fb = [f for f in fbs if f.get("cause") in parts or f.get("cause") == cid]
        fb_txt = [f"[{'útil' if f['rating'] == 'up' else 'não ajudou'}] {f['comment']}".strip() for f in fb[-limit:]]
        if seen or fb_txt:
            out[cid] = {"experiencias": seen[-limit:], "feedback": fb_txt}
    return out


def stats(kdir: str) -> dict:
    return {"analyses": len(_read(_path(kdir, "experiencias.jsonl"))), "feedback": len(_read(_path(kdir, "feedback.jsonl")))}
