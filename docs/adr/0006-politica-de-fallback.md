# 0006. Fallback técnico para o large do outro provider em toda capacidade; modelo fraco só onde uma resposta pior ainda serve

- Status: aceita
- Data: 2026-12-06
- Nível: solução

## Contexto

Com um provider fora do ar, metade do helpdesk parava (dor 3). O ADR 0001 exige um destino equivalente em outro provider para toda capacidade. Os dois large são equivalentes (mesma saída para a mesma entrada), mas os mini são piores em pelo menos uma tarefa. A pergunta do fallback com modelo fraco não é "o gateway consegue?", e sim: **uma resposta pior é melhor que nenhuma resposta, para quem consome esta feature?** A evidência foi medida chamando cada tarefa nos dois tamanhos ([comparação](../evidencias/comparacao-large-mini.md)):

| Tarefa | Mini × large |
|---|---|
| `classify` | 0 divergências em 200 tickets (nos dois providers) |
| `extract` | **60 divergências em 200 (30%)**, trocando o número do pedido pelo da nota fiscal (TK-00002: `#530720` no lugar de `#605065`) e perdendo o produto |
| `topics` | 0 divergências nos 34 lotes do mês |
| `suggest` | Texto coerente, com 44% do tamanho do large |

## Opções consideradas

1. Sem fallback (v1).
2. Fallback técnico e modelo fraco em todas as capacidades.
3. Fallback técnico em todas; modelo fraco decidido feature por feature, pela evidência e pelo consumidor.

## Decisão

Opção 3. A cadeia de cada capacidade fica no `router_settings.fallbacks` do gateway: **primário → large do outro provider → (se permitido) mini**.

### F1 Classificar ticket: aceita o mini

- Consumidor: o cliente, que espera a confirmação na abertura do ticket.
- Evidência: o mini classificou igual ao large em 200 de 200 tickets. Uma classificação também é revisada pelo atendente ao longo do atendimento. Sem modelo, o cliente fica sem confirmação.
- Sem large disponível: **200** com a classificação do `gpt-fake-mini`.

### F2 Sugerir resposta: aceita o mini

- Consumidor: o atendente, que **lê e edita** a sugestão antes de enviar.
- Evidência: o texto do mini é coerente, mas com menos da metade do tamanho (44%). Uma sugestão mais curta, revisada por um humano, ainda acelera o atendimento; nenhuma sugestão deixa o atendente escrevendo do zero.
- Sem large disponível: **200** em streaming, com a sugestão do `claude-fake-mini`.

### F3 Relatório de temas: aceita o mini

- Consumidor: um painel interno, sem decisão automática sobre o resultado.
- Evidência: 0 divergências nos 34 lotes do mês: o relatório sai igual.
- Sem large disponível: a tarefa termina em **`done`** (`303` para o resultado), com o relatório gerado pelo `claude-fake-mini`. Se nem o mini responder: `failed` com motivo.

### F4 Extrair dados do pedido: NÃO aceita o mini (falha explícita)

- Consumidor: uma **automação de troca e devolução sem revisão humana**: um campo errado gera uma troca errada, que custa frete, estoque e cliente.
- Evidência: 30% de erro com o mini, e o erro típico é exatamente o pior (outro número de 6 dígitos no lugar do pedido), o que passa pela validação de formato `#NNNNNN`. Uma resposta errada é pior que nenhuma: sem dado, o ticket segue para tratamento humano.
- Sem large disponível: **503** `{"detail": "Extração indisponível: nenhum modelo confiável respondeu; nenhum dado foi gerado para a automação"}`. O mini nunca é chamado.

### Tentativas por destino

| Destino | Máximo de tentativas | Quando |
|---|---|---|
| Primário | 2 (1 + 1 retry) | `500`, `503` e `429` (com backoff; no `429`, respeitando o `Retry-After`) |
| Primário | 1 | timeout: não é repetido, o orçamento de latência vai para o próximo destino |
| Fallback técnico | idem (2, ou 1 em timeout) | |
| Modelo fraco (F1, F2, F3) | idem (2, ou 1 em timeout) | |

## Consequências

- Uma queda de provider (ou de um modelo large) não para nenhuma feature; só a perda dos dois large para a F4, de propósito.
- Com o primário caído, cada requisição paga as tentativas no primário antes do fallback (cerca de 2 s a mais com `error_500`: retry depois de cerca de 0,55 s e fallback depois de mais 1,6 s; com `error_429`, o retry respeita o `Retry-After: 2`; com timeout, 4 s), porque circuit breaker está fora do escopo e o cooldown do LiteLLM foi desligado (ADR 0011).
- Respostas do mini custam menos, mas a qualidade da sugestão cai; quem decide revisar esta política é o produto, não a infraestrutura.

## Evidência

Medido em `/admin/calls`, chamando o gateway (e as features pela borda):

- Primário da F1 em `error_500`: `gpt-fake-large:500, gpt-fake-large:500, claude-fake-large:200` (3,9 s).
- Os dois large em `error_500`, F1: `gpt-fake-large:500 ×2, claude-fake-large:500 ×2, gpt-fake-mini:200`.
- Os dois large em `error_500`, F4: `gpt-fake-large:500 ×2, claude-fake-large:500 ×2` e 503; nenhum mini.
- Primário da F1 em `timeout`: `gpt-fake-large` (1 tentativa) e `claude-fake-large:200` em 5,2 s.
- `pytest tests/acceptance/test_resilience.py`: os quatro casos da classe `TestSemNenhumLarge` e os de fallback técnico.
