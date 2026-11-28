"""Features numéricas por ativo (computador e controlador AC 800M) a partir de uma coleta."""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

_UNIT = {"B": 1, "KiB": 2**10, "MiB": 2**20, "GiB": 2**30, "TiB": 2**40, "PiB": 2**50}


def num(x) -> float:
    """Converte '15.25 GiB' -> 15.25 (em GiB), '2.77' -> 2.77, vazio -> NaN."""
    if x is None:
        return np.nan
    if isinstance(x, (int, float)):
        return float(x)
    s = str(x).strip()
    m = re.match(r"^(-?[\d.,]+)\s*(B|KiB|MiB|GiB|TiB|PiB)$", s)
    if m:
        return float(m.group(1).replace(",", "")) * _UNIT[m.group(2)] / 2**30
    try:
        return float(s.replace(",", ""))
    except ValueError:
        return np.nan


# KPIs cujo resultado é derivado diretamente de uma feature: ficam fora do alvo do modelo (evita vazamento)
LEAK_KPIS = {"CPU Load, xA", "Physical RAM Utilization, xA", "Virtual RAM Utilization, xA", "System Disk Utilization, xA",
             "Non-System Disks Utilization, xA", "800xA Temp Disk Utilization, xA", "Erroneous Incoming Packets, xA",
             "Erroneous Outgoing Packets, xA", "Discarded Incoming Packets, xA", "Discarded Outgoing Packets, xA",
             "Time synchronization Quality, xA", "Important Windows Log Events, xA", "Mandatory Windows Services, xA",
             "Auto-Start Processes, xA", "Processes Virtual RAM, xA"}

SEV = {"Passed": 0, "Uncertain": 0, "Warning": 1, "Error": 2}


def _field(rows: pd.DataFrame, kpi: str, name: str, agg="first", filt=None) -> pd.Series:
    g = rows[rows.kpi == kpi]
    if filt is not None and len(g):
        g = g[g.fields.map(filt)]
    if g.empty:
        return pd.Series(dtype=float)
    return g.assign(v=g.fields.map(lambda f: num(f.get(name)))).groupby("device").v.agg(agg)


def _count(rows, kpi, visible_only=False):
    g = rows[rows.kpi == kpi]
    if visible_only:
        g = g[g.result != "Hidden"]
    return g.groupby("device").size()


def computer_features(rows: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por computador (dispositivos presentes no KPI 'CPU Load, xA')."""
    devs = rows.loc[rows.kpi == "CPU Load, xA", "device"].drop_duplicates()
    P = pd.DataFrame(index=pd.Index(devs, name="device"))
    if len(P) == 0:
        return P.reset_index()
    P["cpu_load_avg"] = _field(rows, "CPU Load, xA", "CPU load (average)")
    P["cpu_cores"] = _field(rows, "CPU Load, xA", "Cores")
    cl = rows[rows.kpi == "CPU Load, xA"].drop_duplicates("device").set_index("device")
    cores = cl.fields.map(lambda f: [num(v) for k, v in f.items() if re.match(r"Core\d+$", k)])
    P["cpu_core_max"] = cores.map(lambda c: np.nanmax(c) if len(c) else np.nan)
    P["ram_total_gib"] = _field(rows, "Physical RAM Utilization, xA", "Physical memory total")
    P["ram_used_pct"] = 100 - _field(rows, "Physical RAM Utilization, xA", "Physical memory available [%]")
    P["vram_used_pct"] = 100 - _field(rows, "Virtual RAM Utilization, xA", "Virtual memory available [%]")
    P["sysdisk_size_gib"] = _field(rows, "System Disk Utilization, xA", "Size", filt=lambda f: f.get("Drive Letter") == "C:")
    P["sysdisk_used_pct"] = _field(rows, "System Disk Utilization, xA", "Disk utilization [%]", filt=lambda f: f.get("Drive Letter") == "C:")
    P["datadisk_used_pct_max"] = _field(rows, "Non-System Disks Utilization, xA", "Disk utilization [%]", "max")
    P["net_adapters"] = _count(rows, "Erroneous Incoming Packets, xA")
    P["net_in_errors"] = _field(rows, "Erroneous Incoming Packets, xA", "In errors", "sum")
    P["net_in_discards"] = _field(rows, "Discarded Incoming Packets, xA", "In discards", "sum")
    P["n_processes"] = _count(rows, "Processes Virtual RAM, xA")
    P["proc_vmem_total_gib"] = _field(rows, "Processes Virtual RAM, xA", "Virtual Memory", "sum")
    P["proc_vmem_max_gib"] = _field(rows, "Processes Virtual RAM, xA", "Virtual Memory", "max")
    P["time_diff_s"] = _field(rows, "Time synchronization Quality, xA", "Time difference [s]").abs()
    ev = rows[(rows.kpi == "Important Windows Log Events, xA") & (rows.result == "Error")]
    P["log_event_types"] = ev.groupby("device").size()
    P["log_event_count"] = ev.assign(v=ev.fields.map(lambda f: num(f.get("Count")))).groupby("device").v.sum()
    crit = ev[ev.fields.map(lambda f: f.get("Type") == "Critical")]
    P["log_critical_count"] = crit.assign(v=crit.fields.map(lambda f: num(f.get("Count")))).groupby("device").v.sum()
    sv = rows[(rows.kpi == "Mandatory Windows Services, xA") & (rows.result != "Hidden")]
    P["services_monitored"] = sv.groupby("device").size()
    P["services_stopped"] = sv[sv.fields.map(lambda f: f.get("Status") != "Running")].groupby("device").size()
    P["autostart_procs"] = _count(rows, "Auto-Start Processes, xA")
    P["abb_sw_packages"] = _count(rows, "ABB Software Consistency, xA")
    P["abb_rollups_pending"] = rows[(rows.kpi == "ABB Software Rollups, xA") & (rows.result == "Warning")].groupby("device").size()
    P["thirdparty_sw"] = _count(rows, "Third-party software list")
    P["ports_listening"] = _count(rows, "Open Ports (state Listening)", True)
    P["ports_established"] = _count(rows, "Active Ports (state Established)", True)
    P["ports_time_wait"] = _count(rows, "Connection closed at local endpoint (state Time_wait)", True)
    P["firewall_rules"] = _count(rows, "Rules")
    vm = rows[(rows.kpi == "CPU Load, VMw") & (rows.result != "Hidden")].device.unique()
    P["is_virtual"] = P.index.isin(vm).astype(int)
    P["vm_cpu_load_pct"] = _field(rows, "CPU Load, VMw", "Total CPU Load (%)").where(P.is_virtual == 1)
    P["vm_active_mem_pct"] = _field(rows, "Active Memory, VMw", "Active Memory (%)").where(P.is_virtual == 1)
    role = rows[rows.kpi == "Graphic Card RAM Size, xA"].assign(r=lambda g: g.fields.map(lambda f: f.get("PC node role", ""))) \
        .groupby("device").r.first()
    P["role"] = role.reindex(P.index).fillna("")
    P["role_server"] = P.role.str.contains("Server|Aspect|Connectivity", case=False).astype(int)
    osn = rows[rows.kpi == "Operating System, xA"].assign(o=lambda g: g.fields.map(lambda f: f.get("Name", ""))).groupby("device").o.first()
    P["os"] = osn.reindex(P.index).fillna("")
    counts = [c for c in P.columns if c in ("log_event_types", "log_event_count", "log_critical_count", "services_stopped",
                                             "autostart_procs", "abb_rollups_pending", "thirdparty_sw", "ports_listening",
                                             "ports_established", "ports_time_wait", "firewall_rules", "abb_sw_packages")]
    P[counts] = P[counts].fillna(0)
    return P.reset_index()


def targets(rows: pd.DataFrame, devices) -> pd.DataFrame:
    """Score de saúde por dispositivo: 2*erros + avisos nos KPIs de performance (completo e sem vazamento)."""
    r = rows[rows.device.isin(devices) & rows.result.isin(SEV) & (rows.L2 == "Performance")]
    w = r.assign(s=r.result.map(SEV)).groupby(["device", "kpi"]).s.max().reset_index()
    full = w.groupby("device").s.sum()
    nl = w[~w.kpi.isin(LEAK_KPIS)].groupby("device").s.sum()
    return pd.DataFrame({"health_score": full, "health_score_nl": nl}).reindex(list(devices)).fillna(0)


def controller_features(rows: pd.DataFrame) -> pd.DataFrame:
    devs = rows.loc[rows.kpi == "Total System Load, AC8M", "device"].drop_duplicates()
    C = pd.DataFrame(index=pd.Index(devs, name="device"))
    if len(C) == 0:
        return C.reset_index()
    tl = rows[rows.kpi == "Total System Load, AC8M"]
    C["ctrl_type"] = tl.assign(t=tl.fields.map(lambda f: f.get("Controller type"))).groupby("device").t.first()
    C["total_cpu_load_pct"] = _field(rows, "Total System Load, AC8M", "Total CPU load [%]")
    C.loc[C.total_cpu_load_pct < 0, "total_cpu_load_pct"] = np.nan
    C["cyclic_load_max"] = _field(rows, "Cyclic Load, AC8M", "Cyclic load", "max")
    C["ram_size_mib"] = _field(rows, "Memory Consumption, AC8M", "RAM size") * 1024
    C["heap_used_pct"] = _field(rows, "Memory Consumption, AC8M", "Used heap size of memory (%)")
    C["mms_connections"] = _field(rows, "Number of MMS Connections, AC8M", "Number of connections")
    C["mms_tps"] = _field(rows, "MMS Communication Load, AC8M", "Transactions per sec")
    cs = rows[rows.kpi == "Clock Synchronization, AC8M"]
    C["time_quality"] = cs.assign(t=cs.fields.map(lambda f: f.get("Time quality"))).groupby("device").t.first()
    C["no_clock_sync"] = cs.assign(n=cs.fields.map(lambda f: str(f.get("Synch protocol", "")).lower() == "no synch")) \
        .groupby("device").n.max().astype(float)
    rob = rows[rows.kpi == "Robustness Upgrade, AC8M"]
    rob = rob.assign(dev=rob.fields.map(lambda f: f.get("Name")), w=(rob.result == "Warning").astype(float),
                     rev=rob.fields.map(lambda f: f.get("Product Revision")))
    C["robustness_upgrade_due"] = rob.groupby("dev").w.max()
    C["hw_revision"] = rob.groupby("dev").rev.first()
    C["robustness_upgrade_due"] = C.robustness_upgrade_due.fillna(0)
    return C.reset_index()
