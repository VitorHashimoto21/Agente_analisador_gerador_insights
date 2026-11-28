"""Leitura das exportações "todos os KPIs" do MCS Analyzer (.xlsx).

Cada arquivo vira uma `Collection`: uma coleta de um cliente numa data, com uma tabela longa
(uma linha por KPI x dispositivo x item) e o índice de KPIs ("Table of content").
"""
from __future__ import annotations

import hashlib
import os
import pickle
import re
from dataclasses import dataclass, field
from datetime import datetime
from glob import glob

import pandas as pd

RESULTS = ["Error", "Warning", "Uncertain", "Passed", "Info", "ToBeDone", "Skipped"]
CACHE_VERSION = 2
TOC_COLS = ["L1", "L2", "L3", "L4", "L5", "L6", "KPI", "R", "KPI Result"] + RESULTS


@dataclass
class Collection:
    client: str
    sid: str
    collected_at: datetime | None
    source_file: str
    analyzer_version: str = ""
    collector: str = ""
    rows: pd.DataFrame = field(default_factory=pd.DataFrame)  # client, kpi, kpi_result, device, result, fields, L2..L4
    toc: pd.DataFrame = field(default_factory=pd.DataFrame)

    @property
    def key(self) -> str:
        d = self.collected_at.strftime("%Y-%m-%d %H:%M") if self.collected_at else "?"
        return f"{self.client} @ {d}"


def _client_from_name(path: str) -> str | None:
    m = re.search(r"Cliente[_ ]+([A-Za-z0-9]+)", os.path.basename(path))
    return m.group(1) if m else None


def _parse_date(s) -> datetime | None:
    if isinstance(s, datetime):
        return s
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%m/%d/%Y %I:%M:%S %p"):
        try:
            return datetime.strptime(str(s).strip(), fmt)
        except ValueError:
            continue
    return None


def read_collection(path: str) -> Collection:
    """Lê um .xlsx de KPIs e devolve a coleta."""
    import openpyxl

    wb = openpyxl.load_workbook(path, read_only=True)
    sid, when, version, collector, upload = "", None, "", "", None
    rows, toc = [], []
    for ws in wb.worksheets:
        data = list(ws.iter_rows(values_only=True))
        if ws.title == "Export Information":
            hdr_i = None
            for i, r in enumerate(data):
                if not r or len(r) < 3:
                    continue
                if r[1] == "MCS Analyzer version:":
                    version = str(r[2] or "")
                if r[1] == "Data set name:" and when is None:
                    m = re.search(r"(\d{4}-\d{2}-\d{2}(?: \d{2}:\d{2})?)", str(r[2] or ""))
                    upload = _parse_date(m.group(1)) if m else None
                if r[1] == "Collection file name" or (len(r) > 4 and r[4] == "Collection date"):
                    hdr_i = i
                    continue
                if hdr_i is not None and i == hdr_i + 1:
                    sid = str(r[1] or "").removesuffix(".zip")
                    collector = f"{r[2] or ''} {r[3] or ''}".strip()
                    when = _parse_date(r[4]) if len(r) > 4 else None
            if when is None:
                when = upload
            continue
        if ws.title == "Table of content":
            for r in data[2:]:
                if r and len(r) > 1:
                    toc.append(list(r[1:1 + len(TOC_COLS)]) + [None] * (len(TOC_COLS) - len(r[1:1 + len(TOC_COLS)])))
            continue
        kpi = kres = None
        hi = None
        for i, r in enumerate(data[:15]):
            if r and len(r) > 1 and isinstance(r[1], str):
                if r[1].startswith("KPI:"):
                    kpi = r[1][4:].strip()
                elif r[1].startswith("Result:"):
                    kres = r[1][7:].strip()
            if r and "Result" in r and "Device" in r:
                hi = i
                break
        if hi is None or kpi is None:
            continue
        hdr = [str(h) if h is not None else f"c{j}" for j, h in enumerate(data[hi])]
        for r in data[hi + 1:]:
            if not r or all(x is None for x in r):
                continue
            d = dict(zip(hdr, r))
            if d.get("Result") is None:
                continue
            f = {k: v for k, v in d.items() if k not in ("R", "Result", "Device", "c0") and v is not None}
            rows.append((kpi, kres, d.get("Device"), d.get("Result"), f))
    client = _client_from_name(path) or sid or os.path.splitext(os.path.basename(path))[0]
    df = pd.DataFrame(rows, columns=["kpi", "kpi_result", "device", "result", "fields"])
    df.insert(0, "client", client)
    tdf = pd.DataFrame(toc, columns=TOC_COLS)
    cat = tdf.dropna(subset=["KPI"]).drop_duplicates("KPI").set_index("KPI")
    for c in ("L2", "L3", "L4"):
        df[c] = df.kpi.map(cat[c])
    df["device"] = df.device.fillna("800xA").astype(str)
    return Collection(client=client, sid=sid, collected_at=when, source_file=os.path.basename(path),
                      analyzer_version=version, collector=collector, rows=df, toc=tdf)


def _hash(path: str) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def load_collections(inputs, cache_dir: str | None = None, verbose: bool = True) -> list[Collection]:
    """Lê arquivos .xlsx e/ou pastas (recursivo), usando cache por conteúdo do arquivo."""
    if isinstance(inputs, str):
        inputs = [inputs]
    files = []
    for p in inputs:
        if os.path.isdir(p):
            files += glob(os.path.join(p, "**", "*.xlsx"), recursive=True)
        elif p.lower().endswith(".xlsx") and os.path.exists(p):
            files.append(p)
        elif verbose:
            print(f"[aviso] ignorado (não é .xlsx ou não existe): {p}")
    files = sorted({os.path.abspath(f) for f in files if not os.path.basename(f).startswith("~$")})
    out = []
    for f in files:
        cached = None
        if cache_dir:
            os.makedirs(cache_dir, exist_ok=True)
            cached = os.path.join(cache_dir, f"v{CACHE_VERSION}_" + _hash(f) + ".pkl")
            if os.path.exists(cached):
                with open(cached, "rb") as fh:
                    out.append(pickle.load(fh))
                if verbose:
                    print(f"[cache] {os.path.basename(f)}")
                continue
        if verbose:
            print(f"[lendo] {os.path.basename(f)} ...")
        col = read_collection(f)
        if col.rows.empty:
            if verbose:
                print(f"  ignorado: nenhuma aba de KPI reconhecida")
            continue
        if cached:
            with open(cached, "wb") as fh:
                pickle.dump(col, fh)
        out.append(col)
    return out
