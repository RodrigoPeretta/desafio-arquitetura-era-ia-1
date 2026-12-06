# 0008. Separar chaves por consumidor, com orçamento e limite de requisições aplicados no gateway

- Status: aceita
- Data: 2026-12-06
- Nível: solução

## Contexto

Na v1, a aplicação usava as chaves dos providers diretamente, sem orçamento nem limite: o relatório abandonado pela borda gastou cerca de US$ 0,85 sem ninguém receber nada (dor 1). O requisito 5 pede pelo menos uma chave com orçamento e uma com limite de requisições, e que a requisição fora do limite seja recusada **antes** de chegar ao provider. O teto de gasto do helpdesk é uma decisão corporativa (ADR 0002).

## Opções consideradas

1. Uma única chave para tudo, com orçamento e limite: o roteiro de demonstração derrubaria a própria aplicação.
2. Uma chave por consumidor, cada uma com a regra que faz sentido para ele.

## Decisão

Opção 2. Três chaves virtuais, declaradas em `gateway/keys.json` e criadas no boot (idempotente) por `gateway/bootstrap_keys.py`, com o valor de cada chave vindo do `.env`:

| Chave (alias) | Valor (`.env`) | Consumidor | Regra |
|---|---|---|---|
| `helpdesk-app` | `HELPDESK_GATEWAY_KEY` | a aplicação | orçamento de US$ 50 a cada 30 dias (ADR 0002); só as 4 capacidades |
| `helpdesk-lab` | `LAB_GATEWAY_KEY` | experimentos do time | orçamento de US$ 0,005 a cada 30 dias (uma sugestão com large custa cerca de US$ 0,009: a primeira passa, as seguintes são recusadas) |
| `helpdesk-integracao` | `INTEGRATION_GATEWAY_KEY` | integrações externas | `rpm_limit: 2` (a 3ª requisição no mesmo minuto é recusada) |

A master key (`LITELLM_MASTER_KEY`) só administra o gateway e não é entregue à aplicação.

## Consequências

- A recusa acontece no gateway, antes do provider: 429 com `"type": "budget_exceeded"` (orçamento) ou "Rate limit exceeded ... Limit type: requests" (limite de requisições).
- O orçamento depende dos preços declarados por modelo no gateway (ADR 0004).
- Com a chave da aplicação estourada, as features respondem com o comportamento de indisponibilidade (503 ou `failed`), sem 504.
- O gasto de uma requisição é contabilizado depois da resposta: a requisição que estoura o orçamento passa; as seguintes são recusadas.

## Evidência

Roteiro de governança do README, medido em 2026-12-06:

- `helpdesk-lab`: 1ª requisição 200 (gasto US$ 0,0092); 2ª e 3ª **429 `budget_exceeded`**; `/admin/calls` continuou com 1 chamada.
- `helpdesk-integracao`: 1ª e 2ª 200; 3ª e 4ª **429 rate limit**; `/admin/calls` continuou com 2 chamadas.
- `pytest tests/acceptance/test_governance.py`.
