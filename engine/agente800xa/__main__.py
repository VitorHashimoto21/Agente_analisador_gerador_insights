"""Linha de comando.

Fluxo usado pela interface (biblioteca acumulativa, nada é sobrescrito):
    python -m agente800xa analyze --add "Cliente X - todos os KPIs.xlsx" "Cliente X_Performance_Detailed.docx" \
                                  --library ../biblioteca --out ../output
    python -m agente800xa analyze --library ../biblioteca --out ../output          (reanalisa tudo o que já foi enviado)
    python -m agente800xa clear   --library ../biblioteca                           (esvazia a biblioteca)

Análise direta de arquivos/pastas, sem biblioteca:
    python -m agente800xa analyze --input ../data/800xA/brutos --out ../output

Etapas: 1) recebe os arquivos  2) análise preditiva (modelo de risco)  3) insights  4) dashboard  5) roadmap.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import defaultdict
from glob import glob

from . import genai
from . import library as lib
from . import memory
from . import model as mdl
from .agent import analyze_client
from .context import read_report
from .ingest import load_collections

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
DEFAULT_MODEL = os.path.join(HERE, "..", "models", "risk_model.joblib")


def step(n, text):
    print(f"[etapa {n}/5] {text}", flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="agente800xa")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("analyze", "train"):
        p = sub.add_parser(name)
        p.add_argument("--add", nargs="+", default=[], help="arquivos .xlsx/.docx para guardar na biblioteca")
        p.add_argument("--library", help="pasta da biblioteca de coletas (acumulativa)")
        p.add_argument("--input", nargs="+", default=[], help="arquivos/pastas para análise direta (sem biblioteca)")
        p.add_argument("--out", default=os.path.join(ROOT, "output"), help="pasta de saída")
        p.add_argument("--model", default=DEFAULT_MODEL)
        p.add_argument("--reference", default=os.path.join(ROOT, "data", "800xA", "brutos"),
                       help="base de referência usada para treinar o modelo")
        p.add_argument("--retrain", action="store_true")
        p.add_argument("--no-ai", action="store_true", help="não usar IA generativa (só regras)")
        p.add_argument("--knowledge", default=os.path.join(ROOT, "conhecimento"), help="memória de experiências e feedback")
    c = sub.add_parser("clear")
    c.add_argument("--library", required=True)
    f = sub.add_parser("feedback", help="registra a avaliação do usuário sobre um texto gerado")
    f.add_argument("--client", required=True)
    f.add_argument("--cause", required=True)
    f.add_argument("--rating", choices=["up", "down"], required=True)
    f.add_argument("--comment", default="")
    f.add_argument("--text", default="")
    f.add_argument("--knowledge", default=os.path.join(ROOT, "conhecimento"))
    args = ap.parse_args(argv)

    if args.cmd == "feedback":
        memory.record_feedback(args.knowledge, args.client, args.cause, args.rating, args.comment, args.text)
        print("[ok] feedback registrado; será usado nas próximas análises")
        return

    if args.cmd == "clear":
        lib.clear(args.library)
        print("[ok] biblioteca esvaziada")
        return

    os.makedirs(args.out, exist_ok=True)
    cache = os.path.join(args.out, ".cache")

    # ---------- 1) arquivos ----------
    step(1, "Recebendo e organizando os arquivos")
    words = []
    if args.library:
        if args.add:
            lib.add_files(args.library, args.add, cache_dir=cache)
        colls = lib.collections(args.library)
        xlsx = [os.path.join(args.library, f) for g in colls for f in g["excel"]]
        words = [os.path.join(args.library, f) for g in colls for f in g["word"]]
        for g in colls:
            print(f"[biblioteca] {g['client']} · {g['date']} · {g['status']}")
    else:
        colls = []
        xlsx = []
        for p in args.input:
            if os.path.isdir(p):
                xlsx.append(p)
                words += glob(os.path.join(p, "**", "*.docx"), recursive=True)
            elif p.lower().endswith(".docx"):
                words.append(p)
            else:
                xlsx.append(p)
    cols = load_collections(xlsx, cache_dir=cache) if xlsx else []
    contexts = []
    for w in words:
        if os.path.basename(w).startswith("~$"):
            continue
        try:
            contexts.append(read_report(w))
        except Exception as ex:
            print(f"[aviso] não foi possível ler o Word {os.path.basename(w)}: {ex}")
    print(f"[entrada] {len(cols)} planilha(s) Excel e {len(contexts)} relatório(s) Word")
    if not cols:
        sys.exit("Nenhuma planilha Excel 'todos os KPIs' do MCS Analyzer disponível. Envie o Excel (o Word sozinho não basta).")

    # ---------- 2) análise preditiva ----------
    step(2, "Análise preditiva (modelo de risco por computador)")
    bundle = None if args.retrain or args.cmd == "train" else mdl.load(args.model)
    if bundle is None:
        train_cols = list(cols)
        if os.path.isdir(args.reference):
            seen = {(c.client, c.collected_at) for c in cols}
            train_cols += [c for c in load_collections(args.reference, cache_dir=cache, verbose=False)
                           if (c.client, c.collected_at) not in seen]
        bundle = mdl.train(train_cols, path=args.model)
    if args.cmd == "train":
        print(json.dumps(bundle.get("meta", bundle), ensure_ascii=False, indent=2))
        return
    meta = bundle.get("meta", bundle)

    # ---------- 3-5) insights, dashboard, roadmap ----------
    step(3, "Gerando insights" + ("" if args.no_ai else " (regras + IA generativa)"))
    by_client, ctx_by_client = defaultdict(list), defaultdict(list)
    for c in cols:
        by_client[c.client].append(c)
    sid_client = {c.sid: c.client for c in cols if c.sid}
    for r in contexts:
        ctx_by_client[r.client if r.client in by_client else sid_client.get(r.sid, r.client)].append(r)
    results = []
    for client, cs in sorted(by_client.items()):
        res = analyze_client(cs, model=bundle if "pipeline" in bundle else None, model_meta=meta,
                             contexts=ctx_by_client.get(client))
        if args.no_ai:
            res["genai"] = {"available": False, "reason": "Análise rodada sem IA generativa (--no-ai)."}
        else:
            ids = [i["id"] for ph in res["pages"]["roadmap"]["phases"] for i in ph["items"]]
            les = memory.lessons(args.knowledge, ids, client, (res.get("collected_at") or "")[:10])
            res = genai.enrich(res, ROOT, cache, les)
        res["memory"] = memory.stats(args.knowledge)
        memory.record_analysis(args.knowledge, res)
        results.append((client, res))
        print(f"[ok] {client}: índice {res['summary']['health_index']} · {res['summary']['groups']} causas · "
              f"contexto Word {'sim' if res['context'] else 'não'} · tendência {'sim' if res['trend']['available'] else 'não'} · "
              f"IA {'sim' if res['genai'].get('available') else 'não'}")
    step(4, "Montando o dashboard")
    index = []
    for client, res in results:
        fn = f"analysis_{client}.json"
        with open(os.path.join(args.out, fn), "w", encoding="utf-8") as fh:
            json.dump(res, fh, ensure_ascii=False, indent=1)
        index.append({"client": client, "file": fn, "collected_at": res["collected_at"],
                      "health_index": res["summary"]["health_index"], "collections": res["collections_found"],
                      "has_context": res["context"] is not None})
    with open(os.path.join(args.out, "index.json"), "w", encoding="utf-8") as fh:
        json.dump({"clients": index, "library": colls}, fh, ensure_ascii=False, indent=1)
    step(5, "Roadmap de ações gerado: " + ", ".join(f"{c} ({r['pages']['roadmap']['total']} ações)" for c, r in results))


if __name__ == "__main__":
    main()
