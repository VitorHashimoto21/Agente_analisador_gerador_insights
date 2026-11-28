"""Orquestra a análise de um cliente e monta o JSON consumido pela interface JavaFX."""
from __future__ import annotations

import math
from collections import defaultdict
from datetime import datetime

import numpy as np
import pandas as pd

from . import catalog, findings, obsolescence, roadmap, trend
from .catalog import GROUPS, PAGES, SEVERITY_WEIGHT, group_of, level_of, meta
from .features import computer_features, controller_features
from .model import predict

SEV_RANK = {"Error": 3, "Warning": 2, "Uncertain": 1, "Passed": 0}
SEV_PT = {"Error": "erro", "Warning": "aviso", "Uncertain": "incerto"}
EFFORT_W = {"baixo": 1, "médio": 2, "alto": 3}
CHECK_RESULTS = ["Passed", "Warning", "Error", "Uncertain"]

# campos mostrados como evidência técnica (só nos detalhes)
EVIDENCE = {
    "disco": [("System Disk Utilization, xA", ["Drive Letter", "Disk utilization [%]"]),
              ("800xA Temp Disk Utilization, xA", ["Operate IT temp data partition", "Utilization [%]"]),
              ("Non-System Disks Utilization, xA", ["Drive Letter", "Disk utilization [%]"])],
    "eventos_log": [("Important Windows Log Events, xA", ["Type", "Event ID", "Source", "Count"])],
    "servicos": [("Mandatory Windows Services, xA", ["Display name", "Status", "Startup type"]),
                 ("Windows Connection Manager Service", ["Connection Manager Status"])],
    "backup": [("System Backup, xA", ["NodeName", "Backup Age", "Warning Count"])],
    "licenca": [("License Violation, xA", ["xACLSFeature", "Error text"])],
    "rnrp": [("RNRP Event Logs, xA", ["RNRP node errors"])],
    "antimalware": [("Antimalware Update Status", ["Name", "Dat file age (days)"]), ("Installed Antimalware", ["Name"])],
    "rollups": [("ABB Software Rollups, xA", ["Name", "LatestRollup"])],
    "windows_update": [("Windows Update, xA", ["WU Service Status", "WU Service Startup Type", "Is WSUS Client"])],
    "so_obsoleto": [("Operating System, xA", ["Name", "OSHSIVersion"]), ("Windows OS Lifecycle", ["OS name", "OS build"])],
    "tempo": [("Double Time Synchronization, xA", ["800xA Time Service Running", "Windows Time Service Running"]),
              ("Time synchronization Quality, xA", ["Time difference [s]"]),
              ("Clock Synchronization, AC8M", ["Time quality", "Synch protocol"])],
    "dns": [("DNS Server Automatic Registration, xA", ["Network Adapter", "DNS Registered"]),
            ("DNS Name Resolution, xA", ["Adapter Name", "DNS reachable"])],
    "robustez_ctrl": [("Robustness Upgrade, AC8M", ["Name", "Device Type", "Product Revision"])],
    "redundancia": [("Event Collector Redundancy, xA", ["Path"])],
    "usuarios": [("User Structure, xA", ["Error text"])],
    "sid": [("Windows SID, xA", ["Occurencies"])],
}


def asset_level(score: float) -> str:
    return "crítica" if score >= 40 else ("alta" if score >= 25 else ("média" if score >= 12 else "baixa"))


def _clean(o):
    """Converte para tipos JSON (numpy, NaN, datas)."""
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple, set)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating, float)):
        return None if (math.isnan(o) or math.isinf(o)) else round(float(o), 3)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, (datetime, pd.Timestamp)):
        return o.isoformat()
    return o


def health_index(collection) -> float:
    """0-100: 100 = todas as verificações (performance, software, segurança) aprovadas."""
    r = collection.rows[collection.rows.result.isin(CHECK_RESULTS)]
    w = r.assign(s=r.result.map({"Passed": 0, "Uncertain": 0.25, "Warning": 0.5, "Error": 1.0})) \
        .groupby(["device", "kpi"]).s.max()
    return round(100 * (1 - w.mean()), 1) if len(w) else 100.0


def _asset_types(rows) -> dict:
    t = {}
    pc_kpis = {"CPU Load, xA", "Operating System, xA", "Windows OS Lifecycle", "Physical RAM Utilization, xA"}
    for d in rows.loc[rows.kpi.isin(pc_kpis) | (rows.L2 == "Security"), "device"].unique():
        t[d] = "Computador"
    ctrl = rows[rows.kpi.isin(["Total System Load, AC8M", "Cyclic Load, AC8M", "Memory Consumption, AC8M",
                               "Clock Synchronization, AC8M", "Robustness Upgrade, AC8M"])]
    for d in ctrl.device.unique():
        t.setdefault(d, "Controlador")
    for f in rows.loc[rows.kpi == "Robustness Upgrade, AC8M", "fields"]:
        if f.get("Name"):
            t.setdefault(f["Name"], "Controlador")
    for d in rows.loc[rows.kpi.str.endswith("ESXi", na=False), "device"].unique():
        t.setdefault(d, "Host ESXi")
    t["800xA"] = "Sistema 800xA"
    return t


def _merge_same_cause(groups: list) -> list:
    """Visão geral: junta grupos do mesmo tema que afetam exatamente os mesmos ativos (redundância)."""
    buckets, order = defaultdict(list), []
    for g in groups:
        key = (g["theme"], tuple(g["assets"]), g["scope"]) if g["scope"] == "ativos" and g["affected_assets"] >= 2 else (g["id"],)
        if key not in buckets:
            order.append(key)
        buckets[key].append(g)
    out = []
    for key in order:
        gs = buckets[key]
        if len(gs) == 1:
            out.append(gs[0])
            continue
        top = gs[0]
        titles = [g["title"] for g in gs]
        merged = dict(top)
        merged.update({
            "id": "+".join(g["id"] for g in gs), "merged": titles,
            "title": (f"Política de segurança (GPO) não aplicada: {len(gs)} problemas com a mesma causa" if top["theme"] == "Segurança"
                      else " + ".join(titles)),
            "insight": (f"{top['affected_assets']} de {top['assets_checked']} computadores falham, ao mesmo tempo, em: "
                        + "; ".join(t.lower() for t in titles) + "."
                        + "".join(" " + t for g in gs for t in g.get("findings", []))),
            "impact": " ".join(dict.fromkeys(g["impact"] for g in gs)),
            "action": ("Corrigir a política de segurança (GPO) comum a esses computadores: como todos falham nos mesmos itens, "
                       f"uma correção na origem resolve os {len(gs)} problemas de uma vez.")
                      if top["theme"] == "Segurança" else " ".join(dict.fromkeys(g["action"] for g in gs)),
            "member_actions": [{"title": g["title"], "action": g["action"]} for g in gs],
            "n_kpis": sum(g["n_kpis"] for g in gs), "kpis": [k for g in gs for k in g["kpis"]],
            "evidence": [e for g in gs for e in g["evidence"]][:12],
            "findings": [t for g in gs for t in g.get("findings", [])],
            "abb": [a for g in gs for a in g.get("abb", [])][:4],
            "score": round(max(g["score"] for g in gs) + 2 * (len(gs) - 1), 1),
        })
        out.append(merged)
    out.sort(key=lambda d: -d["score"])
    return out


def _apply_findings(groups: list, rows, ctx, types: dict) -> None:
    """Acrescenta os achados da análise das evidências (findings.py) às causas; cria a causa se o achado
    aponta um problema que nenhum KPI marcou (ex.: fonte de tempo na internet com o KPI 'Passed')."""
    fx = findings.analyze(rows)
    ids = {g["id"] for g in groups}
    for gid, f in fx.items():
        if gid not in ids and f.get("assets"):
            groups.append(_finding_group(gid, f, rows, ctx, types))
    for g in groups:
        f = fx.get(g["id"])
        if not f:
            continue
        g["findings"] = list(f["text"])
        if not g.get("synthetic"):
            g["insight"] = g["insight"] + " " + " ".join(f["text"])
        if f.get("action"):
            g["action"] = f["action"]
        if f.get("steps"):
            g["steps"] = list(f["steps"])


def _finding_group(gid: str, f: dict, rows, ctx, types: dict) -> dict:
    m = meta(gid)
    assets = sorted(f["assets"])
    kpi = (m.get("kpis") or [""])[0]
    checked = rows[(rows.kpi == kpi) & (rows.result != "Hidden")].device.nunique() or len(assets)
    score = m["crit"] * SEVERITY_WEIGHT["Warning"] * (1 + math.log2(1 + len(assets)))
    return {
        "id": gid, "title": m["title"], "theme": m["theme"], "page": m["page"], "severity": SEV_PT["Warning"],
        "level": level_of(score), "score": round(score, 1), "criticality": m["crit"], "effort": m["effort"],
        "maintenance": m["maint"], "affected_assets": len(assets), "assets_checked": checked, "scope": "ativos",
        "occurrences": len(assets), "assets_with_error": 0, "assets_with_warning": len(assets), "n_kpis": 1,
        "insight": " ".join(f["text"]), "impact": m["impact"], "action": f.get("action") or m["action"],
        "assets": assets[:40], "kpis": [{"kpi": kpi, "errors": 0, "warnings": len(assets), "uncertain": 0, "devices": assets[:25]}],
        "evidence": [], "abb": roadmap._abb(ctx, [kpi]), "synthetic": True,
    }


def _evidence(rows, group, bad_devices, limit=12):
    out = []
    for kpi, fields in EVIDENCE.get(group, []):
        g = rows[(rows.kpi == kpi) & rows.result.isin(["Error", "Warning", "Uncertain"])]
        for _, r in g.head(200).iterrows():
            vals = [f"{f}: {r.fields.get(f)}" for f in fields if r.fields.get(f) not in (None, "")]
            if vals:
                out.append(f"{r.device} — " + " · ".join(str(v)[:80] for v in vals))
            if len(out) >= limit:
                return out
    return out


def _common_causes(w: pd.DataFrame, types: dict, min_kpis=3, min_assets=2):
    """KPIs que falham exatamente no mesmo conjunto de ativos -> provável causa única."""
    sets = w[w.s >= 1].groupby("kpi").device.apply(frozenset)
    clusters = defaultdict(list)
    for k, devs in sets.items():
        if len(devs) >= min_assets and "800xA" not in devs:
            clusters[devs].append(k)
    out = []
    for devs, kpis in clusters.items():
        if len(kpis) < min_kpis:
            continue
        groups = sorted({group_of(k, *w.loc[w.kpi == k, ["L2", "L3", "L4"]].iloc[0]) for k in kpis})
        themes = sorted({meta(g)["theme"] for g in groups})
        policy = sum(meta(group_of(k, *w.loc[w.kpi == k, ["L2", "L3", "L4"]].iloc[0]))["theme"] == "Segurança"
                     for k in kpis) >= 0.7 * len(kpis)
        out.append({
            "kpis": sorted(kpis), "n_kpis": len(kpis), "assets": sorted(devs), "n_assets": len(devs), "themes": themes,
            "groups": [meta(g)["title"] for g in groups],
            "text": (f"{len(kpis)} verificações falham juntas exatamente nos mesmos {len(devs)} "
                     f"{'computadores' if all(types.get(d) == 'Computador' for d in devs) else 'ativos'}. "
                     + ("Isso indica uma única política (GPO) de segurança não aplicada a esse conjunto: corrigir a GPO "
                        "resolve todas de uma vez." if policy else
                        "Provavelmente é uma causa única (imagem, configuração ou política comum a essas máquinas).")),
        })
    return sorted(out, key=lambda c: -c["n_kpis"] * c["n_assets"])


def _match_context(contexts, cur):
    if not contexts:
        return None
    day = cur.collected_at.date() if cur.collected_at else None
    same = [c for c in contexts if c.collected_at and day and c.collected_at.date() == day]
    if same:
        return same[-1]
    return None


def analyze_client(collections: list, model: dict | None = None, model_meta: dict | None = None, contexts: list | None = None) -> dict:
    cols = sorted(collections, key=lambda c: c.collected_at or datetime.min)
    cur = cols[-1]
    ctx = _match_context(contexts, cur)
    rows = cur.rows
    types = _asset_types(rows)

    checked = rows[rows.result.isin(CHECK_RESULTS)]
    w = checked.assign(s=checked.result.map(SEV_RANK)).groupby(["device", "kpi", "L2", "L3", "L4"], dropna=False).s.max().reset_index()
    w["group"] = [group_of(k, a, b, c) for k, a, b, c in zip(w.kpi, w.L2, w.L3, w.L4)]
    w["theme"] = w.group.map(lambda g: meta(g)["theme"])
    w["type"] = w.device.map(lambda d: types.get(d, "Outro"))
    issues = w[w.s >= 1]
    raw_issue_rows = int(rows.result.isin(["Error", "Warning", "Uncertain"]).sum())

    # ---------------- grupos (causas) ----------------
    groups = []
    for g, gi in issues.groupby("group"):
        m = meta(g)
        checked_g = w[w.group == g]
        assets = sorted(gi.device.unique())
        n_assets = len(assets)
        system_only = assets == ["800xA"]
        denom = checked_g.device.nunique()
        worst = max(gi.s)
        sev = {3: "Error", 2: "Warning", 1: "Uncertain"}[int(worst)]
        n_err = int(gi[gi.s == 3].device.nunique())
        n_warn = int(gi[gi.s == 2].device.nunique())
        occ = int(rows[(rows.kpi.isin(gi.kpi.unique())) & rows.result.isin(["Error", "Warning", "Uncertain"])].shape[0])
        breadth = min(occ, 30) if system_only else n_assets
        score = m["crit"] * SEVERITY_WEIGHT[sev] * (1 + math.log2(1 + breadth))
        tps = set(checked_g.type) - {"Sistema 800xA"}
        noun = "computadores" if tps == {"Computador"} else ("controladores" if tps == {"Controlador"} else "ativos")
        if system_only:
            text = f"No sistema 800xA: {occ} ocorrência(s) de “{m['title']}”."
        else:
            pct = round(100 * n_assets / max(denom, 1))
            text = f"{n_assets} de {denom} {noun} ({pct}%) {m['problem']}."
        kpis = (gi.groupby("kpi").agg(errors=("s", lambda s: int((s == 3).sum())), warnings=("s", lambda s: int((s == 2).sum())),
                                      uncertain=("s", lambda s: int((s == 1).sum())), devices=("device", lambda d: sorted(d)[:25]))
                .reset_index().sort_values(["errors", "warnings"], ascending=False))
        groups.append({
            "id": g, "title": m["title"], "theme": m["theme"], "page": m["page"], "severity": SEV_PT[sev],
            "level": level_of(score), "score": round(score, 1), "criticality": m["crit"], "effort": m["effort"],
            "maintenance": m["maint"], "affected_assets": n_assets, "assets_checked": denom, "scope": "sistema" if system_only else "ativos",
            "occurrences": occ, "assets_with_error": n_err, "assets_with_warning": n_warn,
            "n_kpis": int(gi.kpi.nunique()), "insight": text, "impact": m["impact"], "action": m["action"],
            "assets": assets[:40], "kpis": kpis.to_dict("records"), "evidence": _evidence(rows, g, assets),
            "abb": roadmap._abb(ctx, list(kpis.kpi)),
        })
    _apply_findings(groups, rows, ctx, types)
    groups.sort(key=lambda d: -d["score"])
    for i, g in enumerate(groups, 1):
        g["rank"] = i

    # ---------------- temas ----------------
    themes = []
    for t in catalog.THEMES:
        wt = w[w.theme == t]
        if wt.empty:
            continue
        it = wt[wt.s >= 1]
        gs = [g for g in groups if g["theme"] == t]
        themes.append({
            "theme": t, "checks": int(len(wt)), "errors": int((wt.s == 3).sum()), "warnings": int((wt.s == 2).sum()),
            "uncertain": int((wt.s == 1).sum()), "assets_affected": int(it.device.nunique()),
            "health": round(100 * (1 - wt.s.map({0: 0, 1: .25, 2: .5, 3: 1}).mean()), 1),
            "score": round(sum(g["score"] for g in gs), 1), "groups": len(gs),
            "top_group": gs[0]["title"] if gs else None,
        })
    themes.sort(key=lambda d: -d["score"])

    # ---------------- modelo, obsolescência ----------------
    pred = predict(model, cur) if model else pd.DataFrame(columns=["device", "risk_pred", "risk_level", "score_now", "hidden_risk"])
    pred_map = pred.set_index("device").to_dict("index") if len(pred) else {}
    obs = obsolescence.analyze(cur)
    obs_assets = {o["asset"] for o in obs if o["level"] >= 2}

    # ---------------- ativos ----------------
    P = computer_features(rows)
    Pm = P.set_index("device").to_dict("index") if len(P) else {}
    C = controller_features(rows)
    Cm = C.set_index("device").to_dict("index") if len(C) else {}
    gscore = {g["id"]: (meta(g["id"])["crit"]) for g in groups}
    assets = []
    for dev, ai in issues.groupby("device"):
        gs = ai.groupby("group").s.max()
        parts = {g: gscore.get(g, 1) * {3: 3, 2: 1.5, 1: .5}[int(s)] for g, s in gs.items()}
        pol = [v for g, v in parts.items() if g.startswith("sec_")]  # políticas (GPO) contam como uma causa só
        a_score = sum(v for g, v in parts.items() if not g.startswith("sec_")) + (max(pol) + 0.5 * (len(pol) - 1) if pol else 0)
        top = sorted(gs.index, key=lambda g: -gscore.get(g, 1) * gs[g])[:5]
        pm = pred_map.get(dev, {})
        info = Pm.get(dev, {})
        assets.append({
            "name": dev, "type": types.get(dev, "Outro"), "role": info.get("role") or (Cm.get(dev, {}).get("ctrl_type") or ""),
            "issues": int(len(ai)), "errors": int((ai.s == 3).sum()), "warnings": int((ai.s == 2).sum()),
            "groups": int(len(gs)), "score": round(a_score, 1), "level": asset_level(a_score),
            "themes": sorted(set(ai.theme)), "top_issues": [meta(g)["title"] for g in top],
            "security_errors": int(((ai.theme == "Segurança") & (ai.s == 3)).sum()),
            "risk_pred": pm.get("risk_pred"), "risk_level": pm.get("risk_level"), "score_now": pm.get("score_now"),
            "hidden_risk": bool(pm.get("hidden_risk", False)), "obsolete": dev in obs_assets,
        })
    assets.sort(key=lambda a: -a["score"])
    real_assets = [a for a in assets if a["type"] != "Sistema 800xA"]
    tot = sum(a["score"] for a in real_assets) or 1
    n20 = max(1, round(0.2 * len(real_assets)))
    pareto = round(100 * sum(a["score"] for a in real_assets[:n20]) / tot)

    computers = list(Pm) or [k for k, v in types.items() if v == "Computador"]
    controllers = list(Cm) or [k for k, v in types.items() if v == "Controlador"]
    hidx = health_index(cur)
    common = _common_causes(w, types)

    # ---------------- tendência (check) ----------------
    tr = trend.compare(cols, health_index)

    # ---------------- páginas ----------------
    def page_groups(p):
        return [g for g in groups if g["page"] == p]

    merged_all = [dict(g) for g in _merge_same_cause(groups)]
    top = [dict(g) for g in merged_all[:8]]
    for i, g in enumerate(top, 1):
        g["priority"] = i
    crit_n = sum(1 for g in groups if g["level"] in ("crítica", "alta"))
    overview_head = (f"O agente resumiu {raw_issue_rows} ocorrências em {len(issues)} verificações com problema e "
                     f"{len(groups)} causas. {crit_n} precisam de ação prioritária; a primeira é "
                     f"“{top[0]['title']}”." if groups else "Nenhum problema encontrado nesta coleta.")
    conc = (f"{pareto}% da pontuação de risco está concentrada em {n20} dos {len(real_assets)} ativos com problema "
            f"(20% mais afetados).") if real_assets else ""

    health_groups = page_groups("saude")
    pc_table = []
    for d, info in Pm.items():
        pm = pred_map.get(d, {})
        pc_table.append({"name": d, "role": info.get("role", ""), "virtual": bool(info.get("is_virtual")),
                         "cpu": info.get("cpu_load_avg"), "ram": info.get("ram_used_pct"), "disk": info.get("sysdisk_used_pct"),
                         "log_events": info.get("log_event_count"), "services_stopped": info.get("services_stopped"),
                         "score_now": pm.get("score_now"), "risk_pred": pm.get("risk_pred"), "risk_level": pm.get("risk_level")})
    pc_table.sort(key=lambda r: -(r["risk_pred"] or 0))
    ctrl_table = [{"name": d, "type": i.get("ctrl_type"), "cpu": i.get("total_cpu_load_pct"), "cyclic": i.get("cyclic_load_max"),
                   "heap": i.get("heap_used_pct"), "time_quality": i.get("time_quality"),
                   "upgrade_due": bool(i.get("robustness_upgrade_due")), "revision": i.get("hw_revision")} for d, i in Cm.items()]
    ctrl_table.sort(key=lambda r: -(r["cpu"] or 0))

    risk_groups = page_groups("riscos")
    sec_breakdown = [{"group": g["title"], "assets": g["affected_assets"], "kpis": g["n_kpis"], "level": g["level"]}
                     for g in risk_groups if g["theme"] == "Segurança"]
    exposed = sorted([a for a in real_assets if a["security_errors"] > 0], key=lambda a: -a["security_errors"])[:15]

    upd_groups = page_groups("atualizacoes")
    roll = rows[(rows.kpi == "ABB Software Rollups, xA") & (rows.result == "Warning")].groupby("device").size() \
        .sort_values(ascending=False)
    obs_counts = pd.Series([o["status"] for o in obs]).value_counts().to_dict() if obs else {}

    maint = [g for g in groups if g["maintenance"]]
    for g in maint:
        g_q = round(g["score"] / EFFORT_W[g["effort"]], 1)
        g["quick_win_score"] = g_q
        g["quick_win"] = g["effort"] == "baixo" and g["level"] in ("crítica", "alta", "média")
    maint.sort(key=lambda g: -g["quick_win_score"])
    hidden = [r for r in pc_table if pred_map.get(r["name"], {}).get("hidden_risk") is True]
    ctrl_hot = [c for c in ctrl_table if (c["cpu"] or 0) >= 70 or (c["heap"] or 0) >= 60 or (c["cyclic"] or 0) >= 50]

    roles = {d: (i.get("role") or "") for d, i in Pm.items()}
    rmap = roadmap.build(merged_all, ctx, obs, tr, roles, types)
    ranked = [r for r in pc_table if r["risk_pred"] is not None]
    predictive = {
        "model_available": bool((model_meta or {}).get("available")),
        "top_risk": sorted(ranked, key=lambda r: -(r["risk_pred"] or 0))[:5],
        "hidden_risk": hidden[:10],
        "forecast": tr.get("forecast") if tr.get("available") else None,
        "text": (f"O modelo estimou o risco de {len(ranked)} computadores: "
                 f"{sum(1 for r in ranked if r['risk_level'] == 'alto')} com risco alto e {len(hidden)} com risco se formando "
                 f"(previsto acima do atual)." if ranked else "Modelo indisponível para estes dados.")
                + (f" Tendência: índice de saúde previsto para a próxima coleta ≈ {tr['forecast']['health_next']}."
                   if tr.get("available") and tr.get("forecast") else
                   " A previsão no tempo aparece quando houver duas ou mais coletas deste cliente."),
    }

    def headline(gs, empty):
        if not gs:
            return empty
        g = gs[0]
        return f"{len(gs)} causa(s) nesta área. A mais importante é “{g['title']}” ({g['level']}): {g['insight']}"

    pages = {
        "visao_geral": {
            "title": PAGES["visao_geral"], "headline": overview_head, "concentration": conc,
            "priorities": top, "themes": themes, "top_assets": real_assets[:12],
            "common_causes": common[:6],
        },
        "saude": {
            "title": PAGES["saude"], "headline": headline(health_groups, "Nenhum problema de saúde encontrado."),
            "groups": health_groups, "computers": pc_table, "controllers": ctrl_table,
            "themes": [t for t in themes if t["theme"] not in ("Segurança", "Atualizações")],
        },
        "riscos": {
            "title": PAGES["riscos"], "headline": headline(risk_groups, "Nenhum risco operacional encontrado."),
            "groups": risk_groups, "security_breakdown": sec_breakdown, "common_causes": common, "exposed_assets": exposed,
        },
        "atualizacoes": {
            "title": PAGES["atualizacoes"], "headline": headline(upd_groups, "Nenhuma atualização pendente."),
            "groups": upd_groups, "obsolescence": obs, "obsolescence_counts": obs_counts,
            "rollups_by_asset": [{"name": k, "pending": int(v)} for k, v in roll.head(20).items()],
        },
        "manutencao": {
            "title": PAGES["manutencao"],
            "headline": (f"{sum(1 for g in maint if g['quick_win'])} ganho(s) rápido(s) de baixo esforço e "
                         f"{len(hidden)} computador(es) com risco previsto acima do atual."),
            "opportunities": maint, "hidden_risk": hidden, "controllers_hot": ctrl_hot,
            "risk_ranking": pc_table[:20],
        },
        "roadmap": {"title": "Roadmap de ações", "headline": rmap["summary"], **rmap},
    }

    out = {
        "schema": 1, "generated_at": datetime.now().isoformat(timespec="seconds"),
        "client": cur.client, "sid": cur.sid, "source_file": cur.source_file,
        "collected_at": cur.collected_at.isoformat() if cur.collected_at else None,
        "analyzer_version": cur.analyzer_version, "collections_found": len(cols),
        "summary": {
            "health_index": hidx, "computers": len(computers), "controllers": len(controllers),
            "assets_with_issues": len(real_assets), "kpis_checked": int(rows.kpi.nunique()),
            "checks": int(len(w)), "issue_rows": raw_issue_rows, "issue_checks": int(len(issues)),
            "errors": int((w.s == 3).sum()), "warnings": int((w.s == 2).sum()), "groups": len(groups),
            "priority_groups": crit_n, "critical_assets": sum(1 for a in real_assets if a["level"] in ("crítica", "alta")),
            "obsolete_assets": len(obs_assets), "hidden_risk_assets": len(hidden),
        },
        "trend": tr, "model": model_meta or {"available": False, "reason": "Modelo não treinado."},
        "predictive": predictive,
        "context": ctx.to_dict() if ctx else None,
        "pipeline": ["leitura", "análise preditiva", "insights", "dashboard", "roadmap"],
        "pages": pages, "assets": assets, "groups": groups,
    }
    return _clean(out)
