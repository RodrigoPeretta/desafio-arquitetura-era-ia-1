# 0011. Pôr retry e fallback só no gateway, e timeout em duas camadas (por destino no gateway, total na aplicação)

- Status: aceita
- Data: 2026-12-06
- Nível: software

## Contexto

Na v1, nenhuma chamada tinha timeout ou retry configurados: valiam os padrões dos SDKs (`openai` 3.19.0 e `anthropic` 1.8.0: **timeout de 600 s e 2 retries**, conferidos no container), contra os 30 s de paciência da borda. Com o provider travado, a F1 e a F2 ficavam penduradas até o 504. No piloto, com o gateway na frente e os padrões mantidos, uma única F1 com o provider em `error_500` gerou **9 chamadas** ao provider e um 500 em 14,7 s: os 2 retries do SDK da aplicação multiplicaram os 2 retries padrão do gateway (3 × 3).

## Opções consideradas

1. Retry na aplicação e no gateway (padrões): as tentativas se multiplicam e o número máximo deixa de ser declarável.
2. Retry e timeout só na aplicação: o gateway perde o fallback entre providers, que depende de saber quando um destino falhou.
3. Retry, backoff, fallback e timeout por destino só no gateway; na aplicação, `max_retries=0` e um timeout total por capacidade, como teto do contrato.

## Decisão

Opção 3.

- **Gateway** (`gateway/config.yaml`): `num_retries: 1` com `retry_policy` (1 retry para `500`, `503` e `429`; **0 para timeout**, que não é repetido, porque o tempo vai para o próximo destino); timeout por destino de 4 s (F1/F4 large), 3 s (F1 mini), 15 s (F3 large), 8 s (F3 mini), e `stream_timeout: 3` até o primeiro trecho na F2; `disable_cooldowns: true`, para que o número de tentativas seja o mesmo em toda requisição.
- **Aplicação** (`config.py`): `max_retries=0` e timeout total por capacidade, acima do pior caso da cadeia do gateway e abaixo do limite do contrato: F1/F4 13 s (pior caso 4 + 4 + 3 = 11 s; limite 15 s); F2 12 s entre trechos; F3 45 s por lote (pior caso 15 + 15 + 8 = 38 s; a tarefa chega a `failed` antes de 60 s).

## Consequências

- O máximo de tentativas por destino é declarável e verificável: 2 para falha transitória, 1 para timeout.
- Sem cooldown, um primário caído é tentado em toda requisição (circuit breaker está fora do escopo).
- Se o gateway travar, a aplicação ainda responde dentro do contrato pelo seu próprio timeout.

## Evidência

- Antes: 9 chamadas e 14,7 s ([plano, seção 2](../refactoring-plan.md)). Depois, com o primário da F1 em `error_500`: `gpt-fake-large:500, gpt-fake-large:500, claude-fake-large:200`, em 3,9 s.
- Primário da F1 em `timeout`: 1 tentativa no primário, sucesso no fallback em 5,2 s (`test_f1_com_primario_em_timeout_responde_em_ate_15s`).
