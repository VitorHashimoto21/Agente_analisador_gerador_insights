"""EDA dos KPIs ABB 800xA (Halliday, Laplace, Resnick) -> tabelas para o dashboard e PNGs para o repositório."""
import os
BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(BASE, '..', '..'))
RAW = os.environ.get('KPI_DIR', os.path.join(ROOT, 'data', '800xA', 'brutos'))
WORK = os.path.join(ROOT, 'data', '800xA', 'processado')
os.makedirs(WORK, exist_ok=True)
import json, pickle, warnings, os
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.feature_selection import mutual_info_regression
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.neural_network import MLPRegressor
from sklearn.ensemble import RandomForestRegressor
from sklearn.dummy import DummyRegressor
from sklearn.model_selection import KFold, RepeatedKFold, LeaveOneGroupOut, cross_val_predict
from sklearn.inspection import permutation_importance
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

warnings.filterwarnings('ignore')
OUT = WORK
os.makedirs(OUT, exist_ok=True)
F = pickle.load(open(os.path.join(WORK, 'feat.pkl'), 'rb'))
P, C, worst, RL = F['P'], F['C'], F['worst'], F['res_long']

TARGETS = ['perf_errors', 'perf_warnings', 'perf_kpis_checked', 'sw_errors', 'sw_warnings', 'sw_kpis_checked',
           'sec_errors', 'sec_warnings', 'sec_kpis_checked', 'health_score', 'health_score_nl', 'at_risk']
NONFEAT = ['client', 'device', 'role', 'os'] + TARGETS
LABEL = {
    'cpu_load_avg': 'CPU média (%)', 'cpu_cores': 'Núcleos de CPU', 'cpu_core_max': 'CPU núcleo máx. (%)',
    'cpu_core_std': 'CPU desvio entre núcleos', 'ram_total_gib': 'RAM total (GiB)', 'ram_used_pct': 'RAM usada (%)',
    'vram_max_gib': 'Mem. virtual máx. (GiB)', 'vram_used_pct': 'Mem. virtual usada (%)',
    'sysdisk_size_gib': 'Disco C: tamanho (GiB)', 'sysdisk_used_pct': 'Disco C: uso (%)',
    'datadisk_used_pct_max': 'Discos de dados uso máx. (%)', 'tempdisk_used_pct': 'Disco temp. 800xA uso (%)',
    'net_adapters': 'Placas de rede', 'net_in_errors': 'Pacotes c/ erro (entrada)', 'net_out_errors': 'Pacotes c/ erro (saída)',
    'net_in_discards': 'Pacotes descartados (entrada)', 'net_out_discards': 'Pacotes descartados (saída)',
    'n_processes': 'Processos', 'proc_vmem_total_gib': 'Mem. virtual dos processos (GiB)',
    'proc_vmem_max_gib': 'Mem. virtual maior processo (GiB)', 'time_diff_s': 'Desvio de relógio (s)',
    'log_event_types': 'Tipos de evento crítico no log', 'log_event_count': 'Eventos de erro no log',
    'log_critical_count': 'Eventos Critical no log', 'services_monitored': 'Serviços monitorados',
    'services_stopped': 'Serviços parados', 'crash_folder_gib': 'Pasta de crash (GiB)',
    'exception_folder_gib': 'Pasta de exceções (GiB)', 'autostart_procs': 'Processos de auto-start',
    'abb_sw_packages': 'Pacotes ABB instalados', 'abb_rollups_pending': 'Rollups ABB pendentes',
    'thirdparty_sw': 'Softwares de terceiros', 'ports_listening': 'Portas em escuta',
    'ports_established': 'Conexões estabelecidas', 'ports_time_wait': 'Conexões TIME_WAIT',
    'firewall_rules': 'Regras de firewall', 'is_virtual': 'É máquina virtual', 'vm_cpu_load_pct': 'VM: carga CPU (%)',
    'vm_active_mem_pct': 'VM: memória ativa (%)', 'vm_stolen_ms': 'VM: CPU stolen (ms)', 'role_server': 'Papel: servidor',
    'role_client': 'Papel: cliente/estação', 'role_dc': 'Papel: controlador de domínio',
    'sec_errors': 'Erros de segurança (hardening)', 'sw_warnings': 'Avisos de software', 'sw_errors': 'Erros de software',
}
feats_all = [c for c in P.columns if c not in NONFEAT]

# ---------- 1. qualidade dos dados ----------
q = pd.DataFrame({'feature': feats_all})
q['label'] = q.feature.map(LABEL)
q['missing_pct'] = [P[f].isna().mean() * 100 for f in feats_all]
q['n_unique'] = [P[f].nunique() for f in feats_all]
q['std'] = [P[f].std() for f in feats_all]
q['skew'] = [stats.skew(P[f].dropna()) if P[f].nunique() > 1 else 0 for f in feats_all]
q['zero_variance'] = q.n_unique <= 1
q['decision'] = np.where(q.zero_variance, 'descartar (constante)',
                np.where(q.missing_pct > 40, 'tratar ausência (só VM / só alguns)',
                np.where(q['skew'].abs() > 2, 'usar log1p', 'manter')))
feats = q.loc[~q['zero_variance'], 'feature'].tolist()
# redundância exata/forte
X = P[feats].copy()
rho = X.corr(method='spearman')
pairs = []
for i, a in enumerate(feats):
    for b in feats[i + 1:]:
        r = rho.loc[a, b]
        if pd.notna(r) and abs(r) >= 0.85:
            pairs.append(dict(a=a, b=b, a_label=LABEL[a], b_label=LABEL[b], rho=round(r, 3)))
pairs = pd.DataFrame(pairs).sort_values('rho', key=abs, ascending=False)
drop_redundant = ['tempdisk_used_pct', 'vram_max_gib', 'role_client', 'cpu_core_std']  # escolha documentada
q.loc[q.feature.isin(drop_redundant), 'decision'] = 'descartar (redundante)'
feats_model = [f for f in feats if f not in drop_redundant]
# features de VM com muita ausência: imputar 0 + flag is_virtual já existe
Xm = P[feats_model].copy()
for f in ['vm_cpu_load_pct', 'vm_active_mem_pct', 'datadisk_used_pct_max']:
    if f in Xm: Xm[f] = Xm[f].fillna(0)
Xm = Xm.fillna(Xm.median())
skewed = [f for f in feats_model if q.set_index('feature')['skew'][f] > 2 and P[f].min() >= 0]
Xlog = Xm.copy()
Xlog[skewed] = np.log1p(Xlog[skewed])

# ---------- 2. relação com o alvo ----------
y = P.health_score_nl.values
rows = []
mi = mutual_info_regression(Xlog.values, y, random_state=0, n_neighbors=5)
mi_rep = np.mean([mutual_info_regression(Xlog.values, y, random_state=s, n_neighbors=5) for s in range(10)], axis=0)
for j, f in enumerate(feats_model):
    r, p = stats.spearmanr(P[f], P.health_score_nl, nan_policy='omit')
    r2, p2 = stats.spearmanr(P[f], P.health_score, nan_policy='omit')
    kw = stats.kruskal(*[g[f].dropna() for _, g in P.groupby('client') if g[f].notna().sum() > 1])
    rows.append(dict(feature=f, label=LABEL[f], rho_nl=round(r, 3), p_nl=p, rho_full=round(r2, 3), p_full=p2,
                     mi=round(mi_rep[j], 4), client_kw_p=kw.pvalue))
rel = pd.DataFrame(rows)

# ---------- 3. rede neural baseline (MLP) + RF ----------
groups = P.client.values
def evaluate(model, Xv, cv, groups=None):
    pred = cross_val_predict(model, Xv, y, cv=cv, groups=groups)
    return dict(MAE=mean_absolute_error(y, pred), RMSE=mean_squared_error(y, pred) ** 0.5, R2=r2_score(y, pred)), pred

from sklearn.feature_selection import SelectKBest, f_regression
from sklearn.model_selection import learning_curve
mlp = make_pipeline(StandardScaler(), MLPRegressor(hidden_layer_sizes=(32, 16), alpha=1e-2, max_iter=4000, random_state=0))
mlp_sel = make_pipeline(StandardScaler(), SelectKBest(f_regression, k=8),
                        MLPRegressor(hidden_layer_sizes=(16, 8), alpha=10, max_iter=5000, random_state=0))
mlp_reg = make_pipeline(StandardScaler(), MLPRegressor(hidden_layer_sizes=(16, 8), alpha=30, max_iter=5000, random_state=0))
rf = RandomForestRegressor(n_estimators=500, min_samples_leaf=3, random_state=0)
dummy = DummyRegressor()
kf = RepeatedKFold(n_splits=5, n_repeats=3, random_state=0)
logo = LeaveOneGroupOut()
from sklearn.model_selection import cross_validate
res = []
MODELS = [('Média (referência)', dummy), ('MLP 32-16, todas as features', mlp),
          ('MLP 16-8 regularizada, todas', mlp_reg), ('MLP 16-8 + 8 features selecionadas no fold', mlp_sel),
          ('Random Forest', rf)]
for name, m in MODELS:
    for cvname, cv, g in [('5-fold aleatório (3x)', kf, None), ('Deixa um cliente de fora', logo, groups)]:
        sc = cross_validate(m, Xlog.values, y, cv=cv, groups=g,
                            scoring=('neg_mean_absolute_error', 'neg_root_mean_squared_error', 'r2'))
        res.append(dict(model=name, cv=cvname, MAE=round(-sc['test_neg_mean_absolute_error'].mean(), 3),
                        RMSE=round(-sc['test_neg_root_mean_squared_error'].mean(), 3), R2=round(sc['test_r2'].mean(), 3)))
res = pd.DataFrame(res)
kf1 = KFold(5, shuffle=True, random_state=0)
pred_df = pd.DataFrame({'client': P.client, 'device': P.device, 'real': y,
                        'pred_mlp': np.round(cross_val_predict(mlp_sel, Xlog.values, y, cv=kf1), 3),
                        'pred_rf': np.round(cross_val_predict(rf, Xlog.values, y, cv=kf1), 3)})
lc = []
for name, m in [('MLP 16-8 + seleção', mlp_sel), ('Random Forest', rf)]:
    sizes, tr_s, te_s = learning_curve(m, Xlog.values, y, cv=RepeatedKFold(n_splits=5, n_repeats=2, random_state=0),
                                       train_sizes=np.linspace(0.3, 1.0, 6), scoring='neg_mean_absolute_error', shuffle=True, random_state=0)
    for n, a, b in zip(sizes, tr_s.mean(1), te_s.mean(1)):
        lc.append(dict(model=name, n_train=int(n), mae_treino=round(-a, 3), mae_validacao=round(-b, 3)))
lc = pd.DataFrame(lc)
mlp = mlp_reg
# importância por permutação, média em folds
imp_mlp = np.zeros(len(feats_model)); imp_rf = np.zeros(len(feats_model))
rkf = RepeatedKFold(n_splits=5, n_repeats=2, random_state=1)
for tr, te in rkf.split(Xlog):
    for m, acc in [(mlp, imp_mlp), (rf, imp_rf)]:
        m.fit(Xlog.values[tr], y[tr])
        pi = permutation_importance(m, Xlog.values[te], y[te], n_repeats=5, random_state=0,
                                    scoring='neg_mean_absolute_error')
        acc += pi.importances_mean
imp_mlp /= 10; imp_rf /= 10
rel['perm_mlp'] = np.round(imp_mlp, 4)
rel['perm_rf'] = np.round(imp_rf, 4)
# ranking combinado: média dos ranks de |rho|, MI, perm_mlp, perm_rf
for c in ['rho_nl', 'mi', 'perm_mlp', 'perm_rf']:
    rel['rk_' + c] = rel[c].abs().rank(ascending=False)
rel['rank_mean'] = rel[[c for c in rel if c.startswith('rk_')]].mean(1)
rel = rel.sort_values('rank_mean').reset_index(drop=True)
rel['rank'] = np.arange(1, len(rel) + 1)

# ---------- 4. PCA ----------
Z = StandardScaler().fit_transform(Xlog)
pca = PCA().fit(Z)
pcs = pca.transform(Z)[:, :2]
pca_pts = pd.DataFrame({'client': P.client, 'device': P.device, 'pc1': pcs[:, 0].round(3), 'pc2': pcs[:, 1].round(3),
                        'health_score_nl': y, 'is_virtual': P.is_virtual})
pca_var = pd.DataFrame({'component': [f'PC{i+1}' for i in range(len(pca.explained_variance_ratio_))],
                        'var_pct': (pca.explained_variance_ratio_ * 100).round(2),
                        'cum_pct': (np.cumsum(pca.explained_variance_ratio_) * 100).round(2)})
load = pd.DataFrame(pca.components_[:2].T, index=feats_model, columns=['pc1', 'pc2'])
load['label'] = load.index.map(LABEL)

# ---------- 5. resumos ----------
res_client = RL[RL.result.isin(['Error', 'Warning', 'Passed', 'Uncertain', 'Info'])].groupby(
    ['client', 'L2', 'result']).size().rename('n').reset_index()
w = worst.copy()
top_kpis = (w.assign(err=(w.s == 2).astype(int), warn=(w.s == 1).astype(int))
            .groupby(['L2', 'kpi']).agg(devices=('device', 'size'), errors=('err', 'sum'), warnings=('warn', 'sum')).reset_index())
top_kpis['problem_rate_pct'] = ((top_kpis.errors + top_kpis.warnings) / top_kpis.devices * 100).round(1)
heat = (w[w.L2 == 'Performance'].assign(bad=(w.s > 0).astype(int)).merge(P[['client', 'device']])
        .groupby(['client', 'kpi']).bad.mean().mul(100).round(1).rename('rate_pct').reset_index())
keep = top_kpis[(top_kpis.L2 == 'Performance') & ((top_kpis.errors + top_kpis.warnings) > 0)].kpi
heat = heat[heat.kpi.isin(keep)]

# controladores
cf = ['total_cpu_load_pct', 'cyclic_load_max', 'ram_size_mib', 'heap_used_pct', 'mms_connections', 'mms_tps',
      'iac_links', 'iac_rate_total', 'no_clock_sync', 'robustness_upgrade_due', 'ctrl_health_score']
CL = {'total_cpu_load_pct': 'Carga total CPU (%)', 'cyclic_load_max': 'Carga cíclica máx. (%)', 'ram_size_mib': 'RAM (MiB)',
      'heap_used_pct': 'Heap usado (%)', 'mms_connections': 'Conexões MMS', 'mms_tps': 'MMS transações/s',
      'iac_links': 'Ligações IAC', 'iac_rate_total': 'Taxa IAC total (1/s)', 'no_clock_sync': 'Sem sincronização de relógio',
      'robustness_upgrade_due': 'Upgrade de robustez pendente', 'ctrl_health_score': 'Score de saúde (controlador)'}
crho = C[cf].corr(method='spearman').round(3)

# ---------- salvar ----------
def save(name, df):
    df.to_csv(f'{OUT}/{name}.csv', index=False)
save('qualidade_features', q.round(3))
save('pares_redundantes', pairs)
save('relevancia_features', rel)
save('metricas_modelos', res)
save('predicoes', pred_df)
save('curva_aprendizado', lc)
save('pca_pontos', pca_pts)
save('pca_variancia', pca_var)
save('pca_cargas', load.reset_index().rename(columns={'index': 'feature'}).round(3))
save('resultados_por_cliente', res_client)
save('kpis_problema', top_kpis.sort_values(['errors', 'warnings'], ascending=False))
save('heatmap_kpi_cliente', heat)
pickle.dump(dict(q=q, pairs=pairs, rel=rel, res=res, pred=pred_df, lc=lc, pca_pts=pca_pts, pca_var=pca_var, load=load,
                 res_client=res_client, top=top_kpis, heat=heat, rho=rho, crho=crho, feats=feats, feats_model=feats_model,
                 skewed=skewed, Xlog=Xlog, LABEL=LABEL, CL=CL, cf=cf), open(os.path.join(WORK, 'an.pkl'), 'wb'))
pd.set_option('display.width', 250, 'display.max_columns', 30)
print(q[['feature', 'missing_pct', 'n_unique', 'skew', 'decision']].to_string())
print(pairs.to_string())
print(rel[['rank', 'feature', 'rho_nl', 'p_nl', 'rho_full', 'mi', 'perm_mlp', 'perm_rf', 'client_kw_p']].round(4).to_string())
print(res.to_string()); print(lc.to_string())
print(pca_var.head(6).to_string())
print(crho['ctrl_health_score'])
print('skewed', skewed)
