# 0003. Usar o LiteLLM Proxy como AI Gateway, entre a aplicação e os providers

- Status: aceita
- Data: 2026-12-06
- Nível: solução

## Contexto

Na v1, a aplicação dependia de detalhes concretos e voláteis de cada provider: SDK, formato de API (Chat Completions e Messages), nome do modelo, base URL e credencial (`llm.py`, `config.py`). Na métrica, `config` (D = 1,00) e `llm` (D = 0,80) estavam na zona de dor: os componentes mais estáveis eram exatamente os que guardavam o que mais muda. O requisito 5 pede capacidades lógicas, credenciais fora da aplicação, troca de modelo por configuração, orçamento, limite de requisições, timeout, retry e fallback, num serviço self-hosted.

## Opções consideradas

1. Biblioteca de abstração dentro da aplicação (ex.: LiteLLM SDK): resolve o formato, mas credenciais, orçamento e troca de modelo continuam no deploy da aplicação.
2. Gateway próprio (um proxy FastAPI escrito por nós): controle total, mas reimplementa virtual keys, orçamento, rate limit, retry e fallback, que são commodity.
3. LiteLLM Proxy self-hosted (visto no curso; o README do `provider-fake` traz o trecho de configuração testado com a imagem `v1.102.1`).
4. Outro gateway open source (ex.: Portkey OSS, Kong AI Gateway): as mesmas capacidades, com mais peças e sem o caminho já testado contra o simulador.

## Decisão

Opção 3: serviço `gateway` no compose, imagem `ghcr.io/berriai/litellm:v1.102.1` fixada, configuração versionada em `gateway/`. **Posição**: entre a aplicação e os providers; a aplicação fala com ele no formato OpenAI (`/v1/chat/completions`) e ele traduz para o formato nativo de cada destino (inclusive Messages da Anthropic). A borda (`edge`) e o contrato HTTP do helpdesk não mudam.

Onde mora cada mecanismo:

| Mecanismo | Onde | Por quê |
|---|---|---|
| Capacidades lógicas, modelo físico, credenciais | gateway | Inversão de dependência: a app pede a capacidade, a infraestrutura escolhe o modelo |
| Orçamento e limite de requisições | gateway | Recusa antes do provider, por chave |
| Retry com backoff e fallback | gateway | Um lugar só (ADR 0011) |
| Timeout por destino | gateway | Libera o orçamento de latência para o próximo destino |
| Timeout total da espera | aplicação | Garante o limite do contrato mesmo se o gateway travar (ADR 0011) |
| Erro de stream para o cliente, tarefa assíncrona | aplicação | Faz parte do contrato HTTP do helpdesk (ADR 0005) |

## Consequências

- A aplicação não conhece provider, modelo físico nem credencial de provider (ADR 0004).
- O LiteLLM exige Postgres para chaves virtuais e orçamento: um serviço a mais (ADR 0007).
- A imagem não tem `curl`; o healthcheck e a criação das chaves usam o Python da própria imagem.
- Limitação encontrada e contornada: chaves virtuais não podem ser declaradas no `config.yaml`; elas são criadas no boot por `gateway/bootstrap_keys.py` (idempotente), sem passo manual (ADR 0008).
- O gateway vira ponto único de passagem: se ele cair, todas as features ficam indisponíveis (respondem 503 ou `failed`, sem ficar penduradas, pelo timeout da aplicação).

## Evidência

- `compose.yaml`: serviço `gateway` com `gateway/` montado; `app` depende de `gateway: service_healthy`.
- `app/helpdesk/adapters/gateway.py`: `OpenAI(base_url=f"{config.GATEWAY_URL}/v1", api_key=config.GATEWAY_KEY, max_retries=0)`.
- `/admin/calls` com a F2: a chamada chega ao provider `anthropic` no formato Messages, embora a aplicação envie Chat Completions.
