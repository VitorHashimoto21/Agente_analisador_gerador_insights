"""Gera os PNGs da EDA no padrão da pasta plots/ do repositório."""
import os
BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(BASE, '..', '..'))
RAW = os.environ.get('KPI_DIR', os.path.join(ROOT, 'data', '800xA', 'brutos'))
WORK = os.path.join(ROOT, 'data', '800xA', 'processado')
os.makedirs(WORK, exist_ok=True)
import pickle, os
import numpy as np, pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap

OUT = os.path.join(ROOT, 'plots')
os.makedirs(OUT, exist_ok=True)
A = pickle.load(open(os.path.join(WORK, 'an.pkl'), 'rb'))
F = pickle.load(open(os.path.join(WORK, 'feat.pkl'), 'rb'))
P, C = F['P'], F['C']
L, CL = A['LABEL'], A['CL']
CLIENTS = ['Halliday', 'Laplace', 'Resnick']
COL = dict(zip(CLIENTS, ['#257de0', '#f47230', '#00b894']))
RES_COL = {'Error': '#dc3c3d', 'Warning': '#fbb315', 'Uncertain': '#9c9c9c', 'Passed': '#0aac23', 'Info': '#84b9f3'}
SEQ = LinearSegmentedColormap.from_list('seq', ['#ffffff', '#cce3fd', '#84b9f3', '#338ced', '#1b64be', '#0e3d7e'])
DIV = LinearSegmentedColormap.from_list('div', ['#1757ac', '#6aabf1', '#efefef', '#f08a8b', '#c0292a'])
INK, INK2, GRID = '#191919', '#666666', '#e7e7e7'
plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 9, 'axes.edgecolor': '#c2c2c2', 'axes.labelcolor': INK2,
                     'xtick.color': INK2, 'ytick.color': INK2, 'axes.titlesize': 11, 'axes.titleweight': 'bold',
                     'axes.titlecolor': INK, 'axes.spines.top': False, 'axes.spines.right': False, 'axes.grid': True,
                     'grid.color': GRID, 'grid.linewidth': 0.6, 'axes.axisbelow': True, 'figure.dpi': 130,
                     'savefig.bbox': 'tight', 'legend.frameon': False})


def save(fig, name):
    fig.savefig(os.path.join(OUT, name + '.png'), facecolor='white'); plt.close(fig)


# 01 dispositivos por cliente
fig, ax = plt.subplots(figsize=(7, 3.2))
cnt = pd.DataFrame({'Computadores': P.client.value_counts(), 'Controladores AC 800M': C.client.value_counts()}).reindex(CLIENTS)
x = np.arange(3); w = 0.38
for i, (c, col) in enumerate(zip(cnt.columns, ['#257de0', '#f47230'])):
    b = ax.bar(x + (i - .5) * w, cnt[c], w * 0.92, color=col, label=c)
    ax.bar_label(b, padding=2, color=INK, fontsize=8)
ax.set_xticks(x, CLIENTS); ax.set_ylabel('Dispositivos'); ax.legend(loc='upper right')
ax.set_title('Dispositivos analisados por cliente'); ax.grid(axis='x', visible=False)
save(fig, 'EDA_01_dispositivos')

# 02 resultados por categoria e cliente (100%)
rc = A['res_client']
fig, axes = plt.subplots(1, 3, figsize=(11, 3.4), sharey=True)
for ax, cat in zip(axes, ['Performance', 'Software', 'Security']):
    t = rc[rc.L2 == cat].pivot_table(index='client', columns='result', values='n', aggfunc='sum').reindex(CLIENTS).fillna(0)
    t = t.div(t.sum(1), axis=0) * 100
    left = np.zeros(3)
    for r in ['Error', 'Warning', 'Uncertain', 'Passed', 'Info']:
        if r in t:
            ax.barh(CLIENTS, t[r], left=left, color=RES_COL[r], label=r, edgecolor='white', linewidth=1)
            left += t[r].values
    ax.set_title(cat); ax.set_xlim(0, 100); ax.set_xlabel('% das verificações'); ax.invert_yaxis(); ax.grid(axis='y', visible=False)
axes[0].legend(ncol=5, loc='upper left', bbox_to_anchor=(0, -0.28))
fig.suptitle('Distribuição dos resultados de KPI por categoria', fontweight='bold', color=INK, x=0.07, ha='left', y=1.06)
save(fig, 'EDA_02_resultados_categoria')

# 03 KPIs com mais problemas (por dispositivo)
top = A['top']
top = top[(top.errors + top.warnings) > 0].sort_values(['errors', 'warnings'], ascending=False)
tp = pd.concat([top[top.L2 == 'Performance'].head(12), top[top.L2 == 'Software'].head(3)]).iloc[::-1]
fig, ax = plt.subplots(figsize=(8, 5.2))
ax.barh(tp.kpi, tp.errors, color=RES_COL['Error'], label='Error', height=.7)
ax.barh(tp.kpi, tp.warnings, left=tp.errors, color=RES_COL['Warning'], label='Warning', height=.7)
for i, (e, wv) in enumerate(zip(tp.errors, tp.warnings)):
    ax.text(e + wv + 0.6, i, f'{e + wv}', va='center', fontsize=8, color=INK)
ax.set_xlabel('Computadores afetados (de 89)'); ax.legend(loc='center right'); ax.grid(axis='y', visible=False)
ax.set_title('KPIs de performance e software que mais falham')
save(fig, 'EDA_03_kpis_problema')

# 04 heatmap KPI x cliente
h = A['heat'].pivot(index='kpi', columns='client', values='rate_pct').reindex(columns=CLIENTS)
h = h.loc[h.mean(1).sort_values(ascending=False).index]
fig, ax = plt.subplots(figsize=(6.4, 0.32 * len(h) + 1.2))
im = ax.imshow(h.values, cmap=SEQ, vmin=0, vmax=100, aspect='auto')
ax.set_xticks(range(3), CLIENTS); ax.set_yticks(range(len(h)), h.index); ax.grid(False)
for i in range(h.shape[0]):
    for j in range(3):
        v = h.values[i, j]
        if not np.isnan(v):
            ax.text(j, i, f'{v:.0f}', ha='center', va='center', fontsize=7.5, color='white' if v > 55 else INK)
fig.colorbar(im, ax=ax, label='% dos computadores com Error/Warning', shrink=.6)
ax.set_title('Taxa de problema por KPI e cliente')
save(fig, 'EDA_04_heatmap_kpi_cliente')

# 05 alvo
fig, axes = plt.subplots(1, 2, figsize=(10, 3.4))
for ax, t, tt in [(axes[0], 'health_score', 'Score completo (2·erros + avisos)'),
                  (axes[1], 'health_score_nl', 'Score sem KPIs derivados das features (alvo recomendado)')]:
    bins = np.arange(0, P[t].max() + 2) - .5
    bottom = np.zeros(len(bins) - 1)
    for c in CLIENTS:
        hh, _ = np.histogram(P.loc[P.client == c, t], bins=bins)
        ax.bar(bins[:-1] + .5, hh, bottom=bottom, color=COL[c], label=c, width=.85, edgecolor='white', linewidth=.8)
        bottom += hh
    ax.set_title(tt, fontsize=10); ax.set_xlabel('score'); ax.set_ylabel('computadores'); ax.grid(axis='x', visible=False)
axes[0].legend()
save(fig, 'EDA_05_alvo')

# 06 ausentes / qualidade
q = A['q'].sort_values('missing_pct', ascending=True)
q = q[(q.missing_pct > 0) | q.zero_variance]
fig, ax = plt.subplots(figsize=(7.5, 3.6))
cols = ['#c2c2c2' if z else '#257de0' for z in q.zero_variance]
ax.barh(q.label, q.missing_pct, color=cols, height=.65)
for i, (m, z) in enumerate(zip(q.missing_pct, q.zero_variance)):
    ax.text(m + 1, i, ('constante · ' if z else '') + f'{m:.0f}% ausente', va='center', fontsize=7.5, color=INK2)
ax.set_xlim(0, 100); ax.set_xlabel('% de valores ausentes'); ax.grid(axis='y', visible=False)
ax.set_title('Features com ausência ou variância zero')
save(fig, 'EDA_06_qualidade')

# 07 distribuições (grid de histogramas)
fs = ['cpu_load_avg', 'ram_used_pct', 'vram_used_pct', 'sysdisk_used_pct', 'n_processes', 'thirdparty_sw',
      'ports_established', 'ports_listening', 'log_event_count', 'services_stopped', 'abb_rollups_pending', 'net_in_discards']
fig, axes = plt.subplots(3, 4, figsize=(12, 7.2))
for ax, f in zip(axes.flat, fs):
    v = P[f].dropna()
    lg = f in A['skewed']
    data = np.log1p(v) if lg else v
    ax.hist([np.log1p(P.loc[P.client == c, f].dropna()) if lg else P.loc[P.client == c, f].dropna() for c in CLIENTS],
            bins=14, stacked=True, color=[COL[c] for c in CLIENTS], edgecolor='white', linewidth=.6, label=CLIENTS)
    ax.set_title(L[f] + (' (log1p)' if lg else ''), fontsize=9); ax.grid(axis='x', visible=False)
axes[0, 0].legend(fontsize=7)
fig.suptitle('Distribuição das principais features (empilhado por cliente)', fontweight='bold', color=INK, x=0.07, ha='left')
fig.tight_layout()
save(fig, 'EDA_07_distribuicoes')

# 08 boxplots por cliente
fs = ['cpu_load_avg', 'ram_used_pct', 'sysdisk_used_pct', 'thirdparty_sw', 'services_monitored', 'abb_sw_packages']
fig, axes = plt.subplots(1, 6, figsize=(13, 3.4))
rng = np.random.default_rng(0)
for ax, f in zip(axes, fs):
    data = [P.loc[P.client == c, f].dropna() for c in CLIENTS]
    bp = ax.boxplot(data, widths=.5, patch_artist=True, showfliers=False, medianprops=dict(color=INK))
    for patch, c in zip(bp['boxes'], CLIENTS):
        patch.set_facecolor(COL[c] + '40'); patch.set_edgecolor(COL[c])
    for i, (d, c) in enumerate(zip(data, CLIENTS)):
        ax.scatter(i + 1 + rng.uniform(-.15, .15, len(d)), d, s=9, color=COL[c], edgecolor='white', linewidth=.4, zorder=3)
    ax.set_xticks([1, 2, 3], ['Hal', 'Lap', 'Res']); ax.set_title(L[f], fontsize=8.5); ax.grid(axis='x', visible=False)
fig.suptitle('Features por cliente: o “efeito cliente” é forte', fontweight='bold', color=INK, x=0.07, ha='left')
fig.tight_layout()
save(fig, 'EDA_08_boxplots_cliente')

# 09 matriz de correlação
rel = A['rel']
order = rel.feature.tolist()
rho = A['Xlog'][order].join(P[['health_score_nl', 'health_score', 'sec_errors']]).corr(method='spearman')
labs = [L.get(f, f) for f in order] + ['ALVO: score sem vazamento', 'Score completo', 'Erros de segurança']
fig, ax = plt.subplots(figsize=(11, 10))
im = ax.imshow(rho.values, cmap=DIV, vmin=-1, vmax=1)
ax.set_xticks(range(len(labs)), labs, rotation=90, fontsize=7); ax.set_yticks(range(len(labs)), labs, fontsize=7); ax.grid(False)
fig.colorbar(im, ax=ax, shrink=.6, label='Spearman ρ')
ax.set_title('Correlação de Spearman entre features e alvos (ordenada pela relevância)')
save(fig, 'EDA_09_correlacao')

# 10 correlação com alvo
r = rel.sort_values('rho_nl')
fig, ax = plt.subplots(figsize=(7.5, 7.5))
cols = ['#c0292a' if v > 0 else '#1757ac' for v in r.rho_nl]
alpha = [1 if p < .05 else .35 for p in r.p_nl]
for i, (v, c, a) in enumerate(zip(r.rho_nl, cols, alpha)):
    ax.barh(i, v, color=c, alpha=a, height=.7)
ax.set_yticks(range(len(r)), r.label, fontsize=8); ax.axvline(0, color='#c2c2c2', lw=1)
ax.set_xlabel('Spearman ρ com o score de saúde (sem vazamento)  ·  claro = p ≥ 0,05'); ax.grid(axis='y', visible=False)
ax.set_title('Correlação de cada feature com o alvo')
save(fig, 'EDA_10_correlacao_alvo')

# 11 importância comparada (top 15)
t = rel.head(15).iloc[::-1]
fig, axes = plt.subplots(1, 4, figsize=(13, 4.8), sharey=True)
for ax, c, tt in zip(axes, ['rho_nl', 'mi', 'perm_mlp', 'perm_rf'],
                     ['|Spearman ρ|', 'Informação mútua', 'Permutação · rede neural', 'Permutação · Random Forest']):
    ax.barh(t.label, t[c].abs() if c == 'rho_nl' else t[c], color='#257de0', height=.65)
    ax.set_title(tt, fontsize=9.5); ax.grid(axis='y', visible=False)
fig.suptitle('Top 15 features pelo ranking combinado (média dos 4 critérios)', fontweight='bold', color=INK, x=0.07, ha='left')
fig.tight_layout()
save(fig, 'EDA_11_importancia')

# 12 scatter top features vs alvo
tf = rel.feature[:6].tolist()
fig, axes = plt.subplots(2, 3, figsize=(11, 6))
for ax, f in zip(axes.flat, tf):
    for c in CLIENTS:
        s = P.client == c
        ax.scatter(P.loc[s, f], P.loc[s, 'health_score_nl'] + rng.uniform(-.15, .15, s.sum()), s=22, color=COL[c],
                   edgecolor='white', linewidth=.6, label=c)
    if f in A['skewed']: ax.set_xscale('symlog')
    rr = rel.set_index('feature').loc[f]
    ax.set_title(f'{L[f]}  (ρ={rr.rho_nl:+.2f})', fontsize=9); ax.set_ylabel('score')
axes[0, 0].legend(fontsize=7)
fig.suptitle('As 6 features mais relevantes vs. score de saúde', fontweight='bold', color=INK, x=0.07, ha='left')
fig.tight_layout()
save(fig, 'EDA_12_scatter_top')

# 13 pares redundantes
pr = A['pairs']
fig, axes = plt.subplots(1, len(pr), figsize=(3.2 * len(pr), 3))
for ax, (_, row) in zip(axes, pr.iterrows()):
    for c in CLIENTS:
        s = P.client == c
        ax.scatter(P.loc[s, row.a], P.loc[s, row.b], s=14, color=COL[c], edgecolor='white', linewidth=.4)
    ax.set_xlabel(row.a_label, fontsize=8); ax.set_ylabel(row.b_label, fontsize=8); ax.set_title(f'ρ = {row.rho:.2f}', fontsize=9)
fig.suptitle('Pares redundantes (|ρ| ≥ 0,85) — manter só um de cada', fontweight='bold', color=INK, x=0.04, ha='left')
fig.tight_layout()
save(fig, 'EDA_13_redundantes')

# 14 PCA
pp, pv, ld = A['pca_pts'], A['pca_var'], A['load']
fig, axes = plt.subplots(1, 3, figsize=(14, 4.2))
ax = axes[0]
ax.bar(pv.component[:12], pv.var_pct[:12], color='#257de0', width=.7)
ax.plot(pv.component[:12], pv.cum_pct[:12], color=INK, lw=2, marker='o', ms=4)
ax.set_title('Variância explicada'); ax.set_ylabel('%'); ax.tick_params(axis='x', rotation=45); ax.grid(axis='x', visible=False)
ax = axes[1]
for c in CLIENTS:
    s = pp.client == c
    ax.scatter(pp.pc1[s], pp.pc2[s], s=26, color=COL[c], edgecolor='white', linewidth=.6, label=c)
ax.set_xlabel(f'PC1 ({pv.var_pct[0]:.0f}%)'); ax.set_ylabel(f'PC2 ({pv.var_pct[1]:.0f}%)'); ax.legend(); ax.set_title('PCA por cliente')
ax = axes[2]
sc = ax.scatter(pp.pc1, pp.pc2, c=pp.health_score_nl, cmap=SEQ, vmin=-1, s=26, edgecolor='#c2c2c2', linewidth=.5)
fig.colorbar(sc, ax=ax, label='score'); ax.set_title('PCA pelo score de saúde'); ax.set_xlabel('PC1'); ax.set_ylabel('PC2')
fig.tight_layout()
save(fig, 'EDA_14_pca')

# 15 modelos
res = A['res']
fig, axes = plt.subplots(1, 2, figsize=(12, 3.8), sharey=True)
for ax, cv in zip(axes, res.cv.unique()):
    t = res[res.cv == cv].iloc[::-1]
    cols = ['#9c9c9c' if 'Média' in m else ('#257de0' if 'MLP' in m else '#f47230') for m in t.model]
    b = ax.barh(t.model, t.MAE, color=cols, height=.6)
    ax.bar_label(b, fmt='%.2f', padding=3, fontsize=8)
    ax.set_title(cv); ax.set_xlabel('MAE (pontos de score) — menor é melhor'); ax.grid(axis='y', visible=False)
fig.suptitle('Linha de base: rede neural vs. Random Forest vs. média', fontweight='bold', color=INK, x=0.07, ha='left')
fig.tight_layout()
save(fig, 'EDA_15_modelos')

# 16 curva de aprendizado
lc = A['lc']
fig, ax = plt.subplots(figsize=(7, 3.8))
for m, c in [('MLP 16-8 + seleção', '#257de0'), ('Random Forest', '#f47230')]:
    t = lc[lc.model == m]
    ax.plot(t.n_train, t.mae_validacao, color=c, lw=2, marker='o', ms=5, label=f'{m} · validação')
    ax.plot(t.n_train, t.mae_treino, color=c, lw=1.2, ls=(0, (1, 2)), label=f'{m} · treino')
ax.set_xlabel('computadores no treino'); ax.set_ylabel('MAE'); ax.legend(fontsize=7.5)
ax.set_title('Curva de aprendizado: o erro ainda cai com mais dados')
save(fig, 'EDA_16_curva_aprendizado')

# 17 controladores: distribuições + correlação
fig, axes = plt.subplots(1, 2, figsize=(13, 4.4), gridspec_kw=dict(width_ratios=[1.2, 1]))
ax = axes[0]
for c in ['Halliday', 'Resnick', 'Laplace']:
    s = C.client == c
    ax.scatter(C.loc[s, 'total_cpu_load_pct'], C.loc[s, 'cyclic_load_max'], s=10 + 2 * C.loc[s, 'heap_used_pct'],
               color=COL[c], edgecolor='white', linewidth=.6, label=c, alpha=.9)
ax.set_xlabel('Carga total de CPU (%)'); ax.set_ylabel('Carga cíclica máx. (%)'); ax.legend()
ax.set_title('Controladores AC 800M (tamanho = heap usado)')
ax = axes[1]
cr = A['crho']; labs = [CL[c] for c in cr.columns]
im = ax.imshow(cr.values, cmap=DIV, vmin=-1, vmax=1)
ax.set_xticks(range(len(labs)), labs, rotation=90, fontsize=7.5); ax.set_yticks(range(len(labs)), labs, fontsize=7.5); ax.grid(False)
for i in range(len(labs)):
    for j in range(len(labs)):
        ax.text(j, i, f'{cr.values[i, j]:.1f}', ha='center', va='center', fontsize=6, color=INK)
fig.colorbar(im, ax=ax, shrink=.7); ax.set_title('Spearman ρ — controladores')
fig.tight_layout()
save(fig, 'EDA_17_controladores')

# 18 controladores por tipo
fig, axes = plt.subplots(1, 3, figsize=(12, 3.4))
types = C.ctrl_type.value_counts().index.tolist()
for ax, f in zip(axes, ['total_cpu_load_pct', 'cyclic_load_max', 'heap_used_pct']):
    data = [C.loc[C.ctrl_type == t, f].dropna() for t in types]
    bp = ax.boxplot(data, widths=.5, patch_artist=True, showfliers=False, medianprops=dict(color=INK))
    for p in bp['boxes']: p.set_facecolor('#cce3fd'); p.set_edgecolor('#257de0')
    for i, d in enumerate(data):
        ax.scatter(i + 1 + rng.uniform(-.15, .15, len(d)), d, s=9, color='#257de0', edgecolor='white', linewidth=.4, zorder=3)
    ax.set_xticks(range(1, len(types) + 1), types); ax.set_title(CL[f]); ax.grid(axis='x', visible=False)
fig.suptitle('Carga dos controladores por modelo de CPU', fontweight='bold', color=INK, x=0.07, ha='left')
fig.tight_layout()
save(fig, 'EDA_18_controladores_tipo')

# 19 predito vs real
pr = A['pred']
fig, axes = plt.subplots(1, 2, figsize=(9, 3.8), sharey=True)
for ax, c, t in [(axes[0], 'pred_mlp', 'Rede neural (MLP 16-8 + seleção)'), (axes[1], 'pred_rf', 'Random Forest')]:
    for cl in CLIENTS:
        s = pr.client == cl
        ax.scatter(pr.real[s] + rng.uniform(-.12, .12, s.sum()), pr[c][s], s=20, color=COL[cl], edgecolor='white', linewidth=.5, label=cl)
    m = max(pr.real.max(), pr[c].max()) + .5
    ax.plot([0, m], [0, m], color='#c2c2c2', lw=1)
    ax.set_xlabel('score real'); ax.set_title(t, fontsize=10)
axes[0].set_ylabel('score previsto (5-fold)'); axes[0].legend(fontsize=7)
fig.tight_layout()
save(fig, 'EDA_19_predito_real')
print(sorted(os.listdir(OUT)))
