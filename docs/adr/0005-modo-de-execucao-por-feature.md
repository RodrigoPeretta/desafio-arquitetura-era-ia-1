# 0005. Decidir o modo de execução por feature: F1 e F4 síncronas, F2 em streaming, F3 assíncrona

- Status: aceita
- Data: 2026-12-06
- Nível: solução

## Contexto

Na v1, as quatro features respondiam de forma síncrona. Duas não cabem nisso:

- F3: o mês inteiro são 5.000 tickets em 34 lotes de 150 (cada lote cabe na janela de 8.000 tokens), cerca de 10 s por lote, um depois do outro. A borda corta com 504 aos 30 s sem bytes (`edge/nginx.conf`: `proxy_read_timeout 30s`), e a aplicação continuou trabalhando por 5,5 min depois do 504 (dor 1).
- F2: a sugestão tem cerca de 600 tokens de saída; a 40 tokens/s mais 800 ms até o primeiro token, o atendente via 15,96 s de tela parada (dor 2).

A árvore de decisão aplicada a cada feature: **alguém está esperando agora?** → se sim, **cabe no orçamento de latência?** → se não cabe, **é consumível aos poucos?** (streaming) ou é preciso liberar a conexão (assíncrono).

## Opções consideradas

1. Tudo síncrono (v1), aumentando timeouts: inviável, porque o timeout da borda não é nosso e vence.
2. Tudo assíncrono: resolve a borda, mas cobra estado, polling e peças a mais para features curtas que cabem no orçamento.
3. Um modo por feature, a partir das características do contrato.

## Decisão

Opção 3.

### F1 Classificar ticket: síncrono

- Características do contrato: roda na abertura do ticket, **com o cliente esperando a confirmação na tela**; saída curta, de valores fixos.
- Árvore: alguém está esperando agora? **Sim.** Cabe no orçamento de latência (3 s)? **Sim**: cerca de 11 tokens de saída, aproximadamente 1,1 s com large. Streaming não ajuda: um JSON de dois campos não é consumível aos poucos.
- Implementação: `POST /tickets/classification` → 200 com o resultado. Timeout explícito na aplicação (13 s) acima do pior caso da cadeia do gateway (timeout de 4 s no primário, 4 s no fallback, 3 s no mini) e abaixo do limite de 15 s; sem nenhum destino, 503 explícito.

### F2 Sugerir resposta: streaming (SSE)

- Características do contrato: **o atendente está olhando a tela e começa a ler e editar assim que o texto aparece**; saída longa.
- Árvore: alguém está esperando agora? **Sim.** Cabe no orçamento de latência? **Não**: cerca de 16 s para o texto inteiro, contra o primeiro trecho em até 1,5 s. É consumível aos poucos? **Sim**: texto corrido, que o atendente lê enquanto chega. Assíncrono seria errado aqui: o atendente teria de esperar o texto inteiro do mesmo jeito.
- Implementação: `POST /tickets/reply-suggestion` → `200`, `Content-Type: text/event-stream`, eventos `data: {"chunk": ...}`, terminando em `event: end`. O primeiro trecho é buscado **antes** de abrir o stream: se nenhum destino responder (o gateway já tentou o fallback), a resposta ainda pode ser um `503` JSON. Uma falha depois do primeiro trecho vira `event: error` com `{"ticket_id", "message": "A geração foi interrompida"}`, porque o status 200 já foi enviado. O header `X-Accel-Buffering: no` desliga o buffer do nginx da borda para essa resposta (a borda não pode ser alterada). O stream também resolve a borda: os trechos chegam a cada poucos milissegundos, nunca 30 s sem bytes.

### F3 Relatório de temas: assíncrono (Asynchronous Request-Reply)

- Características do contrato: **ninguém fica esperando olhando para ele**; quem pede é um painel interno no navegador, **que não expõe callback**; o mês inteiro são 5.000 tickets.
- Árvore: alguém está esperando agora? **Não.** Mesmo assim, cabe no orçamento? **Não**: 34 lotes passam de 30 s até em paralelo. É consumível aos poucos? Não: o resultado só faz sentido agregado. Sem callback (webhook impossível) → **Asynchronous Request-Reply com polling**.
- Implementação: `POST /reports/topics` → `202 Accepted` com `Location: /reports/topics/status/{id}` e `Retry-After: 5`, em cerca de 10 ms. `GET .../status/{id}` → `200 {"state": "pending" | "running", "progress": "1800/5000"}` ou `200 {"state": "failed", "reason": ...}`; quando a tarefa termina, `303 See Other` com `Location: /reports/topics/{id}`, que devolve o relatório no formato original. A tarefa roda numa thread da própria aplicação, com até 12 lotes em paralelo (cerca de 35 s para o mês, contra 5,5 min sequenciais). Se um lote falhar depois da cadeia inteira do gateway, a tarefa vai para `failed` na hora e os lotes que ainda não começaram são cancelados, sem gastar tokens. Toda chamada tem timeout (45 s na aplicação, acima do pior caso de 15 + 15 + 8 s da cadeia), então a tarefa nunca fica presa em `running`.
- Sem fila nem worker separados: o estado fica em memória (`adapters.report_jobs`, atrás da porta `ports.ReportJobs`). Sobreviver a reinício e deduplicar pedidos estão fora do escopo; trocar por uma fila ou banco é trocar o adapter.

### F4 Extrair dados do pedido: síncrono

- Características do contrato: alimenta uma **automação de troca e devolução sem revisão humana**; um campo errado gera uma troca errada.
- Árvore: alguém está esperando agora? **Sim**: a automação aguarda o resultado para seguir. Cabe no orçamento? **Sim**: saída curta (cerca de 1,1 s com large). Não é consumível aos poucos: a automação precisa dos campos completos.
- Implementação: igual à F1 (timeout de 13 s, 503 explícito), com a diferença de que não há modelo fraco na cadeia (ADR 0006).

## Consequências

- F2 e F3 mudaram de contrato depois da tag `v2-decoupled`: a suíte de caracterização na `main` consome os contratos novos e compara com os **mesmos** snapshots da v1 (o conteúdo não mudou, só a entrega).
- O assíncrono cobra estado em memória, polling do painel e uma thread pool a dimensionar; perde as tarefas se a aplicação reiniciar.
- O streaming mantém a conexão aberta por cerca de 16 s por sugestão; um proxy que acumule a resposta quebra a experiência (por isso o header para a borda).
- Nenhuma feature produz 504 da borda: as síncronas têm teto de 13 s, o stream envia bytes continuamente e o assíncrono responde na hora.

## Evidência

- `pytest tests/acceptance/test_flows.py`: F1 em até 3 s; F2 com o primeiro trecho em até 1,5 s e antes da metade do total; F3 aceita em até 1 s, `303`, `total_tickets == 5000` e 34 chamadas `topics` em `/admin/calls`.
- `curl -N` pela borda na F2: primeiro `data:` em cerca de 0,8 s; `event: end` em cerca de 16 s.
- `tests/acceptance/test_resilience.py::test_f2_com_primario_em_midstream_error_envia_evento_error` e `::test_f3_com_os_dois_providers_fora_chega_a_failed_em_ate_60s`.
