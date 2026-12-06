# Plano de refatoração: da v1-coupled à v2-decoupled

Este documento é vivo: a seção 1 é o **plano original**, escrito antes de qualquer mudança em `app/`.
As seções seguintes registram o piloto, as revisões do plano e o handoff para o agente de IA.
Nada da seção 1 foi reescrito depois; o que mudou está nas revisões, com o motivo.

## 1. Plano original (antes do piloto)

### 1.1 Ponto de partida medido

Medição da `v1-coupled` com `metrics/coupling.py` ([CSV](../metrics/results/v1-coupled.csv), [gráfico](../metrics/results/v1-coupled.png)):

| Componente | Ca | Ce | I | A | D | Leitura |
|---|---|---|---|---|---|---|
| `config` | 6 | 0 | 0,00 | 0,00 | **1,00** | Zona de dor. Concentra o que é volátil (provider, modelo físico, credencial, base URL) e todos dependem dele |
| `schemas` | 5 | 0 | 0,00 | 0,00 | **1,00** | Zona de dor pela fórmula; são tipos de valor do contrato HTTP |
| `llm` | 4 | 1 | 0,20 | 0,00 | **0,80** | Zona de dor. Cliente concreto de dois SDKs; toda feature depende dele e da escolha de provider |
| `tickets` | 1 | 1 | 0,50 | 0,00 | 0,50 | Na borda da zona; leitura concreta de arquivo chamada direto pela feature |
| `classification`, `extraction`, `suggestion` | 1 | 3 | 0,75 | 0,00 | 0,25 | Escolhem o provider (`call_openai`/`call_anthropic`) e o modelo físico (`config.*_MODEL`) |
| `report` | 1 | 4 | 0,80 | 0,00 | 0,20 | Idem, mais a leitura direta de `tickets` |
| `main` | 0 | 5 | 1,00 | 0,00 | 0,00 | Ponto de composição |

A dor arquitetural do cenário aparece nos números: os dois componentes mais estáveis (`config`, `llm`)
são concretos e são exatamente onde moram os detalhes que mais mudam (modelo, provider, chave).

### 1.2 Arquitetura-alvo

```
features (classification, suggestion, extraction, report)
      │ dependem de
      ▼
ports  (Protocol: capacidade de linguagem; fonte de tickets)      ◄── abstrato e estável
      ▲ implementado por
adapters.gateway  (único componente que fala com o AI Gateway)    ◄── concreto e instável
adapters.tickets  (leitura de data/tickets.jsonl)
      ▲ montados em
main  (ponto de composição: cria os adapters e injeta nas features)
```

- A aplicação passa a pedir **capacidades lógicas** (nomes definidos por nós) ao gateway; o modelo físico,
  o provider e a credencial saem de `app/` e vão para `gateway/`.
- Um único formato de API no cliente: o gateway expõe o formato OpenAI para qualquer destino.

### 1.3 Componentes-alvo e estratégia

| Componente | Estratégia | Resultado esperado |
|---|---|---|
| `llm` | **Inverter a dependência**: a abstração (`ports.LanguageModel`, um `Protocol`) fica do lado de quem usa; a implementação concreta vira `adapters.gateway`, chamando só o gateway por nome lógico | `llm` deixa de existir; `ports` com A = 1 e D ≈ 0; `adapters.gateway` com Ca = 1 (só `main`) |
| `config` | **Reduzir Ca**: as features deixam de ler configuração; só o ponto de composição e os adapters leem. Sem nomes de modelo nem chaves de provider | Ca de 6 para ≤ 3; continua concreto e folha |
| features | **Compor em vez de acoplar**: recebem a capacidade (`LanguageModel`) e a fonte de tickets por parâmetro, sem importar `llm`, `config` nem `tickets` | Ce passa a apontar só para abstrações e tipos (`ports`, `schemas`) |
| `tickets` | **Inverter a dependência**: `report` depende de `ports.TicketSource`; a leitura do arquivo vira adapter | `report` sem dependência de I/O concreto |
| `schemas` | **Nenhuma**: tipos de valor do contrato HTTP, estáveis por natureza (mudam só se o contrato mudar) | Candidato a exceção declarada no ADR da métrica |

### 1.4 Critério de pronto (baseado na métrica e nos testes)

1. `pytest tests/characterization` passa **sem alteração** na suíte (o comportamento externo não mudou).
2. Nenhum componente na zona de dor (A < 0,5, I < 0,5 e D ≥ 0,5), exceto os declarados como estáveis por natureza
   no ADR da métrica, com justificativa. `adapters.gateway` e as features **não** podem ser exceção.
3. O código que chama o gateway está num único componente, importado só por `main`.
4. `grep -rE "gpt-fake|claude-fake" app/` e `grep -rE "FAKE_OPENAI_KEY|FAKE_ANTHROPIC_KEY|sk-fake-openai|sk-ant-fake" app/` vazios.
5. `/admin/calls` mostra os mesmos modelos large de antes (um mini mudaria as saídas fixadas pela suíte).

### 1.5 Piloto

Componente do piloto: **`classification`** com a criação de `ports` e `adapters.gateway`.
É o menor caminho que exercita a cadeia inteira (feature → port → adapter → gateway → provider) e
o que tem a saída mais curta, o que torna a suíte rápida para iterar. As outras features continuam em `llm`
até o piloto ser medido.

Medição prevista do piloto: antes e depois de `classification`, `llm`, `config` e dos novos componentes.

### 1.6 Ordem

1. Subir o gateway (serviço `gateway` no compose) com as capacidades lógicas apontando para os modelos large atuais.
2. Piloto (`classification`) → suíte → métrica → revisar este plano.
3. Escalar para `suggestion`, `extraction`, `report` e `tickets`; remover `llm`; enxugar `config`.
4. Tirar as chaves dos providers do serviço `app`; medir; tag `v2-decoupled`.

## 2. Piloto: `classification` (com `ports` e `adapters.gateway`)

O que foi feito: criado `ports.LanguageModel` (`Protocol`), criado `adapters.gateway.GatewayModel`
(cliente OpenAI apontando para o LiteLLM, com nome lógico e chave virtual), e `classification` passou a
receber a capacidade por parâmetro. As outras features continuaram em `llm`.

Resultado dos juízes:

- **Testes**: `pytest tests/characterization -k f1` → 10 passed, sem alteração na suíte.
- **`/admin/calls`**: a F1 continua chegando em `openai / gpt-fake-large`, agora via gateway.
- **Métrica** (antes = `v1-coupled`, depois = piloto):

| Componente | Antes (Ca/Ce/I/A/D) | Depois (Ca/Ce/I/A/D) | Leitura |
|---|---|---|---|
| `classification` | 1 / 3 / 0,75 / 0 / 0,25 | 1 / 2 / 0,67 / 0 / 0,33 | Saiu de `llm` e `config`; depende de `ports` e `schemas` |
| `llm` | 4 / 1 / 0,20 / 0 / 0,80 | 3 / 1 / 0,25 / 0 / 0,75 | Perdeu um dependente; continua na zona de dor até sair |
| `config` | 6 / 0 / 0 / 0 / 1,00 | **7** / 0 / 0 / 0 / 1,00 | **Piorou**: `main` e `adapters.gateway` passaram a importá-lo |
| `ports` | não existia | 1 / 0 / 0 / 1,00 / 0 | Abstrato e estável: em cima da Main Sequence |
| `adapters.gateway` | não existia | 1 / 1 / 0,50 / 0 / 0,50 | Fora da zona de dor (I não é < 0,5), importado só por `main` |

- **Medição extra do piloto** (provider `openai` em `error_500`, uma requisição à F1 pela borda):
  **9 chamadas** ao provider em `/admin/calls` e 500 depois de 14,7 s. Chamando o gateway direto: 3 chamadas.
  Os 2 retries padrão do SDK na aplicação multiplicaram os 2 retries padrão do gateway (3 × 3).

## 3. Revisões do plano

### Revisão 1: `config` não sai da zona de dor reduzindo Ca (o plano original estava errado)

- **Plano original**: "reduzir Ca de `config` de 6 para ≤ 3" como estratégia para tirá-lo da zona de dor.
- **O que a medição mostrou**: no piloto o Ca subiu para 7; e mesmo com Ca = 3 (o que aconteceu ao final),
  um módulo concreto (A = 0) que não importa ninguém (Ce = 0) tem I = 0 e D = 1 **para qualquer Ca ≥ 1**.
  Reduzir Ca diminui o raio de impacto de uma mudança, mas não muda a posição no gráfico.
- **O que mudou**: a estratégia para `config` passou a ser **esvaziar o que é volátil**, não mexer na posição:
  sem provider, sem modelo físico, sem credencial de provider, sem base URL de provider. Sobram o endereço
  e a chave do gateway (vindos do ambiente), os nomes lógicos e dois parâmetros. Com isso, `config` passa a ser
  candidato a **estável por natureza** no ADR da métrica (junto com `schemas`), em vez de alvo de refatoração.
  Criar uma abstração ou um import só para movê-lo no gráfico seria desenhar o código para a fórmula.
- **Restrição mantida**: features não importam `config`; quem lê configuração é o ponto de composição e os adapters.

### Revisão 2: retry em um lugar só (não estava no plano)

- **Plano original**: não tratava retries; supunha que pôr o gateway na frente bastava.
- **O que a medição mostrou**: 9 chamadas ao provider para uma requisição (SDK × gateway).
- **O que mudou**: o cliente do gateway na aplicação usa `max_retries=0`. Retry, backoff, timeout por destino
  e fallback passam a ser responsabilidade **só do gateway** (requisito 5, depois da tag `v2-decoupled`).
  Isso não muda o comportamento externo no modo normal (a suíte fixa o modo normal).

### Revisão 3: `tickets` vira adapter atrás de `ports.TicketSource`, e o tamanho do lote é injetado

- **Plano original**: só inverter a dependência de `report` sobre `tickets`.
- **O que mudou**: além da porta, `report` deixou de ler `config.TICKETS_PER_CALL`; o ponto de composição
  injeta o tamanho do lote. O tamanho do lote é uma consequência da janela de contexto do modelo físico,
  isto é, uma decisão de infraestrutura, e a feature não deve ler configuração (Revisão 1).

## 4. Handoff para o agente de IA

- **Agente**: Claude Code (Claude Opus 5.5), na mesma sessão em que o plano foi escrito, com aprovação humana
  a cada marco (piloto, escala, tag).
- **O que foi entregue ao agente**: este plano (seção 1), a suíte de caracterização já verde na `v1-coupled`,
  o script de métrica com a régua fixa e as restrições: não alterar `tests/characterization/`, manter um modelo
  large por capacidade, nenhum nome de modelo físico nem chave de provider em `app/`, só `main` importa o adapter
  do gateway.
- **Como os juízes foram usados**:
  1. A cada passo (piloto, escala) o agente rodava a suíte contra o compose reconstruído. Critério: 26/26 sem
     alterar a suíte. Uma falha seria tratada como mudança de comportamento, e o passo seria refeito.
  2. Depois dos testes, o script de métrica. Critério: o componente que chama o gateway e as features fora da
     zona de dor; o que sobrasse na zona precisaria de justificativa de "estável por natureza", ou o passo voltava.
  3. `/admin/calls` para confirmar que cada capacidade caiu no mesmo modelo large de antes.
- **O que foi rejeitado ou corrigido pelos juízes**:
  - A hipótese do plano sobre `config` (seção 1.3) foi rejeitada pela métrica do piloto → Revisão 1.
  - A configuração padrão do cliente (retries do SDK) foi rejeitada pela medição em `/admin/calls` → Revisão 2.
  - Na escala, a suíte passou na primeira execução (26/26), sem retrabalho.

## 5. Resultado da v2-decoupled

Medição ([CSV](../metrics/results/v2-decoupled.csv), [gráfico](../metrics/results/v2-decoupled.png)):

| Componente | Ca | Ce | I | A | D | Zona de dor? |
|---|---|---|---|---|---|---|
| `adapters.gateway` | 1 | 1 | 0,50 | 0,00 | 0,50 | não |
| `adapters.tickets` | 1 | 1 | 0,50 | 0,00 | 0,50 | não |
| `classification`, `extraction`, `report`, `suggestion` | 1 | 2 | 0,67 | 0,00 | 0,33 | não |
| `config` | 3 | 0 | 0,00 | 0,00 | 1,00 | sim → estável por natureza (Revisão 1) |
| `main` | 0 | 8 | 1,00 | 0,00 | 0,00 | não |
| `ports` | 4 | 0 | 0,00 | 1,00 | 0,00 | não |
| `schemas` | 5 | 0 | 0,00 | 0,00 | 1,00 | sim → estável por natureza |

Critério de pronto:

| # | Critério | Evidência |
|---|---|---|
| 1 | Suíte sem alteração | `pytest tests/characterization` → 26 passed; `git diff v1-coupled v2-decoupled -- tests/characterization/` vazio |
| 2 | Zona de dor só com exceções declaradas | `config` e `schemas` (ver ADR da métrica); gateway e features fora |
| 3 | Chamada ao gateway num único componente | `adapters.gateway`, importado só por `main` |
| 4 | Sem modelo físico nem chave de provider em `app/` | os dois `grep` vazios; `docker compose exec app env` só tem `GATEWAY_URL` e `GATEWAY_KEY` |
| 5 | Mesmos modelos large | `/admin/calls` durante a suíte: `gpt-fake-large` (classify, extract) e `claude-fake-large` (suggest, topics) |
