# 0004. Nomear capacidades lógicas por tarefa e mapear para modelos físicos só no gateway

- Status: aceita
- Data: 2026-12-06
- Nível: solução

## Contexto

Na v1, o nome do modelo físico estava no código (`config.CLASSIFICATION_MODEL = "gpt-fake-large"` etc.). Trocar a F1 para `gpt-fake-mini` exigiu alterar `app/`, reconstruir a imagem (24 s) e recriar o container; um `docker compose restart app` sem rebuild continuou usando o modelo antigo (diagnóstico da v1, dor 4). As quatro features têm requisitos diferentes de qualidade e latência: a extração não tolera o mini, a classificação tolera (ADR 0006).

## Opções consideradas

1. Um nome lógico por "tamanho" (ex.: `large`, `small`), compartilhado entre features.
2. Um nome lógico por provider (ex.: `openai-default`).
3. Um nome lógico por capacidade de negócio (a tarefa que a feature precisa), com o mapeamento para o modelo físico só no gateway.

## Decisão

Opção 3. Os nomes que a aplicação conhece são quatro, um por feature: `ticket-classification` (F1), `reply-suggestion` (F2), `topics-report` (F3) e `order-extraction` (F4). Cada um aponta para um modelo large em `gateway/config.yaml`. Os grupos `*-fallback` (o large equivalente no outro provider) e `*-weak` (o mini, quando a política permite) são internos ao gateway e só entram pela cadeia de fallback. Com um nome por capacidade, é possível trocar o modelo de uma feature sem afetar as outras (por exemplo, pôr a F1 num mini sem arriscar a F4). Os preços de cada modelo físico ficam no `model_info` de cada destino, com os valores da tabela do `provider-fake/README.md`, para o orçamento funcionar.

| Capacidade | Feature | Primário | Fallback técnico | Modelo fraco |
|---|---|---|---|---|
| `ticket-classification` | F1 | `openai/gpt-fake-large` | `anthropic/claude-fake-large` | `openai/gpt-fake-mini` |
| `reply-suggestion` | F2 | `anthropic/claude-fake-large` | `openai/gpt-fake-large` | `anthropic/claude-fake-mini` |
| `topics-report` | F3 | `anthropic/claude-fake-large` | `openai/gpt-fake-large` | `anthropic/claude-fake-mini` |
| `order-extraction` | F4 | `openai/gpt-fake-large` | `anthropic/claude-fake-large` | nenhum |

Os primários repetem os providers da v1, para a suíte de caracterização (que fixa as saídas dos large) passar sem alteração.

## Consequências

- Trocar o modelo de uma capacidade é alterar uma entrada do `gateway/config.yaml` e reiniciar só o gateway (cerca de 27 s até ficar saudável); a aplicação não é reconstruída nem reiniciada.
- Durante o reinício do gateway, as chamadas falham rápido e as features respondem com o comportamento de indisponibilidade (503 ou `failed`).
- Os nomes lógicos viram um contrato entre a aplicação e a plataforma: renomear um exige mudar os dois lados.

## Evidência

- `grep -rE "gpt-fake|claude-fake" app/` não retorna nada; `app/helpdesk/config.py` só tem os quatro nomes lógicos.
- [docs/evidencias/main/troca-de-modelo.txt](../evidencias/main/troca-de-modelo.txt): `ticket-classification` trocado de `*openai-large` para `*anthropic-large`; depois de `docker compose restart gateway`, a próxima F1 aparece em `/admin/calls` como `anthropic claude-fake-large`, e o `StartedAt` do container `app` não muda.
