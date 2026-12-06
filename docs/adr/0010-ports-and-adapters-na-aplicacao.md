# 0010. Estruturar a aplicação em portas e adapters, com um único componente falando com o gateway

- Status: aceita
- Data: 2026-12-06
- Nível: software

## Contexto

Na v1, cada feature importava `llm` (o cliente dos dois SDKs) e `config` (modelos e chaves), escolhendo o provider pela função (`call_openai`/`call_anthropic`). Trocar provider ou modelo tocava as features. Os critérios pedem que o código que chama o gateway fique num único componente, que nenhuma feature o importe e que só o ponto de composição dependa dele.

## Opções consideradas

1. Manter `llm` como módulo de funções, só trocando o destino para o gateway: as features continuariam dependendo de um concreto.
2. Uma classe base abstrata herdada pelo cliente do gateway: acoplamento por herança e o mesmo import concreto nas features.
3. Portas (`typing.Protocol`) do lado de quem usa e adapters concretos montados no ponto de composição (inversão de dependência, composição em vez de herança).

## Decisão

Opção 3:

- `ports`: `LanguageModel` (`complete`, `stream`), `TicketSource`, `ReportJobs` e as exceções do contrato (`ModelUnavailable`, `GenerationInterrupted`).
- `adapters.gateway`: **o único componente que chama o gateway** (SDK `openai` apontando para o LiteLLM, `max_retries=0`). Cada instância é uma capacidade lógica, com o seu timeout.
- `adapters.tickets` (leitura de `data/tickets.jsonl`) e `adapters.report_jobs` (tarefas em memória).
- Features (`classification`, `suggestion`, `report`, `extraction`): recebem as portas por parâmetro e não importam `config`, adapters nem SDK.
- `main`: ponto de composição; cria os adapters e entrega a cada feature a sua capacidade.

## Consequências

- Trocar o gateway, ou o cliente HTTP, é mudar um único arquivo; testar uma feature com um modelo falso é passar outro objeto que cumpra a porta.
- `main` concentra o Ce (10), como esperado de um ponto de composição.
- Duas folhas concretas permanecem na zona de dor pela fórmula (`schemas`, `config`), declaradas no ADR 0009.

## Evidência

- `grep -rn "adapters.gateway" app/helpdesk` só encontra `main.py`.
- `metrics/results/main.csv`: `adapters.gateway` com Ca = 1 (só `main`); features com Ce = 2 (`ports`, `schemas`).
- Suíte de caracterização inalterada entre `v1-coupled` e `v2-decoupled` (26/26).
