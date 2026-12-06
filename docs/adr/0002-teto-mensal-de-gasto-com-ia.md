# 0002. Limitar o gasto mensal do helpdesk com IA a US$ 50

- Status: aceita
- Data: 2026-12-06
- Nível: corporativa

## Contexto

Na v1 não havia nenhum limite de gasto. O diagnóstico mostrou o tamanho do risco: um único pedido do relatório mensal, abandonado pela borda com 504 em 30 s, continuou consumindo o provider por 5,5 minutos (34 chamadas, 234 mil tokens, cerca de US$ 0,85) para um resultado que ninguém recebeu. Um laço, um cliente insistente ou um bug repetindo pedidos multiplica isso sem que ninguém perceba até a fatura. O teto de gasto é uma decisão de negócio (quanto a empresa aceita pagar por esse benefício), não técnica.

## Opções consideradas

1. Sem limite; acompanhar a fatura mensal do provider.
2. Limite no painel de cada provider.
3. Orçamento por chave no gateway, aplicado antes de a requisição chegar ao provider.

## Decisão

Opção 3, com teto de **US$ 50 a cada 30 dias** para a chave da aplicação (`helpdesk-app`). A conta de ordem de grandeza, com os preços do provider simulado: o relatório do mês custa cerca de US$ 0,85; uma sugestão com large, cerca de US$ 0,01; uma classificação ou extração, menos de US$ 0,001. O teto cobre dezenas de relatórios e milhares de atendimentos por mês, e corta um consumo descontrolado. O limite por provider (opção 2) não enxerga o total, porque o tráfego se divide entre dois providers (ADR 0001).

## Consequências

- Ao estourar, o gateway recusa as chamadas (429 `budget_exceeded`) e as features respondem com o comportamento de indisponibilidade declarado (503 nas síncronas, `failed` no relatório).
- O custo só é contabilizado porque os preços dos modelos estão declarados no gateway (ADR 0004); sem isso, o LiteLLM calcularia custo zero.
- Revisar o teto passa a ser uma decisão periódica de negócio, aplicada em `gateway/keys.json`.

## Evidência

- `gateway/keys.json`: chave `helpdesk-app` com `"max_budget": 50.0` e `"budget_duration": "30d"`.
- `curl -s "localhost:4000/key/info?key=sk-helpdesk-app-0001" -H "Authorization: Bearer sk-litellm-master-0001"` mostra `max_budget` e o `spend` acumulado.
- O mecanismo de recusa é o mesmo demonstrado no roteiro de governança do README (ADR 0008).
