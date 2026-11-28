"""Análise de equipamentos e software obsoletos (só com o que a coleta informa, sem suposições externas)."""
from __future__ import annotations

from datetime import datetime

import pandas as pd


def _date(s):
    if not s:
        return None
    for fmt in ("%m/%d/%Y %I:%M:%S %p", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(str(s).strip(), fmt)
        except ValueError:
            pass
    return None


def analyze(collection, horizon_months: int = 24) -> list[dict]:
    rows, ref = collection.rows, collection.collected_at or datetime.now()
    out = []
    # ---- computadores: sistema operacional e patches
    osr = rows[rows.kpi == "Operating System, xA"].drop_duplicates("device").set_index("device")
    life = rows[rows.kpi == "Windows OS Lifecycle"].drop_duplicates("device").set_index("device")
    patch = rows[rows.kpi == "Last Security Patch Installation, xA"].drop_duplicates("device").set_index("device")
    for dev in sorted(set(osr.index) | set(life.index)):
        f_os = osr.fields.get(dev, {}) if dev in osr.index else {}
        f_lf = life.fields.get(dev, {}) if dev in life.index else {}
        f_pt = patch.fields.get(dev, {}) if dev in patch.index else {}
        name = f_os.get("Name") or f_lf.get("OS name") or f_pt.get("OSCaption") or ""
        build = f_os.get("OSHSIVersion") or f_lf.get("OS build") or ""
        eol = _date(f_lf.get("End of life")) or _date(f_pt.get("OS Eol"))
        last_patch = _date(f_pt.get("Last Patch Date"))
        reasons, level = [], 0
        if dev in osr.index and osr.result[dev] == "Error":
            reasons.append("versão do Windows não homologada para este 800xA"); level = max(level, 3)
        if dev in life.index and life.result[dev] in ("Warning", "Uncertain") and not eol:
            reasons.append("sem data de fim de suporte conhecida para esta versão"); level = max(level, 2)
        if eol:
            months = (eol.year - ref.year) * 12 + eol.month - ref.month
            if months < 0:
                reasons.append(f"suporte do Windows terminou em {eol:%m/%Y}"); level = max(level, 3)
            elif months <= horizon_months:
                reasons.append(f"suporte do Windows termina em {eol:%m/%Y} ({months} meses)"); level = max(level, 2)
        if last_patch is None and dev in patch.index and patch.result[dev] in ("Error", "Uncertain"):
            reasons.append("sem registro de instalação de patch"); level = max(level, 1)
        elif last_patch is not None and (ref - last_patch).days > 180:
            reasons.append(f"último patch há {(ref - last_patch).days} dias"); level = max(level, 2)
        if reasons:
            out.append(dict(asset=dev, type="Computador", model=f"{name} {build}".strip(),
                            eol=eol.strftime("%Y-%m-%d") if eol else None,
                            last_patch=last_patch.strftime("%Y-%m-%d") if last_patch else None,
                            status=["", "atenção", "planejar", "crítico"][level], level=level, reasons=reasons))
    # ---- controladores AC 800M
    rob = rows[(rows.kpi == "Robustness Upgrade, AC8M") & (rows.result.isin(["Warning", "Error", "Passed"]))]
    for _, r in rob.iterrows():
        f = r.fields
        if r.result in ("Warning", "Error") or str(f.get("HW Upgrade Possible", "")).upper() == "YES":
            out.append(dict(asset=f.get("Name") or r.device, type="Controlador AC 800M",
                            model=f"{f.get('Device Type', '')} rev. {f.get('Product Revision', '?')}", eol=None, last_patch=None,
                            status="planejar", level=2,
                            reasons=["upgrade de robustez de hardware disponível (revisão antiga)"]))
    return sorted(out, key=lambda d: (-d["level"], d["asset"]))
