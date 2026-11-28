# Agente analisador e gerador de insights: EDA dos KPIs ABB 800xA

Análise exploratória dos KPIs de saúde de sistemas de controle **ABB System 800xA** de três clientes fictícios (Halliday, Laplace e Resnick). O objetivo é identificar as variáveis mais importantes e as correlações que vão alimentar um **modelo preditivo de rede neural**, seguindo o fluxo do projeto [ML-Preditiva](https://github.com/LucasVieira-eng/ML-Preditiva) (NASA Turbofan).

## Estrutura

```
data/800xA/brutos/        exportações "todos os KPIs" (.xlsx) e relatórios Performance Detailed (.docx)
data/800xA/processado/    tabelas geradas pela EDA (CSV)
src/EDA_800xA/            scripts da análise
plots/                    gráficos EDA_*.png
```

| Script | O que faz |
|---|---|
| `parse.py` | Lê as ~300 abas de cada planilha e gera uma tabela longa (cliente, KPI, dispositivo, resultado, campos). |
| `build.py` | Monta uma linha por computador e uma por controlador AC 800M, com as features numéricas e os alvos. |
| `analysis.py` | Qualidade dos dados, correlação de Spearman, informação mútua, importância por permutação (MLP e Random Forest), PCA, validação cruzada e curva de aprendizado. |
| `plots.py` | Gera os 19 gráficos em `plots/`. |

## Como rodar

```bash
pip install -r requirements.txt
bash src/EDA_800xA/run_all.sh        # ~3 min; usa data/800xA/brutos (ou defina KPI_DIR)
```

## Dados

- Cada planilha é **uma única coleta** (MCS-DC, analisada no MCS Analyzer 26.7.332), não uma série temporal.
- Unidade de análise: **89 computadores** (46 Halliday, 9 Laplace, 34 Resnick) e **70 controladores AC 800M**.
- Os totais de erros e avisos de performance batem com os relatórios Word: Halliday 12/7, Laplace 10/2, Resnick 9/13.
- 43 features numéricas foram extraídas. Sobram 33 depois de descartar 6 constantes e 4 redundantes (|ρ| ≥ 0,85).

## Alvo

**Score de saúde** = 2 × (KPIs de performance em Error) + (KPIs em Warning), por computador.
A versão usada (`health_score_nl`) **exclui os KPIs calculados diretamente a partir de uma feature** (ex.: *System Disk Utilization* vem do % de disco). Sem isso, o modelo só reaprende os limiares da ABB. Um alvo binário "tem erro?" ficaria desbalanceado (82% positivos).

## Principais resultados

**Features mais relevantes** (média do ranking de Spearman, informação mútua e permutação em MLP e RF):

1. Softwares de terceiros instalados (ρ = −0,48)
2. Conexões TCP estabelecidas (ρ = −0,40)
3. Memória virtual do maior processo
4. Memória virtual total dos processos (ρ = +0,37)
5. Tipos de evento crítico no log do Windows (ρ = +0,47)
6. RAM usada (ρ = −0,24)
7. Serviços monitorados (ρ = −0,52)
8. Núcleos de CPU, nº de processos, tamanho do disco C:

Várias delas variam muito entre clientes (Kruskal-Wallis p < 0,01): parte do sinal é o **efeito cliente**.

**Modelos de base** (MAE em pontos de score; 5-fold repetido 3×):

| Modelo | 5-fold | Deixa um cliente de fora |
|---|---|---|
| Média (referência) | 1,69 | 2,46 |
| MLP 32-16, todas as features | 1,50 (R² −1,16) | 3,89 |
| MLP 16-8 regularizada + 8 features selecionadas no fold | **1,22** | 3,03 |
| Random Forest | 1,19 | 2,99 |

- A rede neural grande decora os 89 exemplos. Pequena, com L2 forte e seleção de features, ela empata com a Random Forest.
- **Nenhum modelo generaliza para um cliente novo.** A curva de aprendizado ainda cai: mais dados devem ajudar.
- Controladores AC 800M: só 2 de 70 têm erro, então ainda não há alvo para treinar.

## Próximos passos para a rede neural

1. **Coletar periodicamente** (MCS-DC diário/semanal) e montar uma série temporal por máquina. Aí dá para usar a CNN/LSTM/TCN do ML-Preditiva com janelas e um alvo "ciclos até o próximo Error", o análogo do RUL do turbofan.
2. Enquanto houver uma coleta só: MLP pequena (16-8), `StandardScaler`, `log1p` nas features de cauda longa, perda Huber, 8–12 features da lista acima.
3. Validar deixando um cliente de fora e tratar o efeito cliente (one-hot/embedding do cliente ou z-score dentro do cliente).
4. Separar populações: controladores de domínio sem 800xA aparecem como outliers no PCA.
