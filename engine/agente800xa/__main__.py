"""Linha de comando.

    python -m agente800xa analyze --input ../data/800xA/brutos --out ../output
    python -m agente800xa train   --input ../data/800xA/brutos

`analyze` treina o modelo se ele não existir (ou com --retrain), analisa cada cliente e grava
output/analysis_<cliente>.json e output/index.json (lido pela interface JavaFX).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import defaultdict

from . import model as mdl
from .agent import analyze_client
from .ingest import load_collections

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_MODEL = os.path.join(HERE, "..", "models", "risk_model.joblib")


def _load(args):
    cols = load_collections(args.input, cache_dir=os.path.join(args.out, ".cache"))
    if not cols:
        sys.exit(f"Nenhuma planilha de KPIs encontrada em {args.input}")
    return cols


def main(argv=None):
    ap = argparse.ArgumentParser(prog="agente800xa")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("analyze", "train"):
        p = sub.add_parser(name)
        p.add_argument("--input", required=True, help="pasta com as exportações .xlsx")
        p.add_argument("--out", default=os.path.join(HERE, "..", "..", "output"), help="pasta de saída")
        p.add_argument("--model", default=DEFAULT_MODEL)
        p.add_argument("--retrain", action="store_true")
    args = ap.parse_args(argv)
    os.makedirs(args.out, exist_ok=True)
    cols = _load(args)

    bundle = None if args.retrain or args.cmd == "train" else mdl.load(args.model)
    if bundle is None:
        bundle = mdl.train(cols, path=args.model)
    if args.cmd == "train":
        print(json.dumps(bundle.get("meta", bundle), ensure_ascii=False, indent=2))
        return
    meta = bundle.get("meta", bundle)

    by_client = defaultdict(list)
    for c in cols:
        by_client[c.client].append(c)
    index = []
    for client, cs in sorted(by_client.items()):
        res = analyze_client(cs, model=bundle if "pipeline" in bundle else None, model_meta=meta)
        fn = f"analysis_{client}.json"
        with open(os.path.join(args.out, fn), "w", encoding="utf-8") as fh:
            json.dump(res, fh, ensure_ascii=False, indent=1)
        index.append({"client": client, "file": fn, "collected_at": res["collected_at"],
                      "health_index": res["summary"]["health_index"], "collections": res["collections_found"]})
        print(f"[ok] {client}: índice {res['summary']['health_index']} · {res['summary']['groups']} causas · "
              f"tendência {'sim' if res['trend']['available'] else 'não'} -> {fn}")
    with open(os.path.join(args.out, "index.json"), "w", encoding="utf-8") as fh:
        json.dump({"clients": index}, fh, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
