# Agente analisador e gerador de insights para ABB System 800xA

Programa desktop que recebe o **fingerprint** de cada coleta do **MCS Analyzer** (ABB System 800xA) — o **Excel** com os dados (“todos os KPIs”) e o **Word** com o contexto (“Performance Detailed”) — e transforma centenas de verificações técnicas em **poucas áreas de atenção acionáveis**.

Fluxo automático a cada envio: **análise preditiva** (rede neural de risco por computador) → **insights** escritos por **IA generativa local** (**Qwen3 8B** pelo Ollama, no próprio computador) para cada causa e contexto → **dashboard** (7 páginas) → **roadmap de ações** (o que fazer agora, depois e como).

O agente combina três camadas de IA: **machine learning** (rede neural que estima o risco de cada ativo), **sistema especialista** (regras que agrupam KPIs por causa, detectam causa comum e priorizam) e **IA generativa** (textos individuais por causa, resumo executivo e passos adaptados ao cliente), com **memória de experiências e feedback** que alimenta as próximas análises.

- **Motor em Python:** análise de dados, agente e modelo.
- **Interface em JavaFX:** robustez para o software final.
- Projeto derivado do [ML-Preditiva](https://github.com/LucasVieira-eng/ML-Preditiva). Lá o modelo usava a base NASA Turbofan; aqui usa a base 800xA dos clientes (fictícios) Halliday, Laplace e Resnick.

![Janela](docs/screenshots/00_janela.png)

## O que o agente faz

| Funcionalidade | Como foi implementada |
|---|---|
| Receber Excel + Word sem sobrescrever | `library.py`: cada envio vai para `biblioteca/<Cliente>/<data da coleta>/`. Excel e Word da mesma coleta ficam juntos; arquivo repetido é ignorado e versão diferente com o mesmo nome ganha sufixo `_v2`. Novos envios se somam aos anteriores. |
| Usar o contexto do Word | `context.py` lê planta, nós analisados/não coletados, resumo por seção e, para cada KPI, o **achado, explicação, recomendação, impacto e referência da ABB**. |
| Roadmap de ações | `roadmap.py` + `playbook.py`: fases Imediato (0–7 dias), Curto prazo (30 dias), Médio prazo (1–3 meses) e Planejamento (3–12 meses). Cada ação traz por que, ação imediata, **como fazer (passo a passo)**, responsável, se precisa de parada, ordem sugerida (clientes → servidores redundantes, backup → primário) e as recomendações do Word. Nós não coletados viram ação imediata; problemas recorrentes são antecipados. |
| Ler automaticamente os KPIs com erro, aviso ou alerta | `ingest.py` lê todas as ~300 abas de cada planilha e usa só os resultados Error, Warning e Uncertain. |
| Correlacionar KPIs relacionados e eliminar redundâncias | `catalog.py` liga cada KPI a uma **causa** (ex.: os KPIs de disco do sistema e de disco temporário do 800xA viram "Disco quase cheio"). O agente também descobre pelos dados **KPIs que falham exatamente nas mesmas máquinas** ("causa comum"), por exemplo 56 regras de segurança falhando nos mesmos 34 computadores, o que indica uma GPO não aplicada. |
| Agrupar desvios por tema | 8 temas: Infraestrutura, Sistema operacional, Rede e domínio, 800xA, Controladores, Virtualização, Segurança e Atualizações. |
| Identificar onde há maior concentração de inconsistências | Pontuação por tema e por ativo; mostra quanto do risco está nos 20% de ativos mais afetados. |
| Detectar ativos que concentram problemas | Ranking de ativos com nível crítico, alto, médio ou baixo. |
| Gerar insights automáticos em linguagem simples | Regras e textos prontos: "6 de 46 computadores (13%) estão com o disco acima do limite da ABB", seguido de *Por que importa* e *O que fazer*. |
| Analisar as evidências (sem IA, instantâneo) | `findings.py` lê horários, contagens, nomes e versões dentro de cada KPI e escreve achados específicos do cliente. Ver [Análise das evidências](#análise-das-evidências). |
| Direcionar visualmente a atenção | Cartões ordenados por prioridade, com cor **e** rótulo de severidade, mais gráficos por tema e por ativo. |
| Ocultar a complexidade técnica | KPIs, ativos e evidências ficam no painel recolhido "Detalhes técnicos". |
| Comparar avaliações anteriores (tendências e recorrências) | `trend.py`: o check roda sempre. Com uma só coleta do cliente, a tela avisa; com 2 ou mais, mostra o que é novo, o que foi resolvido, o que é recorrente e a variação do índice de saúde. |
| Resumir centenas de KPIs em poucas áreas | Ex.: Halliday tem 1.367 ocorrências → 823 verificações com problema → 26 causas → 8 prioridades. |
| Analisar equipamentos obsoletos | `obsolescence.py`: Windows fora do homologado ou sem suporte, data de fim de suporte, último patch e controladores AC 800M com upgrade de hardware disponível. |
| Modelo **preditivo** (não preventivo) | `model.py`: rede neural MLP que estima o risco de cada computador e aponta o **risco se formando** (previsto bem acima do atual). |

## IA generativa e aprendizado

- **O que a IA escreve:** para cada causa do roadmap, um insight específico do cliente (com números e ativos), por que importa, ação imediata, passo a passo adaptado (servidores/clientes/controladores, parada, recomendação da ABB), risco de não agir e o nível de confiança. Também o **resumo executivo** da Visão geral e a introdução do roadmap. Os textos aparecem com o selo **✦ IA generativa**.
- **Quem decide o quê:** o sistema especialista continua decidindo o que é problema, a gravidade, a prioridade e a fase. A IA redige e contextualiza, e recebe instruções para usar só os fatos fornecidos.
- **Como o agente aprende:** `conhecimento/experiencias.jsonl` guarda o que cada análise encontrou e o que foi resolvido ou persistiu na coleta seguinte. `conhecimento/feedback.jsonl` guarda as avaliações 👍/👎 e os comentários feitos nos cards. Nas próximas análises, o agente busca as experiências e o feedback das mesmas causas e os envia à IA, que adapta os textos (por exemplo, não repete um passo que alguém disse que não se aplica). É aprendizado por memória e retorno do usuário; o modelo de linguagem em si não é retreinado.
- **Modelo:** **Qwen3 8B** rodando no próprio computador pelo [Ollama](https://ollama.com). Nada sai da máquina, não há custo por uso e funciona sem internet depois da instalação. Para tirar o melhor de um modelo de 8B, o agente manda lotes pequenos (3 causas por chamada), pede a resposta em JSON, desliga o modo de raciocínio do Qwen3 (`/no_think`) e corrige respostas fora do formato.
- **Instalação:** automática. Na primeira vez, o `executar.bat` instala o Ollama e baixa o `qwen3:8b` (~5 GB). Também dá para rodar só o `instalar_ia_local.bat` ou, à mão, instalar o Ollama e rodar `ollama pull qwen3:8b`.
- **Configuração (opcional):** no app, **IA generativa…** liga/desliga a IA, troca o modelo (ex.: `qwen3:14b`, depois de `ollama pull`) e o endereço do Ollama. Fica em `config/ia.json` (fora do Git). Por variável de ambiente: `AGENTE_LLM_MODEL` e `OLLAMA_HOST`.
- **Velocidade:** com GPU NVIDIA de 8 GB ou mais, uma análise leva poucos minutos. Se a GPU não for suportada (por exemplo, driver antigo), o agente repete automaticamente só no processador: funciona, mas é bem mais lento. Atualizar o driver da NVIDIA costuma resolver.
- **Sem Ollama ou sem o modelo:** a análise funciona normalmente com os textos das regras, e a Visão geral avisa o motivo.
- **Cache:** reanalisar sem mudanças usa o cache (`output/.cache/genai`) e não chama o modelo de novo.
- **Custo:** nenhum por uso; só o hardware e a energia. Detalhes em [docs/custos_ia.md](docs/custos_ia.md).

## Análise das evidências

Além da contagem ("9 de 9 computadores…"), o agente lê os detalhes de cada KPI e escreve o que eles mostram. É lógica sobre os dados já coletados: roda na hora, sem custo e sem IA, e cada frase tem uma regra auditável por trás (`engine/agente800xa/findings.py`).

| Regra | O que detecta | Exemplo real |
|---|---|---|
| Rede redundante (RNRP) | Vários nós perdendo o mesmo caminho no mesmo intervalo → equipamento comum (switch/uplink). As duas redes caindo juntas → causa comum às duas (energia, reinício). Um nó perdendo os dois caminhos sozinho → o próprio nó. | Laplace: 9 nós perderam o caminho 1 da área 20 entre 14:55 e 14:58 de 26/10. |
| Log do Windows: mesma contagem | O mesmo número exato de eventos em nós diferentes → a mesma falha repetindo (ex.: serviço em loop). Contagens no teto da coleta (2.500) não contam. | Laplace: IV-259K-01 e -02 com exatamente 1.251 falhas do `ABB.xA.SystemInstaller.AgentHost.exe`. |
| Log do Windows: concentração e passos | Poucos nós com quase todos os eventos; fontes espalhadas (GPO, DNS…) → problema comum. O passo a passo só inclui as fontes que existem nos dados, citando máquinas e contagens. | Halliday: desligamento inesperado (Kernel-Power) 39 vezes em BR2290182; o passo de driver de vídeo só aparece onde há erro de driver. |
| Fonte de horário | Nós buscando a hora em servidor da internet (`time.windows.com`, `pool.ntp.org`…) numa rede de automação; várias configurações diferentes. Cria a causa mesmo quando o KPI passou. | Halliday: 38 de 44 nós usam `time.windows.com`; só 6 usam o servidor interno. |
| Rollups | Os mesmos pacotes faltando na maioria dos nós → uma campanha única, com a lista dos rollups. | Halliday: as 428 pendências são 9 pacotes faltando nos mesmos 44 nós. |

As regras não dependem de nomes de máquinas, de áreas nem do tamanho da planta, toleram variações de nome dos campos entre versões do coletor (`Event ID`/`EventID`, datas com ou sem espaço) e, se um dado vier num formato inesperado, a regra é ignorada sem quebrar a análise. Os testes em `engine/tests/test_findings.py` usam dados sintéticos com outros nomes e formatos, além dos 3 clientes.

## As 7 páginas

1. **Visão geral:** resumo executivo da IA, índice de saúde, contexto do relatório, análise preditiva, tendência, concentração por tema e por ativo, causas comuns e informações do modelo. As prioridades ficam só no Roadmap.
2. **Saúde do sistema:** saúde por tema; problemas de recursos, Windows, rede, 800xA e controladores; tabela de computadores com risco previsto; tabela dos AC 800M.
3. **Vulnerabilidades e riscos operacionais:** falhas de segurança por tipo, ativos mais expostos, causa comum, licenças, backup, redundância, sincronização de horário e domínio.
4. **Atualizações tecnológicas:** patches, Windows Update, versão do Windows, rollups do 800xA, software de terceiros e tabela de obsolescência.
5. **Oportunidades de manutenção:** ações ordenadas por impacto/esforço (com "ganho rápido"), gráfico risco previsto × situação atual, máquinas com risco se formando e controladores com carga alta.
6. **Roadmap de ações:** o plano por fase, com passo a passo e recomendações da ABB.
7. **Arquivos e contexto:** coletas na biblioteca (Excel/Word, situação do par) e o contexto do relatório Word do cliente.

| Visão geral | Saúde | Riscos |
|---|---|---|
| ![](docs/screenshots/01_visao_geral.png) | ![](docs/screenshots/02_saude.png) | ![](docs/screenshots/03_riscos.png) |

| Atualizações | Manutenção | Roadmap |
|---|---|---|
| ![](docs/screenshots/04_atualizacoes.png) | ![](docs/screenshots/05_manutencao.png) | ![](docs/screenshots/06_roadmap.png) |

| Arquivos e contexto | Analisando |
|---|---|
| ![](docs/screenshots/07_arquivos.png) | ![](docs/screenshots/08_analisando.png) |

## Como rodar

Pré-requisito: só **Windows 10/11 com internet na primeira vez**. O `executar.bat` baixa o que faltar:

| O quê | Como | Tamanho |
|---|---|---|
| Python 3.12 (se não houver 3.10+) | winget ou instalador do python.org, só para o usuário | ~25 MB |
| Ollama + modelo Qwen3 8B (IA local) | winget ou instalador do ollama.com; `ollama pull qwen3:8b` | ~5,5 GB |
| Java 21 e Maven | portáteis, na pasta `.tools` (o PATH do sistema não muda) | ~200 MB |
| Bibliotecas do Python e JavaFX | pip e Maven | ~300 MB |

Nas próximas vezes ele só confere, inicia o Ollama se estiver fechado e abre o app. Para pular a IA local de propósito (o app usa só os textos das regras), defina `AGENTE_SEM_IA_LOCAL=1`.

**Windows:** dê dois cliques em `executar.bat`. Na primeira vez ele prepara tudo (pode levar de 10 a 30 minutos, quase todo o tempo é o download do modelo) e abre o app **vazio**, já com a IA local ligada.

**Usar o app:**
1. Clique em **Enviar arquivos…** (ou arraste os arquivos para a janela).
2. Escolha o **Excel** (`… - todos os KPIs.xlsx`) e o **Word** (`…_Performance_Detailed….docx`) da coleta. Pode enviar vários clientes de uma vez.
3. O app mostra as etapas (arquivos → análise preditiva → insights → dashboard → roadmap) e, ao terminar, abre a Visão geral. Troque de cliente no topo.
4. Novos envios são somados à biblioteca, sem sobrescrever. Enviar outra coleta do mesmo cliente (data diferente) ativa a tendência e a previsão no tempo.
5. **Arquivos e contexto** lista tudo o que foi enviado; **Limpar biblioteca…** apaga tudo (pede confirmação).

![Tela inicial](docs/screenshots/00_inicio.png)

Manualmente (Linux/macOS, ou Windows com Java 21 e Maven instalados):

```bash
pip install -r engine/requirements.txt
cd app-javafx
mvn javafx:run
```

Motor sem interface (gera `output/analysis_<cliente>.json`):

```bash
cd engine
python -m agente800xa analyze --add "Cliente X - todos os KPIs.xlsx" "Cliente X_Performance_Detailed.docx" --library ../biblioteca --out ../output
python -m agente800xa analyze --library ../biblioteca --out ../output     # reanalisa tudo o que já foi enviado
```

- Na primeira análise o modelo é treinado com os arquivos enviados + a base de referência em `data/800xA/brutos` (~10 s).
- Se o Python não estiver no PATH, defina `AGENTE_PYTHON` com o caminho do executável.
- Testes do motor: `cd engine && python -m pytest -q tests`. Inclui um teste que simula uma segunda coleta para validar a tendência.

## Arquitetura

```
Excel + Word enviados ──► biblioteca ──► engine (Python)                                  ──► output/*.json ──► app-javafx (JavaFX)
                              ingest → catalog/agrupamento → modelo (MLP)
                              → obsolescência → tendência → insights
```

```
engine/agente800xa/
  ingest.py        leitura das planilhas Excel (com cache)
  context.py       leitura do relatório Word (planta, nós, achados e recomendações da ABB)
  library.py       biblioteca de coletas: guarda Excel + Word por cliente/data, sem sobrescrever
  roadmap.py       roadmap de ações em 4 fases
  genai.py         IA generativa local (Qwen3 8B via Ollama): textos por causa, resumo executivo, cache
  memory.py        memória de experiências e feedback do usuário
  playbook.py      como fazer cada ação: passos, responsável, janela/parada
  catalog.py       temas, causas, textos simples, ações, criticidade e esforço
  findings.py      análise das evidências: regras que cruzam horários, contagens, fontes de tempo e versões
  features.py      features numéricas por computador e controlador
  model.py         rede neural MLP (scikit-learn): treino, validação e previsão de risco
  obsolescence.py  equipamentos e software obsoletos ou fora do homologado
  trend.py         check de histórico e comparação entre avaliações
  agent.py         priorização, causas comuns, concentração e montagem das 5 páginas
  __main__.py      linha de comando (analyze / train)
app-javafx/        interface (Json.java, Ui.java, Pages.java, App.java, EngineRunner.java)
src/EDA_800xA/     análise exploratória que fundamentou as escolhas (gráficos em plots/)
```

## Modelo preditivo

- **Alvo:** score de saúde = 2 × KPIs de performance em erro + KPIs em aviso. Ficam de fora os KPIs calculados a partir das próprias entradas, para evitar vazamento.
- **Rede:** MLP 16-8 com regularização L2 forte e as 8 features mais informativas, selecionadas dentro do pipeline.
- **Desempenho:** com 89 computadores, a validação cruzada dá MAE entre 1,1 e 1,3 contra 1,7 de prever a média.
- **Como é usado:** a máquina com risco previsto ≥ 1,5 ponto acima do atual é marcada como **risco se formando**. Nós sem 800xA (controladores de domínio) ficam fora do modelo.
- **Limitação:** cada cliente tem uma só coleta, então hoje o modelo estima o risco atual. Com coletas periódicas, o mesmo pipeline pode ter como alvo "problemas na próxima coleta" (previsão no tempo, como o RUL do turbofan). A EDA em `src/EDA_800xA` e `plots/` documenta a escolha das variáveis e os limites (efeito cliente forte).

## Próximos passos

- Agendar coletas periódicas do MCS-DC para alimentar a tendência e treinar a previsão no tempo.
- Revisar o catálogo de textos e ações com especialistas ABB.
- Exportar relatório (PDF) de cada página para enviar ao cliente.
- Persistir o histórico num banco (ex.: SQLite) em vez de pastas de planilhas.

---

### Análise exploratória (base do modelo)

Os scripts `src/EDA_800xA/` (`run_all.sh`) geram as tabelas de `data/800xA/processado/` e os 19 gráficos de `plots/`. Principais achados:

- **Variáveis mais relevantes:** softwares de terceiros, conexões estabelecidas, memória virtual dos processos, eventos críticos do log, RAM usada e serviços monitorados.
- **Rede neural:** só supera a média quando é pequena, regularizada e recebe poucas features.
- **Generalização:** nenhum modelo generaliza bem para um cliente novo (efeito cliente).
