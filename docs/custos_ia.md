# Estimativa de custo da IA generativa

Estimativa de quanto custa a IA generativa (Claude, Anthropic) integrada ao agente. A alternativa **Qwen3 8B local** (Ollama) não tem custo por uso: só o computador que roda o modelo (ver no fim). O restante do app (motor de regras, modelo preditivo e interface) roda localmente e não tem custo de uso.

## Premissas

- **Tamanho medido de uma análise** (uma coleta de um cliente), com os dados de Halliday, Laplace e Resnick:

  | Cliente | Causas no roadmap | Chamadas à API | Entrada (tokens) | Saída (tokens) |
  |---|---|---|---|---|
  | Halliday | 25 | 6 | ~19.500 | ~10.000 |
  | Laplace | 17 | 4 | ~13.200 | ~7.000 |
  | Resnick | 27 | 6 | ~21.500 | ~10.800 |

  Para a conta usamos **20.000 tokens de entrada e 10.000 de saída por análise**, com cerca de 10% de folga para a memória de experiências e o feedback que entram nos pedidos.
- **Reanálises:** cada coleta é analisada em média **1,5 vez**, porque uma reanálise depois de feedback novo gera textos novos. Reanalisar sem mudanças usa o cache e custa zero.
- **Preços da API** (US$ por milhão de tokens, entrada / saída): Sonnet 5.5 US$ 2 / US$ 10; Haiku 5.5 US$ 0,10 / US$ 0,50; Opus 5.5 US$ 4 / US$ 20. Fonte: https://platform.claude.com/docs/en/about-claude/pricing (consultado em 28/11/2026).
- **Câmbio:** US$ 1 = R$ 5,05, referência de outubro/novembro de 2026. Não inclui IOF nem spread do cartão internacional; some cerca de 5% a 10%.
- A tabela de 1 coleta por semana usa 4,33 coletas por mês.

## Custo por análise

| Modelo | US$ por análise | R$ por análise |
|---|---|---|
| **Sonnet 5.5** (padrão do app, recomendado) | US$ 0,14 | R$ 0,71 |
| Haiku 5.5 (econômico) | US$ 0,007 | R$ 0,04 |
| Opus 5.5 (máxima qualidade) | US$ 0,28 | R$ 1,41 |

## Cenários mensais e anuais (R$)

| Cenário | Volume | Análises/mês | Sonnet 5.5 mês | Sonnet 5.5 ano | Haiku 5.5 ano | Opus 5.5 ano |
|---|---|---|---|---|---|---|
| Piloto / hackathon | 3 clientes, 1 coleta/mês | ~5 | R$ 3 | R$ 38 | R$ 2 | R$ 76 |
| Operação regional | 30 clientes, 1 coleta/mês | ~45 | R$ 32 | R$ 382 | R$ 19 | R$ 764 |
| Monitoramento contínuo | 100 clientes, 1 coleta/semana | ~650 | R$ 459 | R$ 5.510 | R$ 276 | R$ 11.021 |
| Escala nacional | 300 clientes, 1 coleta/semana | ~1.950 | R$ 1.378 | R$ 16.531 | R$ 827 | R$ 33.062 |

## Observações

- **Cobrança:** a API da Anthropic cobra por uso (pré-pago com créditos ou fatura), sem mensalidade fixa. O custo acompanha o número de análises.
- **Economia possível sem perder qualidade:**
  - Batch API: análises que não precisam sair na hora podem usar o processamento em lote, com 50% de desconto. Ainda não está implementado no app.
  - Cache de prompt da API: as instruções fixas repetidas em cada chamada podem ser cacheadas.
- **Na prática:** o Sonnet 5.5 custa menos de R$ 1 por relatório de cliente. Mesmo no cenário de 300 clientes com coleta semanal, fica em torno de R$ 1.400 por mês.

## IA local (Qwen3 8B pelo Ollama)

- **Custo por análise:** R$ 0 de API. O modelo roda no próprio computador.
- **Custo real:** hardware e energia. Uma GPU com 8 GB de VRAM (ex.: RTX 3060/4060) roda o `qwen3:8b` quantizado (~5 GB) com folga; sem GPU funciona só com CPU e 16 GB de RAM, mas a análise fica bem mais lenta.
- **Quando compensa:** quando os dados não podem sair da planta, quando não há internet na rede de automação, ou em volumes altos (no cenário de 300 clientes por semana, uma máquina com GPU se paga em poucos meses frente ao Sonnet). O texto é mais simples que o do Claude, e as decisões (o que é problema, prioridade e fase) continuam com as regras do agente nos dois casos.
