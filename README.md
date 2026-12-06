# Helpdesk com IA: da integração frágil à arquitetura resiliente

Entrega do desafio "Da integração frágil à arquitetura resiliente: IA em produção num helpdesk"
(enunciado no [repositório base](https://github.com/devfullcycle/desafio-arquitetura-era-ia-1)).

| Marco | O que contém | Resultado verificado |
|---|---|---|
| tag `v1-coupled` | `app/` idêntico ao repositório base + suíte de caracterização | 26/26 testes; as 4 dores reproduzidas |
| tag `v2-decoupled` | `app/` refatorado atrás de portas, chamando os modelos só pelo AI Gateway | 26/26 com a suíte idêntica; `llm` (D = 0,80) removido |
| `main` | Resiliência e governança no gateway; F2 em streaming, F3 assíncrona | 26/26 caracterização + 19/19 aceitação; nenhum 504 |

## Visão geral

A aplicação do helpdesk (FastAPI) deixou de conhecer providers: ela pede **capacidades lógicas**
(`ticket-classification`, `reply-suggestion`, `topics-report`, `order-extraction`) a um **AI Gateway
self-hosted (LiteLLM Proxy)**, usando uma chave virtual do próprio gateway. O gateway guarda as credenciais
da OpenAI e da Anthropic, mapeia cada capacidade para um modelo físico, aplica timeout por destino, retry
limitado com backoff, fallback e governança (orçamento e limite de requisições por chave, com recusa antes
do provider). Dentro da aplicação, as features dependem de portas (`typing.Protocol`), e um único componente
(`adapters.gateway`) fala com o gateway. Cada feature usa o modo de execução que o seu contrato pede:
F1 e F4 síncronas com timeout explícito, F2 em streaming SSE e F3 assíncrona (`202` → status → `303`).

**Quando um provider cai**, o gateway tenta o primário no máximo 2 vezes (1 vez se for timeout) e desvia
para o modelo large equivalente do outro provider: as quatro features continuam respondendo, e o
`/admin/calls` mostra as tentativas no primário seguidas do sucesso no outro provider. Se os **dois modelos
large** caírem, F1, F2 e F3 respondem com o modelo mini (a evidência mostrou que ele serve para elas), e a F4
falha explicitamente com 503, porque alimenta uma automação de trocas sem revisão humana e o mini erra o
número do pedido em 30% dos casos. Nenhuma requisição fica pendurada nem termina em 504 da borda.

## Diagnóstico da v1

Executado contra a tag `v1-coupled` (app recebido), pela borda (`localhost:8000`), com o provider simulado.
Logs completos em [docs/evidencias/v1/](docs/evidencias/v1/). O corpo da F1 usado nos comandos é
`{"ticket_id": "TK-00042", "text": "Meu pedido #481516 não chegou e já passou do prazo, urgente"}`.

### Dor 1: o relatório do mês não chega

```bash
curl -s -o /dev/null -w "status=%{http_code} tempo=%{time_total}s\n" -X POST localhost:8000/reports/topics \
  -H "Content-Type: application/json" -d '{"start": "2026-08-01", "end": "2026-08-31"}'
curl -s "localhost:8090/admin/calls?last=100"   # repetido a cada 30 s
```

- Observado: `status=504 tempo=30.03s` (página de erro do nginx). Depois do 504, a aplicação **continuou
  trabalhando por 5,5 minutos**: `/admin/calls` foi de 4 para 34 chamadas `claude-fake-large / topics / 200`
  (cerca de 1 a cada 10 s), num total de 222.114 tokens de entrada e 12.162 de saída, **cerca de US$ 0,85
  pagos por um relatório que ninguém recebeu** ([log](docs/evidencias/v1/dor1-admin-calls-apos-504.txt)).
- Causa: `app/helpdesk/report.py`, o laço `for first in range(0, len(selected), config.TICKETS_PER_CALL)`
  chama `llm.call_anthropic` de forma síncrona, 34 lotes um depois do outro (cerca de 10 s cada), dentro da
  requisição HTTP. A borda (`edge/nginx.conf`, `proxy_read_timeout 30s`) desiste aos 30 s sem bytes, mas
  desistir não é cancelar: o handler continua até o fim.

### Dor 2: a sugestão deixa o atendente esperando sem ver nada

```bash
curl -s -o /dev/null -D - -w "status=%{http_code} primeiro_byte=%{time_starttransfer}s total=%{time_total}s\n" \
  -X POST localhost:8000/tickets/reply-suggestion -H "Content-Type: application/json" --data-binary @ticket.json
```

- Observado: `Content-Type: application/json`, `status=200 primeiro_byte=15.96s total=15.96s`: o primeiro
  byte só chega junto com o texto inteiro. `/admin/calls`: `anthropic claude-fake-large suggest stream=False
  200 dur_ms=15951` ([log](docs/evidencias/v1/dor2.txt)).
- Causa: `app/helpdesk/suggestion.py` chama `llm.call_anthropic`, que usa `anthropic_client.messages.create`
  sem streaming (`app/helpdesk/llm.py`), e a rota devolve um JSON síncrono (`main.py`, `suggest_reply`).
  São cerca de 600 tokens a 40 tokens/s, mais 800 ms até o primeiro token.

### Dor 3: com um provider fora do ar ou travado, parte do helpdesk para

```bash
curl -s -X POST localhost:8090/admin/failures -H "Content-Type: application/json" -d '{"provider": "anthropic", "mode": "error_500"}'
# F2, F1 e F4 pela borda
curl -s -X POST localhost:8090/admin/failures -H "Content-Type: application/json" -d '{"provider": "anthropic", "mode": "timeout"}'
# F2 e, ao mesmo tempo, F1
```

- Observado com `error_500` ([log](docs/evidencias/v1/dor3.txt)): F2 → `500 Internal Server Error` em 1,3 s,
  depois de **3 tentativas** em `/admin/calls` (`claude-fake-large 500` ×3); F1 e F4, que usam a OpenAI,
  seguem com 200. Com `timeout`: F2 fica pendurada e termina em **504 da borda aos 30,03 s**, enquanto a F1
  responde 200 em 1,08 s. Com a OpenAI em `timeout`, é a F1 que termina em 504 aos 30,03 s.
- Causa: `app/helpdesk/llm.py` cria um cliente de SDK por provider sem `timeout` nem `max_retries`: valem os
  padrões (`openai` 3.19.0 e `anthropic` 1.8.0: **timeout de 600 s e 2 retries**, conferidos no container).
  Não há fallback: cada feature está presa a um provider (`classification.py`/`extraction.py` →
  `call_openai`; `suggestion.py`/`report.py` → `call_anthropic`), e o erro do SDK vira um 500 sem tratamento.

### Dor 4: trocar o modelo de uma feature exige mudar código e reconstruir a aplicação

```bash
sed -i 's/CLASSIFICATION_MODEL = "gpt-fake-large"/CLASSIFICATION_MODEL = "gpt-fake-mini"/' app/helpdesk/config.py
docker compose restart app            # F1 -> /admin/calls ainda mostra gpt-fake-large
docker compose up -d --build --wait app   # F1 -> /admin/calls mostra gpt-fake-mini
git checkout -- app/ && docker compose up -d --build --wait app   # desfeito antes da tag
```

- Observado ([log](docs/evidencias/v1/dor4.txt)): depois do `restart` sem rebuild, a F1 continuou em
  `openai gpt-fake-large`, porque o código está dentro da imagem. Só depois do rebuild (24 s) e da recriação do
  container apareceu `openai gpt-fake-mini`. A alteração foi revertida antes da tag `v1-coupled`
  (`git diff baseline v1-coupled -- app/` vazio).
- Causa: `app/helpdesk/config.py` tem os nomes dos modelos físicos (`CLASSIFICATION_MODEL = "gpt-fake-large"`
  etc.) e as credenciais dos providers, e as features os leem diretamente.

## Como rodar

Pré-requisitos: Docker com Compose v2 e Python 3.12+ (para os testes e a métrica, fora dos containers).

```bash
# 1. Subida (provider-fake, gateway-db, gateway, app, edge)
cp .env.example .env
docker compose up -d --build --wait
curl -s localhost:8000/health        # {"status":"ok"}

# 2. Dependências dos testes e da métrica (pytest, httpx, matplotlib)
python -m venv .venv
. .venv/bin/activate                 # no Windows (Git Bash): . .venv/Scripts/activate
pip install -r requirements-dev.txt

# 3. Testes de caracterização (contra o compose, pela borda; cerca de 75 s)
pytest tests/characterization

# 4. Testes de aceitação da main (fluxos, resiliência e governança; cerca de 2,5 min)
pytest tests/acceptance

# 5. Métrica de acoplamento (grava metrics/results/<nome>.csv e .png)
python metrics/coupling.py app/helpdesk --name main
#    medir uma tag com o script da main:
git worktree add ../v1 v1-coupled && python metrics/coupling.py ../v1/app/helpdesk --name v1-coupled && git worktree remove ../v1
pytest metrics                       # testes do próprio script de métrica
```

- A suíte de caracterização é a mesma nas tags `v1-coupled` e `v2-decoupled`
  (`git diff v1-coupled v2-decoupled -- tests/characterization/` vazio). Para rodá-la numa tag, faça o checkout
  da tag, suba o compose daquela versão (`docker compose up -d --build --wait`) e rode `pytest tests/characterization`.
  Na `main`, os testes da F2 e da F3 consomem o contrato novo (streaming e assíncrono) e comparam com os
  **mesmos** snapshots da v1.
- Variáveis opcionais dos testes: `HELPDESK_URL` (padrão `http://localhost:8000`), `PROVIDER_URL`
  (`http://localhost:8090`) e `GATEWAY_URL` (`http://localhost:4000`).

Serviços do compose:

| Serviço | Porta no host | Papel |
|---|---|---|
| `edge` | 8000 | Borda (nginx, não alterado): a porta de entrada oficial |
| `app` | — | Aplicação FastAPI; recebe só `GATEWAY_URL` e `GATEWAY_KEY` |
| `gateway` | 4000 | LiteLLM Proxy `v1.102.1`; configuração em [gateway/](gateway/) ([ADR 0003](docs/adr/0003-litellm-proxy-como-ai-gateway.md)) |
| `gateway-db` | — | Postgres do gateway, para chaves virtuais e orçamento ([ADR 0007](docs/adr/0007-postgres-para-o-gateway.md)) |
| `provider-fake` | 8090 | Provider simulado (não alterado) |

O componente de `app/` que chama o gateway é **`adapters.gateway`**
([app/helpdesk/adapters/gateway.py](app/helpdesk/adapters/gateway.py)), importado só pelo ponto de composição
(`main.py`).

## Métrica

Script: [metrics/coupling.py](metrics/coupling.py), com a régua do requisito 3. Resultados:
[v1-coupled](metrics/results/v1-coupled.csv) ([gráfico](metrics/results/v1-coupled.png)),
[v2-decoupled](metrics/results/v2-decoupled.csv) ([gráfico](metrics/results/v2-decoupled.png)),
[main](metrics/results/main.csv) ([gráfico](metrics/results/main.png)).

| Componente | v1-coupled (Ca/Ce/I/A/D) | v2-decoupled | main |
|---|---|---|---|
| `config` | 6/0/0,00/0,00/**1,00** | 3/0/0,00/0,00/**1,00** | 3/0/0,00/0,00/**1,00** (exceção) |
| `schemas` | 5/0/0,00/0,00/**1,00** | 5/0/0,00/0,00/**1,00** | 7/0/0,00/0,00/**1,00** (exceção) |
| `llm` | 4/1/0,20/0,00/**0,80** | — (removido) | — |
| `tickets` → `adapters.tickets` | 1/1/0,50/0,00/0,50 | 1/1/0,50/0,00/0,50 | 1/1/0,50/0,00/0,50 |
| `ports` | — | 4/0/0,00/1,00/0,00 | 6/1/0,14/0,60/0,26 |
| `adapters.gateway` | — | 1/1/0,50/0,00/0,50 | 1/2/0,67/0,00/0,33 |
| `adapters.report_jobs` | — | — | 1/1/0,50/0,00/0,50 |
| `classification`, `extraction`, `suggestion` | 1/3/0,75/0,00/0,25 | 1/2/0,67/0,00/0,33 | 1/2/0,67/0,00/0,33 |
| `report` | 1/4/0,80/0,00/0,20 | 1/2/0,67/0,00/0,33 | 1/2/0,67/0,00/0,33 |
| `main` | 0/5/1,00/0,00/0,00 | 0/8/1,00/0,00/0,00 | 0/10/1,00/0,00/0,00 |

**Leitura dos três gráficos:**

- **v1-coupled**: três pontos na zona de dor. Os dois mais estáveis, `config` (Ca = 6) e `llm` (Ca = 4), são
  concretos e guardam justamente o que mais muda (provider, modelo físico, credencial). Todas as features dependem
  deles: trocar um modelo é mexer no centro do sistema.
- **v2-decoupled**: `llm` sai do gráfico. Em seu lugar entram `ports` (A = 1, D = 0, em cima da Main Sequence),
  a abstração da qual as features passam a depender, e `adapters.gateway`, concreto e instável, importado só por
  `main`. As features descem de Ce = 3–4 para Ce = 2 (`ports`, `schemas`). `config` cai de Ca = 6 para 3, mas
  continua em D = 1: o piloto mostrou que uma folha concreta fica com D = 1 qualquer que seja o Ca (Revisão 1 do
  [plano](docs/refactoring-plan.md)).
- **main**: entram `adapters.report_jobs` (a tarefa assíncrona da F3) e as exceções do contrato em `ports`. O A
  de `ports` cai para 0,60 (2 exceções concretas entre 5 classes) e o I sobe para 0,14 (a porta `ReportJobs` usa o
  tipo `ReportJob`), e ele continua perto da Main Sequence (D = 0,26). `adapters.gateway` passa a importar `ports`
  (as exceções que ele traduz) e fica em I = 0,67, D = 0,33.

**Exceções declaradas** ([ADR 0009](docs/adr/0009-leitura-da-metrica.md)), estáveis por natureza:

- `schemas`: tipos de valor do contrato HTTP (pydantic), sem comportamento; só mudam com o contrato.
- `config`: depois da refatoração, só endereço e chave do gateway (vindos do ambiente), nomes lógicos, timeouts e
  parâmetros do relatório; provider, modelo e credencial saíram para o gateway. Nenhuma feature o importa.

O componente que chama o gateway e os componentes das features **não** estão na zona de dor.

## Tabela de capacidades

Configuração em [gateway/config.yaml](gateway/config.yaml) ([ADR 0004](docs/adr/0004-capacidades-logicas-e-mapeamento.md),
[ADR 0006](docs/adr/0006-politica-de-fallback.md), [ADR 0011](docs/adr/0011-timeouts-e-retries-em-um-lugar-so.md)).

| Capacidade lógica | Feature | Modelo primário | Fallback técnico | Política com modelo fraco | Máx. tentativas por destino |
|---|---|---|---|---|---|
| `ticket-classification` | F1 | `openai/gpt-fake-large` | `anthropic/claude-fake-large` | **aceita** `openai/gpt-fake-mini` | primário 2 · fallback 2 · fraco 2 |
| `reply-suggestion` | F2 | `anthropic/claude-fake-large` | `openai/gpt-fake-large` | **aceita** `anthropic/claude-fake-mini` | primário 2 · fallback 2 · fraco 2 |
| `topics-report` | F3 | `anthropic/claude-fake-large` | `openai/gpt-fake-large` | **aceita** `anthropic/claude-fake-mini` | primário 2 · fallback 2 · fraco 2 |
| `order-extraction` | F4 | `openai/gpt-fake-large` | `anthropic/claude-fake-large` | **não aceita** (falha explícita) | primário 2 · fallback 2 · fraco — |

- "2" = 1 tentativa + 1 retry, com backoff (cerca de 0,5 s, depois cerca de 1,6 s), para `500`, `503` e `429`
  (no `429`, respeitando o `Retry-After`). **Timeout não é repetido**: 1 tentativa por destino, e o tempo vai para o
  próximo destino.
- O retry existe só no gateway; o cliente da aplicação usa `max_retries=0` (no piloto, retries no SDK e no gateway
  geraram 9 chamadas para uma requisição).
- Timeout por destino no gateway: 4 s (F1/F4 large), 3 s (F1 mini), 15 s (F3 large), 8 s (F3 mini); na F2, 3 s até o
  primeiro trecho (`stream_timeout`). Timeout total na aplicação: 13 s (F1/F4), 12 s entre trechos (F2), 45 s por
  lote (F3).

## Tabela de fallback

Quando **não há modelo large disponível** (os dois large em `error_500`, por exemplo):

| Feature | O que acontece | Resposta | Status |
|---|---|---|---|
| F1 Classificar | Responde com o mini (`gpt-fake-mini`), que classificou igual ao large em 200 de 200 tickets | `{"ticket_id", "category", "priority"}` | **200** |
| F2 Sugerir | Responde em streaming com o mini (`claude-fake-mini`): texto coerente, com cerca de 44% do tamanho | `data: {"chunk": ...}` … `event: end` | **200** (`text/event-stream`) |
| F3 Relatório | A tarefa conclui com o mini (`claude-fake-mini`), que deu o mesmo relatório nos 34 lotes do mês | status → `303` → relatório completo | **202**, depois **303** e **200** |
| F4 Extrair | **Falha explícita, sem chamar o mini** (30% de erro no número do pedido, numa automação sem revisão humana) | `{"detail": "Extração indisponível: nenhum modelo confiável respondeu; nenhum dado foi gerado para a automação"}` | **503** |

Se **nenhum destino** responder (inclusive o mini): F1 e F2 → **503** com `detail` (na F2, antes de abrir o
stream); F3 → a tarefa vai para `{"state": "failed", "reason": "Nenhum modelo disponível para gerar o relatório ..."}`
(medido: 6,5 s com os dois providers inteiros em `error_500`). Se a falha acontecer **no meio** do stream da F2,
o cliente recebe `event: error` com `{"ticket_id", "message": "A geração foi interrompida"}`.

Evidência da comparação large × mini: [docs/evidencias/comparacao-large-mini.md](docs/evidencias/comparacao-large-mini.md).

## Fluxos

Decisões e a pergunta da árvore de decisão de cada uma: [ADR 0005](docs/adr/0005-modo-de-execucao-por-feature.md).
Os comandos abaixo usam a borda; o corpo dos tickets vem de um arquivo para evitar problemas de acentuação no shell:

```bash
printf '%s' '{"ticket_id": "TK-00042", "text": "Meu pedido #481516 não chegou e já passou do prazo, urgente"}' > ticket.json
```

### F1 Classificar ticket: síncrono

Alguém está esperando agora? Sim (o cliente, na abertura do ticket). Cabe no orçamento de latência? Sim (cerca de 1,1 s).

```bash
curl -s -X POST localhost:8000/tickets/classification -H "Content-Type: application/json" --data-binary @ticket.json
# 200 {"ticket_id":"TK-00042","category":"delivery","priority":"high"}
```

### F2 Sugerir resposta: streaming (SSE)

Alguém está esperando? Sim (o atendente). Cabe no orçamento? Não (cerca de 16 s para o texto inteiro). É consumível aos poucos? Sim.

```bash
curl -N -X POST localhost:8000/tickets/reply-suggestion -H "Content-Type: application/json" --data-binary @ticket.json
# 200, Content-Type: text/event-stream
# data: {"chunk": "Olá!"}            <- em cerca de 0,8 s
# data: {"chunk": " Sin"}
# ...
# event: end
# data: {"ticket_id": "TK-00042"}    <- em cerca de 16 s
```

Erro no meio do stream (o status 200 já foi enviado): `event: error` /
`data: {"ticket_id": "TK-00042", "message": "A geração foi interrompida"}`. Para provocar:
`curl -s -X POST localhost:8090/admin/failures -H "Content-Type: application/json" -d '{"provider": "anthropic", "model": "claude-fake-large", "mode": "midstream_error"}'`.

### F3 Relatório de temas: assíncrono (Asynchronous Request-Reply)

Alguém está esperando? Não (painel interno, sem callback). Cabe no orçamento? Não (34 lotes). → `202` + polling.

```bash
curl -si -X POST localhost:8000/reports/topics -H "Content-Type: application/json" \
  -d '{"start": "2026-08-01", "end": "2026-08-31"}'
# 202 Accepted   Location: /reports/topics/status/<id>   Retry-After: 5
# {"id": "<id>", "state": "pending"}

curl -si localhost:8000/reports/topics/status/<id>
# 200 {"state":"running","progress":"1800/5000"}      (ou {"state":"failed","reason":"..."})
# 303 See Other   Location: /reports/topics/<id>      (quando termina, em cerca de 35 s)

curl -sL localhost:8000/reports/topics/status/<id>    # -L segue o 303 até o relatório
# 200 {"start":"2026-08-01","end":"2026-08-31","total_tickets":5000,"topics":[...]}
```

Campo adicional ao contrato sugerido: o corpo do `202` traz `{"id", "state"}`, por conveniência; a URL de status
está no header `Location`.

### F4 Extrair dados do pedido: síncrono

Alguém está esperando? Sim (a automação de trocas). Cabe no orçamento? Sim (cerca de 1,1 s).

```bash
curl -s -X POST localhost:8000/tickets/extraction -H "Content-Type: application/json" --data-binary @ticket.json
# 200 {"ticket_id":"TK-00042","order_number":"#481516","product":null}
```

## Troca de modelo

Arquivo: **[gateway/config.yaml](gateway/config.yaml)**. Cada capacidade é uma entrada em `model_list`; o modelo
físico vem de uma âncora YAML (`*openai-large`, `*openai-mini`, `*anthropic-large`, `*anthropic-mini`) e o preço,
da âncora correspondente (`*price-...`). Exemplo: passar a F1 (`ticket-classification`) da OpenAI para a Anthropic:

```yaml
  - model_name: ticket-classification
    litellm_params: {<<: *anthropic-large, timeout: 4}   # antes: *openai-large
    model_info: *price-anthropic-large                    # antes: *price-openai-large
```

Comando (reinicia só o gateway e espera ele ficar saudável; o `app` não é reconstruído nem reiniciado):

```bash
docker compose restart gateway && docker compose up -d --wait gateway
curl -s -X POST localhost:8000/tickets/classification -H "Content-Type: application/json" --data-binary @ticket.json
curl -s "localhost:8090/admin/calls?last=1"     # "provider": "anthropic", "model": "claude-fake-large"
```

Também vale escrever o modelo direto, sem âncora: `litellm_params: {<<: *openai-large, model: openai/gpt-fake-mini, timeout: 4}`
(a chave explícita sobrepõe a da âncora). Medido: o gateway fica saudável em cerca de 27 s, a próxima F1 aparece com o
novo modelo em `/admin/calls`, e o `StartedAt` do container `app` não muda
([evidência](docs/evidencias/main/troca-de-modelo.txt)). Durante esses segundos, as chamadas falham rápido
(503 ou `failed`), sem ficar penduradas.

## Roteiro de governança

As chaves são criadas no boot do gateway ([gateway/keys.json](gateway/keys.json), [ADR 0008](docs/adr/0008-governanca-de-chaves.md)).
O roteiro chama o gateway direto (porta 4000) com as duas chaves de demonstração, para não afetar a chave da aplicação.

```bash
curl -s -X POST localhost:8090/admin/reset

# Função auxiliar: uma chamada ao gateway com a chave e a capacidade dadas
ask() { curl -s -w "\nHTTP %{http_code}\n" localhost:4000/v1/chat/completions \
  -H "Authorization: Bearer $1" -H "Content-Type: application/json" \
  -d "{\"model\": \"$2\", \"max_tokens\": 2000, \"messages\": [{\"role\": \"user\", \"content\": \"TASK: $3\nMeu pedido nao chegou\"}]}"; }
calls() { curl -s "localhost:8090/admin/calls?last=100" | python3 -c "import json,sys; print('chamadas no provider:', len(json.load(sys.stdin)))"; }

# 1) Recusa por ORÇAMENTO: chave helpdesk-lab, max_budget US$ 0,005
ask sk-helpdesk-lab-0001 reply-suggestion suggest       # HTTP 200 (custa ~US$ 0,009 e estoura o orçamento)
calls                                                   # chamadas no provider: 1
ask sk-helpdesk-lab-0001 ticket-classification classify # HTTP 429 {"error": {"message": "Budget has been exceeded! ...", "type": "budget_exceeded", ...}}
calls                                                   # chamadas no provider: 1  (a recusada não chegou ao provider)

# 2) Recusa por LIMITE DE REQUISIÇÕES: chave helpdesk-integracao, rpm_limit 2
ask sk-helpdesk-integracao-0001 ticket-classification classify   # HTTP 200
ask sk-helpdesk-integracao-0001 ticket-classification classify   # HTTP 200
calls                                                            # chamadas no provider: 3
ask sk-helpdesk-integracao-0001 ticket-classification classify   # HTTP 429 {"error": {"message": "Rate limit exceeded ... Limit type: requests ..."}}
calls                                                            # chamadas no provider: 3  (a recusada não chegou ao provider)
```

- O gasto fica no banco do gateway: depois da primeira execução, a chave `helpdesk-lab` já começa recusada
  (`docker compose down -v` zera). O limite de requisições é por minuto: para repetir o passo 2, espere 1 minuto.
- O mesmo roteiro está automatizado em `pytest tests/acceptance/test_governance.py`.
- A chave da aplicação (`helpdesk-app`) tem o teto corporativo de US$ 50 a cada 30 dias ([ADR 0002](docs/adr/0002-teto-mensal-de-gasto-com-ia.md)).

## Mapa de decisões

| ADR | Nível | Resumo |
|---|---|---|
| [0001](docs/adr/0001-aceitar-dois-providers-so-atras-do-gateway.md) | corporativa | Providers de IA só atrás do gateway da empresa, com no mínimo dois providers por capacidade; nenhuma aplicação guarda credencial de provider |
| [0002](docs/adr/0002-teto-mensal-de-gasto-com-ia.md) | corporativa | Teto de US$ 50 a cada 30 dias para o helpdesk, aplicado por orçamento na chave do gateway |
| [0003](docs/adr/0003-litellm-proxy-como-ai-gateway.md) | solução | LiteLLM Proxy self-hosted entre a aplicação e os providers; onde mora cada mecanismo |
| [0004](docs/adr/0004-capacidades-logicas-e-mapeamento.md) | solução | Uma capacidade lógica por tarefa; modelo físico e preço só no gateway; troca por configuração |
| [0005](docs/adr/0005-modo-de-execucao-por-feature.md) | solução | F1/F4 síncronas com timeout, F2 em streaming SSE, F3 assíncrona (202/303), pela árvore de decisão |
| [0006](docs/adr/0006-politica-de-fallback.md) | solução | Fallback técnico para o large do outro provider em todas; mini só em F1/F2/F3; F4 falha com 503 |
| [0007](docs/adr/0007-postgres-para-o-gateway.md) | software | Postgres dedicado ao gateway (`gateway-db`), exigido para chaves virtuais e orçamento |
| [0008](docs/adr/0008-governanca-de-chaves.md) | solução | Uma chave por consumidor: app (teto mensal), lab (orçamento mínimo), integração (rpm 2) |
| [0009](docs/adr/0009-leitura-da-metrica.md) | software | Régua fixa da Main Sequence; `schemas` e `config` declarados estáveis por natureza |
| [0010](docs/adr/0010-ports-and-adapters-na-aplicacao.md) | software | Portas (`Protocol`) e adapters; só `adapters.gateway` chama o gateway, montado em `main` |
| [0011](docs/adr/0011-timeouts-e-retries-em-um-lugar-so.md) | software | Retry e fallback só no gateway; timeout por destino no gateway e total na aplicação |

Plano de refatoração, piloto, revisões e handoff para o agente: [docs/refactoring-plan.md](docs/refactoring-plan.md).
