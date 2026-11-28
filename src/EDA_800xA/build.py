"""Monta a base por dispositivo (computadores e controladores AC 800M) a partir do long table."""
import os
BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(BASE, '..', '..'))
RAW = os.environ.get('KPI_DIR', os.path.join(ROOT, 'data', '800xA', 'brutos'))
WORK = os.path.join(ROOT, 'data', '800xA', 'processado')
os.makedirs(WORK, exist_ok=True)
import pickle, re
import numpy as np
import pandas as pd

D = pickle.load(open(os.path.join(WORK, 'raw.pkl'), 'rb'))
df = D['df']
df = df[df.result.notna()].copy()
toc = pd.read_pickle(os.path.join(WORK, 'toc.pkl'))
cat = toc.dropna(subset=['KPI']).drop_duplicates('KPI').set_index('KPI')[['L2', 'L3', 'L4']]
df['L2'] = df.kpi.map(cat.L2)
df['L3'] = df.kpi.map(cat.L3)

UNIT = {'B': 1, 'KiB': 2**10, 'MiB': 2**20, 'GiB': 2**30, 'TiB': 2**40, 'PiB': 2**50}


def num(x):
    if x is None:
        return np.nan
    if isinstance(x, (int, float)):
        return float(x)
    s = str(x).strip()
    m = re.match(r'^(-?[\d.,]+)\s*(B|KiB|MiB|GiB|TiB|PiB)$', s)
    if m:
        return float(m.group(1).replace(',', '')) * UNIT[m.group(2)] / 2**30  # -> GiB
    try:
        return float(s.replace(',', ''))
    except ValueError:
        return np.nan


def field(kpi, name, agg='first', filt=None):
    g = df[df.kpi == kpi]
    if filt is not None:
        g = g[g.fields.map(filt)]
    v = g.assign(v=g.fields.map(lambda f: num(f.get(name))))
    return v.groupby(['client', 'device']).v.agg(agg)


key = ['client', 'device']
# ---------------- COMPUTADORES ----------------
pcs = df[df.kpi == 'CPU Load, xA'][key].drop_duplicates()
P = pcs.set_index(key)
P['cpu_load_avg'] = field('CPU Load, xA', 'CPU load (average)')
P['cpu_cores'] = field('CPU Load, xA', 'Cores')
cl = df[df.kpi == 'CPU Load, xA'].copy()
cl['cores'] = cl.fields.map(lambda f: [num(v) for k, v in f.items() if re.match(r'Core\d+$', k)])
cl = cl.set_index(key)
P['cpu_core_max'] = cl.cores.map(np.nanmax)
P['cpu_core_std'] = cl.cores.map(np.nanstd)
P['ram_total_gib'] = field('Physical RAM Utilization, xA', 'Physical memory total')
P['ram_used_pct'] = 100 - field('Physical RAM Utilization, xA', 'Physical memory available [%]')
P['vram_max_gib'] = field('Virtual RAM Utilization, xA', 'Virtual memory max size')
P['vram_used_pct'] = 100 - field('Virtual RAM Utilization, xA', 'Virtual memory available [%]')
P['sysdisk_size_gib'] = field('System Disk Utilization, xA', 'Size', filt=lambda f: f.get('Drive Letter') == 'C:')
P['sysdisk_used_pct'] = field('System Disk Utilization, xA', 'Disk utilization [%]', filt=lambda f: f.get('Drive Letter') == 'C:')
P['datadisk_used_pct_max'] = field('Non-System Disks Utilization, xA', 'Disk utilization [%]', 'max')
P['tempdisk_used_pct'] = field('800xA Temp Disk Utilization, xA', 'Utilization [%]')
P['net_adapters'] = df[df.kpi == 'Erroneous Incoming Packets, xA'].groupby(key).size()
P['net_in_errors'] = field('Erroneous Incoming Packets, xA', 'In errors', 'sum')
P['net_out_errors'] = field('Erroneous Outgoing Packets, xA', 'Out errors', 'sum')
P['net_in_discards'] = field('Discarded Incoming Packets, xA', 'In discards', 'sum')
P['net_out_discards'] = field('Discarded Outgoing Packets, xA', 'Out discards', 'sum')
P['n_processes'] = df[df.kpi == 'Processes Virtual RAM, xA'].groupby(key).size()
P['proc_vmem_total_gib'] = field('Processes Virtual RAM, xA', 'Virtual Memory', 'sum')
P['proc_vmem_max_gib'] = field('Processes Virtual RAM, xA', 'Virtual Memory', 'max')
P['time_diff_s'] = field('Time synchronization Quality, xA', 'Time difference [s]').abs()
ev = df[df.kpi == 'Important Windows Log Events, xA']
ev = ev[ev.result == 'Error']
P['log_event_types'] = ev.groupby(key).size()
P['log_event_count'] = ev.assign(v=ev.fields.map(lambda f: num(f.get('Count')))).groupby(key).v.sum()
P['log_critical_count'] = ev[ev.fields.map(lambda f: f.get('Type') == 'Critical')].assign(
    v=lambda g: g.fields.map(lambda f: num(f.get('Count')))).groupby(key).v.sum()
sv = df[(df.kpi == 'Mandatory Windows Services, xA') & (df.result != 'Hidden')]
P['services_monitored'] = sv.groupby(key).size()
P['services_stopped'] = sv[sv.fields.map(lambda f: f.get('Status') != 'Running')].groupby(key).size()
P['crash_folder_gib'] = field('Crash File Size, xA', '800xA crash folder size') / 2**30
P['exception_folder_gib'] = field('Exception File Size, xA', '800xA exception Folder size') / 2**30
P['autostart_procs'] = df[df.kpi == 'Auto-Start Processes, xA'].groupby(key).size()
P['abb_sw_packages'] = df[df.kpi == 'ABB Software Consistency, xA'].groupby(key).size()
P['abb_rollups_pending'] = df[(df.kpi == 'ABB Software Rollups, xA') & (df.result == 'Warning')].groupby(key).size()
P['thirdparty_sw'] = df[df.kpi == 'Third-party software list'].groupby(key).size()
vis = df.result != 'Hidden'
P['ports_listening'] = df[(df.kpi == 'Open Ports (state Listening)') & vis].groupby(key).size()
P['ports_established'] = df[(df.kpi == 'Active Ports (state Established)') & vis].groupby(key).size()
P['ports_time_wait'] = df[(df.kpi == 'Connection closed at local endpoint (state Time_wait)') & vis].groupby(key).size()
P['firewall_rules'] = df[df.kpi == 'Rules'].groupby(key).size()
vm = df[(df.kpi == 'CPU Load, VMw') & (df.result != 'Hidden')][key].drop_duplicates()
P['is_virtual'] = 0
P.loc[pd.MultiIndex.from_frame(vm).intersection(P.index), 'is_virtual'] = 1
P['vm_cpu_load_pct'] = field('CPU Load, VMw', 'Total CPU Load (%)', filt=lambda f: True)
P['vm_active_mem_pct'] = field('Active Memory, VMw', 'Active Memory (%)')
P['vm_stolen_ms'] = field('CPU Stolen Time, VMw', 'Stolen Time (ms)')
P.loc[P.is_virtual == 0, ['vm_cpu_load_pct', 'vm_active_mem_pct', 'vm_stolen_ms']] = np.nan
role = df[df.kpi == 'Graphic Card RAM Size, xA'].assign(r=lambda g: g.fields.map(lambda f: f.get('PC node role', ''))).groupby(key).r.first()
P['role'] = role
P['role_server'] = P.role.fillna('').str.contains('Server|Aspect|Connectivity', case=False).astype(int)
P['role_client'] = P.role.fillna('').str.contains('Client|Workstation', case=False).astype(int)
P['role_dc'] = P.role.fillna('').str.contains('Domain Controller', case=False).astype(int)
osn = df[df.kpi == 'Operating System, xA'].assign(o=lambda g: g.fields.map(lambda f: f.get('Name', ''))).groupby(key).o.first()
P['os'] = osn

# ---- resultados por dispositivo (alvos) ----
dev_res = df.set_index(key).index.isin(P.index)
R = df[dev_res & df.result.isin(['Error', 'Warning', 'Uncertain', 'Passed'])]
# o resultado de KPI é por linha; agregamos por (dispositivo, KPI) pegando o pior
sev = {'Passed': 0, 'Uncertain': 0, 'Warning': 1, 'Error': 2}
R = R.assign(s=R.result.map(sev))
worst = R.groupby(key + ['kpi', 'L2']).s.max().reset_index()
for grp, name in [('Performance', 'perf'), ('Software', 'sw'), ('Security', 'sec')]:
    w = worst[worst.L2 == grp]
    P[f'{name}_errors'] = w[w.s == 2].groupby(key).size()
    P[f'{name}_warnings'] = w[w.s == 1].groupby(key).size()
    P[f'{name}_kpis_checked'] = w.groupby(key).size()
cnt_cols = [c for c in P.columns if c.endswith(('_errors', '_warnings')) or c in (
    'log_event_types', 'log_event_count', 'log_critical_count', 'services_stopped', 'autostart_procs',
    'abb_rollups_pending', 'thirdparty_sw', 'ports_listening', 'ports_established', 'ports_time_wait', 'firewall_rules', 'abb_sw_packages')]
P[cnt_cols] = P[cnt_cols].fillna(0)
P['health_score'] = 2 * P.perf_errors + P.perf_warnings  # alvo contínuo (quanto maior, pior)
P['at_risk'] = (P.perf_errors > 0).astype(int)  # alvo binário
# KPIs cujo resultado é calculado diretamente a partir de uma feature numérica (risco de vazamento)
LEAK_KPIS = ['CPU Load, xA', 'Physical RAM Utilization, xA', 'Virtual RAM Utilization, xA',
             'System Disk Utilization, xA', 'Non-System Disks Utilization, xA', '800xA Temp Disk Utilization, xA',
             'Erroneous Incoming Packets, xA', 'Erroneous Outgoing Packets, xA', 'Discarded Incoming Packets, xA',
             'Discarded Outgoing Packets, xA', 'Time synchronization Quality, xA', 'Important Windows Log Events, xA',
             'Mandatory Windows Services, xA', 'Auto-Start Processes, xA', 'Processes Virtual RAM, xA']
LEAK_KPIS += [k for k in df.kpi.unique() if str(k).endswith('VMw')]
wp = worst[(worst.L2 == 'Performance') & ~worst.kpi.isin(LEAK_KPIS)]
P['health_score_nl'] = (2 * wp[wp.s == 2].groupby(key).size()).reindex(P.index).fillna(0) + \
    wp[wp.s == 1].groupby(key).size().reindex(P.index).fillna(0)
worst_pc = worst[worst.set_index(key).index.isin(P.index)]
P = P.reset_index()

# ---------------- CONTROLADORES AC 800M ----------------
ctrl = df[df.kpi == 'Total System Load, AC8M'][key].drop_duplicates()
C = ctrl.set_index(key)
C['ctrl_type'] = df[df.kpi == 'Total System Load, AC8M'].assign(t=lambda g: g.fields.map(lambda f: f.get('Controller type'))).groupby(key).t.first()
C['total_cpu_load_pct'] = field('Total System Load, AC8M', 'Total CPU load [%]')
C.loc[C.total_cpu_load_pct < 0, 'total_cpu_load_pct'] = np.nan
C['cyclic_load_max'] = field('Cyclic Load, AC8M', 'Cyclic load', 'max')
C['ram_size_mib'] = field('Memory Consumption, AC8M', 'RAM size') * 1024
C['heap_used_pct'] = field('Memory Consumption, AC8M', 'Used heap size of memory (%)')
C['mms_connections'] = field('Number of MMS Connections, AC8M', 'Number of connections')
C['mms_tps'] = field('MMS Communication Load, AC8M', 'Transactions per sec')
iac = df[df.kpi == 'IAC Variables Update Rate, AC8M'].copy()
iac['dev'] = iac.fields.map(lambda f: f.get('Controller'))
iac['diff'] = iac.fields.map(lambda f: num(f.get('Transaction Rate Diff. [%]')))
iac['rate'] = iac.fields.map(lambda f: num(f.get('Actual Rate [1/s]')))
ig = iac.groupby(['client', 'dev'])
C['iac_links'] = ig.size().rename_axis(key)
C['iac_rate_diff_max'] = ig['diff'].max().abs().rename_axis(key)
C['iac_rate_total'] = ig['rate'].sum().rename_axis(key)
cs = df[df.kpi == 'Clock Synchronization, AC8M'].copy()
cs['tq'] = cs.fields.map(lambda f: f.get('Time quality'))
C['time_quality'] = cs.groupby(key).tq.first()
C['no_clock_sync'] = cs.assign(n=cs.fields.map(lambda f: str(f.get('Synch protocol', '')).lower() == 'no synch')).groupby(key).n.max().astype(float)
C['ctrl_redundant'] = df[df.kpi == 'Redundant Processor-Unit Matching, AC8M'].assign(
    b=lambda g: g.fields.map(lambda f: 1.0 if f.get('Backup Controller Type') else 0.0)).groupby(key).b.max()
rob = df[df.kpi == 'Robustness Upgrade, AC8M'].assign(dev=lambda g: g.fields.map(lambda f: f.get('Name')),
                                                       w=lambda g: (g.result == 'Warning').astype(float))
C['robustness_upgrade_due'] = rob.groupby(['client', 'dev']).w.max().rename_axis(key)
Rc = df[df.kpi.str.endswith('AC8M') & df.result.isin(['Error', 'Warning', 'Uncertain', 'Passed'])]
Rc = Rc.assign(s=Rc.result.map(sev)).groupby(key + ['kpi']).s.max().reset_index()
C['ctrl_errors'] = Rc[Rc.s == 2].groupby(key).size()
C['ctrl_warnings'] = Rc[Rc.s == 1].groupby(key).size()
C[['ctrl_errors', 'ctrl_warnings']] = C[['ctrl_errors', 'ctrl_warnings']].fillna(0)
C['ctrl_health_score'] = 2 * C.ctrl_errors + C.ctrl_warnings
C = C.reset_index()

# ---------------- resumo por cliente / KPI ----------------
res_long = df[df.result.isin(['Error', 'Warning', 'Passed', 'Uncertain', 'Info'])]

P.to_csv(os.path.join(WORK, 'computadores.csv'), index=False)
C.to_csv(os.path.join(WORK, 'controladores.csv'), index=False)
worst_pc.to_csv(os.path.join(WORK, 'kpi_por_dispositivo.csv'), index=False)
pickle.dump(dict(P=P, C=C, worst=worst_pc, res_long=res_long[['client', 'kpi', 'L2', 'L3', 'device', 'result']]),
            open(os.path.join(WORK, 'feat.pkl'), 'wb'))
pd.set_option('display.width', 250, 'display.max_columns', 80)
print(P.shape, C.shape)
print(P.describe().T[['count', 'mean', 'std', 'min', '50%', 'max']].round(2).to_string())
print(C.describe().T[['count', 'mean', 'std', 'min', '50%', 'max']].round(2).to_string())
print(P.groupby('client')[['at_risk', 'health_score', 'perf_errors', 'perf_warnings', 'sec_errors']].mean().round(2))
print(P.role.value_counts().head(10)); print(C.ctrl_type.value_counts()); print(C.time_quality.value_counts())
