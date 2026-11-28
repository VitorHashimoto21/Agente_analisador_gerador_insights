#!/usr/bin/env bash
# Executa a EDA completa. Coloque os .xlsx em data/800xA/brutos (ou defina KPI_DIR).
set -e
cd "$(dirname "$0")"
python parse.py      # lê todas as abas de KPI das planilhas -> tabela longa
python build.py      # uma linha por computador / controlador + alvos
python analysis.py   # qualidade, correlação, relevância, PCA, MLP vs RF (~2-3 min)
python plots.py      # gera plots/EDA_*.png
