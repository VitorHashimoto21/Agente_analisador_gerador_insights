"""Agente analisador e gerador de insights para KPIs ABB System 800xA.

Fluxo: ingest (planilhas) -> catalog/grouping (temas e causas) -> model (risco previsto)
-> obsolescence -> trend (se houver histórico) -> insights -> agent (JSON para a interface).
"""
__version__ = "0.1.0"
