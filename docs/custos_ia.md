# Custo da IA generativa

A IA generativa do agente é o **Qwen3 8B rodando localmente pelo Ollama**. Não há API paga nem cobrança por análise: o custo é só o do computador que roda o modelo.

## Custo por análise

- **API:** R$ 0. Nenhum dado sai do computador.
- **Energia:** uma análise usa a GPU ou a CPU por alguns minutos (com GPU) ou por bem mais tempo (só CPU). Mesmo no pior caso, são centavos de energia.

## Hardware

| Configuração | Como roda o `qwen3:8b` (~5 GB) | Tempo de uma análise |
|---|---|---|
| GPU NVIDIA com 8 GB ou mais de VRAM (ex.: RTX 3060/4060) | Modelo inteiro na GPU | Poucos minutos |
| GPU com 4–6 GB (ex.: GTX 1650) | Parte na GPU, parte na CPU (precisa de driver NVIDIA recente) | Intermediário |
| Só CPU, 16 GB de RAM | Tudo na CPU | Bem mais lento (pode passar de uma hora) |

- Se a GPU falhar ao carregar o modelo (driver antigo, por exemplo), o agente repete automaticamente só na CPU.
- Atualizar o driver da NVIDIA é o primeiro passo para ganhar velocidade.
- Disco: ~5 GB para o modelo, mais ~1 GB do Ollama.

## Quando vale um computador dedicado

Para muitas análises por semana (dezenas de clientes com coleta semanal), um computador com GPU de 8 GB ou mais deixa cada análise em poucos minutos e roda tudo dentro da rede da empresa, sem que os dados dos clientes saiam dela.
