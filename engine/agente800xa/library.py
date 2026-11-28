"""Biblioteca de coletas: guarda os arquivos enviados sem nunca sobrescrever.

Estrutura:  biblioteca/<Cliente>/<AAAA-MM-DD>/<arquivo original>.xlsx|.docx  +  biblioteca/manifest.json

- Excel (todos os KPIs) e Word (Performance Detailed) da mesma coleta ficam na mesma pasta (pareados por
  cliente e data da coleta; se o nome do cliente não estiver no arquivo, pelo SID).
- Arquivo idêntico (mesmo conteúdo) enviado de novo é ignorado.
- Arquivo com o mesmo nome e conteúdo diferente recebe sufixo (_v2, _v3...): nada é sobrescrito.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
from datetime import datetime

from .context import read_report
from .ingest import load_collections

MANIFEST = "manifest.json"


def _sha(path: str) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_manifest(lib: str) -> list[dict]:
    p = os.path.join(lib, MANIFEST)
    if os.path.exists(p):
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    return []


def save_manifest(lib: str, entries: list[dict]) -> None:
    os.makedirs(lib, exist_ok=True)
    tmp = os.path.join(lib, MANIFEST + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(entries, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, os.path.join(lib, MANIFEST))


def _safe(name: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-_ " else "_" for ch in name).strip() or "Cliente"


def add_files(lib: str, files: list[str], log=print, cache_dir: str | None = None) -> list[dict]:
    """Copia os arquivos para a biblioteca. Devolve as entradas novas."""
    entries = load_manifest(lib)
    known = {e["sha1"] for e in entries}
    # mapa SID -> cliente (para parear Word/Excel sem o nome do cliente no arquivo)
    sid_client = {e["sid"]: e["client"] for e in entries if e.get("sid")}
    new = []
    # Excel primeiro: definem cliente/data; Word depois se encaixa
    order = sorted(files, key=lambda f: 0 if f.lower().endswith(".xlsx") else 1)
    for f in order:
        ext = os.path.splitext(f)[1].lower()
        if ext not in (".xlsx", ".docx") or os.path.basename(f).startswith("~$"):
            log(f"[aviso] ignorado (aceita só .xlsx e .docx): {os.path.basename(f)}")
            continue
        sha = _sha(f)
        if sha in known:
            log(f"[biblioteca] já existia, mantido: {os.path.basename(f)}")
            continue
        try:
            if ext == ".xlsx":
                cs = load_collections([f], cache_dir=cache_dir, verbose=False)
                c = cs[0] if cs else None
                if c is None or c.rows.empty:
                    log(f"[aviso] {os.path.basename(f)} não parece uma exportação 'todos os KPIs' do MCS Analyzer; ignorado")
                    continue
                client, sid, when, kind = c.client, c.sid, c.collected_at, "excel"
            else:
                r = read_report(f)
                if not (r.findings or r.company):
                    log(f"[aviso] {os.path.basename(f)} não parece um relatório 'Performance Detailed'; ignorado")
                    continue
                client, sid, when, kind = r.client, r.sid, r.collected_at, "word"
        except Exception as ex:  # arquivo corrompido ou de outro tipo
            log(f"[aviso] não foi possível ler {os.path.basename(f)}: {ex}")
            continue
        if client == os.path.splitext(os.path.basename(f))[0] and sid in sid_client:
            client = sid_client[sid]
        if sid:
            sid_client.setdefault(sid, client)
        day = when.strftime("%Y-%m-%d") if when else "sem-data"
        folder = os.path.join(lib, _safe(client), day)
        os.makedirs(folder, exist_ok=True)
        base, e = os.path.splitext(os.path.basename(f))
        dest, k = os.path.join(folder, base + e), 2
        while os.path.exists(dest):
            dest = os.path.join(folder, f"{base}_v{k}{e}")
            k += 1
        shutil.copy2(f, dest)
        entry = {"client": client, "sid": sid, "date": day, "kind": kind, "file": os.path.relpath(dest, lib).replace("\\", "/"),
                 "original_name": os.path.basename(f), "sha1": sha, "added_at": datetime.now().isoformat(timespec="seconds")}
        entries.append(entry)
        known.add(sha)
        new.append(entry)
        log(f"[biblioteca] guardado: {client} · {day} · {kind} · {os.path.basename(dest)}")
    save_manifest(lib, entries)
    return new


def collections(lib: str) -> list[dict]:
    """Coletas da biblioteca: um item por cliente+data com os arquivos Excel e Word."""
    groups = {}
    for e in load_manifest(lib):
        if not os.path.exists(os.path.join(lib, e["file"])):
            continue  # removido manualmente
        g = groups.setdefault((e["client"], e["date"]), {"client": e["client"], "date": e["date"], "excel": [], "word": [], "sid": e.get("sid", "")})
        g[e["kind"]].append(e["file"])
        if e.get("sid"):
            g["sid"] = e["sid"]
    out = []
    for g in groups.values():
        g["excel_names"] = [os.path.basename(f) for f in g["excel"]]
        g["word_names"] = [os.path.basename(f) for f in g["word"]]
        g["status"] = "completa (Excel + Word)" if g["excel"] and g["word"] else ("só Excel (sem contexto Word)" if g["excel"] else "só Word (falta o Excel)")
        out.append(g)
    return sorted(out, key=lambda g: (g["client"], g["date"]))


def clear(lib: str) -> None:
    if os.path.isdir(lib):
        shutil.rmtree(lib)
