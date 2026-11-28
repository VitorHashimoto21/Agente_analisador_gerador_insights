"""Comparação entre avaliações do mesmo cliente (tendências e recorrências).

O check é automático: com só uma coleta do cliente, `compare` devolve available=False e a interface
mostra o aviso. Com 2 ou mais coletas, compara a mais recente com a anterior e lista o que é novo,
o que foi resolvido e o que é recorrente (presente em várias coletas seguidas).
"""
from __future__ import annotations

import pandas as pd

from .catalog import group_of, meta

SEV = {"Error": 2, "Warning": 1, "Uncertain": 0.5}


def issue_table(collection) -> pd.DataFrame:
    r = collection.rows[collection.rows.result.isin(SEV)]
    w = r.assign(s=r.result.map(SEV)).groupby(["device", "kpi", "L2", "L3", "L4"], dropna=False).s.max().reset_index()
    w["group"] = [group_of(k, a, b, c) for k, a, b, c in zip(w.kpi, w.L2, w.L3, w.L4)]
    return w


def check_history(collections_of_client: list) -> dict:
    """Ponto único de verificação: existe histórico para este cliente?"""
    dated = [c for c in collections_of_client if c.collected_at is not None]
    n = len({c.collected_at for c in dated})
    if n < 2:
        return {"available": False, "collections": n,
                "reason": "Só há uma avaliação deste cliente. A tendência aparece automaticamente quando uma nova "
                          "coleta for importada."}
    return {"available": True, "collections": n}


def compare(collections_of_client: list, health_fn) -> dict:
    chk = check_history(collections_of_client)
    if not chk["available"]:
        return chk
    cols = sorted([c for c in collections_of_client if c.collected_at], key=lambda c: c.collected_at)
    tabs = [issue_table(c) for c in cols]
    keys = [set(zip(t.device, t.kpi)) for t in tabs]
    prev, curr = keys[-2], keys[-1]
    new, resolved, persistent = curr - prev, prev - curr, curr & prev
    # recorrência: presente em todas as N últimas coletas (N>=2)
    streak = {}
    for k in curr:
        n = 0
        for ks in reversed(keys):
            if k in ks:
                n += 1
            else:
                break
        streak[k] = n
    t = tabs[-1].set_index(["device", "kpi"])
    tp = tabs[-2].set_index(["device", "kpi"])

    def by_group(pairs, tab):
        if not pairs:
            return []
        g = tab.loc[list(pairs)].groupby("group").size().sort_values(ascending=False)
        return [{"group": k, "title": meta(k)["title"], "count": int(v)} for k, v in g.items()]

    series = [{"date": c.collected_at.strftime("%Y-%m-%d"), "health_index": health_fn(c),
               "issues": int(len(k))} for c, k in zip(cols, keys)]
    delta = round(series[-1]["health_index"] - series[-2]["health_index"], 1)
    recurring = sorted(((d, k, n) for (d, k), n in streak.items() if n >= 2), key=lambda x: -x[2])
    # previsão simples para a próxima coleta: extrapolação linear dos dois últimos pontos (limitada a 0-100)
    h_next = max(0.0, min(100.0, series[-1]["health_index"] + delta))
    i_next = max(0, series[-1]["issues"] + (series[-1]["issues"] - series[-2]["issues"]))
    forecast = {"health_next": round(h_next, 1), "issues_next": int(i_next),
                "method": "extrapolação linear das duas últimas coletas"}
    return {
        "available": True, "collections": len(cols), "series": series,
        "previous": series[-2]["date"], "current": series[-1]["date"], "health_delta": delta,
        "direction": "melhora" if delta > 0.5 else ("piora" if delta < -0.5 else "estável"),
        "new_count": len(new), "resolved_count": len(resolved), "persistent_count": len(persistent),
        "new_by_group": by_group(new, t), "resolved_by_group": by_group(resolved, tp),
        "recurring": [{"asset": d, "kpi": k, "streak": n} for d, k, n in recurring[:50]],
        "forecast": forecast,
    }
