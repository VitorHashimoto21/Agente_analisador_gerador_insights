"""Modelo preditivo de risco por computador (rede neural MLP).

Alvo: score de saúde sem vazamento (2*erros + avisos nos KPIs de performance que NÃO são calculados
a partir das próprias features). O modelo aprende quais padrões de uso/configuração acompanham
máquinas com mais problemas e aponta "risco oculto": máquinas que hoje parecem bem, mas se parecem
com as que têm problemas.

Com uma coleta por cliente, é um modelo de risco atual (corte transversal). Quando houver histórico,
o mesmo pipeline pode ser treinado com o alvo "problemas na PRÓXIMA coleta" (ver trend.py).
"""
from __future__ import annotations

import os
import warnings
from datetime import datetime

import numpy as np
import pandas as pd

from .features import computer_features, targets

LOG_FEATS = ["cpu_load_avg", "cpu_core_max", "ram_total_gib", "net_in_errors", "net_in_discards", "n_processes",
             "proc_vmem_total_gib", "proc_vmem_max_gib", "time_diff_s", "log_event_types", "log_event_count",
             "log_critical_count", "thirdparty_sw", "ports_listening", "ports_established", "ports_time_wait",
             "firewall_rules", "vm_cpu_load_pct"]
ZERO_FEATS = ["vm_active_mem_pct", "datadisk_used_pct_max"]
MED_FEATS = ["cpu_cores", "ram_used_pct", "vram_used_pct", "sysdisk_size_gib", "sysdisk_used_pct", "net_adapters",
             "services_monitored", "services_stopped", "autostart_procs", "abb_sw_packages", "abb_rollups_pending",
             "is_virtual", "role_server"]
FEATURES = LOG_FEATS + ZERO_FEATS + MED_FEATS
LABELS = {
    "cpu_load_avg": "CPU média", "cpu_core_max": "CPU núcleo máx.", "ram_total_gib": "RAM total", "net_in_errors": "pacotes com erro",
    "net_in_discards": "pacotes descartados", "n_processes": "nº de processos", "proc_vmem_total_gib": "memória virtual dos processos",
    "proc_vmem_max_gib": "memória virtual do maior processo", "time_diff_s": "desvio de relógio", "log_event_types": "tipos de evento crítico",
    "log_event_count": "eventos de erro no log", "log_critical_count": "eventos Critical", "thirdparty_sw": "softwares de terceiros",
    "ports_listening": "portas em escuta", "ports_established": "conexões estabelecidas", "ports_time_wait": "conexões TIME_WAIT",
    "firewall_rules": "regras de firewall", "vm_cpu_load_pct": "VM: carga de CPU", "vm_active_mem_pct": "VM: memória ativa",
    "datadisk_used_pct_max": "uso de disco de dados", "cpu_cores": "núcleos de CPU", "ram_used_pct": "RAM usada",
    "vram_used_pct": "memória virtual usada", "sysdisk_size_gib": "tamanho do disco C:", "sysdisk_used_pct": "uso do disco C:",
    "net_adapters": "placas de rede", "services_monitored": "serviços monitorados", "services_stopped": "serviços parados",
    "autostart_procs": "programas de auto-start", "abb_sw_packages": "pacotes ABB", "abb_rollups_pending": "rollups pendentes",
    "is_virtual": "máquina virtual", "role_server": "papel de servidor",
}
MIN_SAMPLES = 30


def build_pipeline(k: int = 8):
    from sklearn.compose import ColumnTransformer
    from sklearn.feature_selection import SelectKBest, f_regression
    from sklearn.impute import SimpleImputer
    from sklearn.neural_network import MLPRegressor
    from sklearn.pipeline import Pipeline, make_pipeline
    from sklearn.preprocessing import FunctionTransformer, StandardScaler

    prep = ColumnTransformer([
        ("log", make_pipeline(SimpleImputer(strategy="constant", fill_value=0, keep_empty_features=True), FunctionTransformer(np.log1p, feature_names_out="one-to-one")), LOG_FEATS),
        ("zero", SimpleImputer(strategy="constant", fill_value=0, keep_empty_features=True), ZERO_FEATS),
        ("med", SimpleImputer(strategy="median", keep_empty_features=True), MED_FEATS),
    ])
    return Pipeline([
        ("prep", prep), ("scale", StandardScaler()), ("select", SelectKBest(f_regression, k=k)),
        ("mlp", MLPRegressor(hidden_layer_sizes=(16, 8), alpha=10.0, max_iter=5000, random_state=0)),
    ])


def training_table(collections) -> pd.DataFrame:
    parts = []
    for c in collections:
        P = computer_features(c.rows)
        if P.empty:
            continue
        T = targets(c.rows, P.device)
        P = P.join(T, on="device")
        P["client"] = c.client
        P["collected_at"] = c.collected_at
        parts.append(P)
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


def train(collections, path: str | None = None, verbose: bool = True) -> dict:
    """Treina o MLP com todas as coletas e salva (joblib). Devolve metadados com a validação cruzada."""
    import joblib
    from sklearn.dummy import DummyRegressor
    from sklearn.model_selection import KFold, cross_val_score

    df = training_table(collections)
    if len(df) < MIN_SAMPLES:
        return {"available": False, "reason": f"Poucos computadores para treinar ({len(df)} < {MIN_SAMPLES})."}
    for f in FEATURES:
        if f not in df:
            df[f] = np.nan
    X, y = df[FEATURES], df.health_score_nl.values
    pipe = build_pipeline()
    cv = KFold(5, shuffle=True, random_state=0)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        mae = -cross_val_score(pipe, X, y, cv=cv, scoring="neg_mean_absolute_error").mean()
        base = -cross_val_score(DummyRegressor(), X, y, cv=cv, scoring="neg_mean_absolute_error").mean()
        pipe.fit(X, y)
    names = [n.split("__", 1)[1] for n in pipe.named_steps["prep"].get_feature_names_out()]
    sel = [names[i] for i in np.where(pipe.named_steps["select"].get_support())[0]]
    meta = {
        "available": True, "type": "MLP 16-8 (scikit-learn), L2=10, 8 features selecionadas",
        "target": "score de saúde sem vazamento (2×erros + avisos)", "n_samples": int(len(df)),
        "clients": sorted(df.client.unique().tolist()), "cv_mae": round(float(mae), 3), "baseline_mae": round(float(base), 3),
        "selected_features": sel, "selected_labels": [LABELS.get(s, s) for s in sel],
        "trained_at": datetime.now().isoformat(timespec="seconds"),
    }
    if path:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        joblib.dump({"pipeline": pipe, "meta": meta}, path)
    if verbose:
        print(f"[modelo] MAE CV {mae:.2f} (média: {base:.2f}) com {len(df)} computadores; features: {', '.join(sel)}")
    return {"pipeline": pipe, "meta": meta}


def load(path: str) -> dict | None:
    import joblib
    if path and os.path.exists(path):
        return joblib.load(path)
    return None


def risk_level(pred: float) -> str:
    return "alto" if pred >= 5 else ("médio" if pred >= 2.5 else "baixo")


def predict(model: dict, collection) -> pd.DataFrame:
    """Risco previsto por computador da coleta + comparação com o score real."""
    P = computer_features(collection.rows)
    if P.empty or not model or "pipeline" not in model:
        return pd.DataFrame(columns=["device", "risk_pred", "risk_level", "score_now", "hidden_risk"])
    for f in FEATURES:
        if f not in P:
            P[f] = np.nan
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        pred = np.clip(model["pipeline"].predict(P[FEATURES]), 0, None)
    T = targets(collection.rows, P.device)
    out = pd.DataFrame({"device": P.device, "risk_pred": np.round(pred, 2)})
    out["risk_level"] = out.risk_pred.map(risk_level)
    out["score_now"] = out.device.map(T.health_score_nl).fillna(0).values
    out["hidden_risk"] = (out.risk_pred - out.score_now) >= 1.5
    # nós sem 800xA (ex.: controladores de domínio) ficam fora: o modelo foi treinado em nós 800xA
    no800 = (P.abb_sw_packages.fillna(0) == 0).values
    out.loc[no800, ["risk_pred"]] = np.nan
    out.loc[no800, "risk_level"] = "n/a (sem 800xA)"
    out.loc[no800, "hidden_risk"] = False
    return out
