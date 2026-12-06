# 0009. Ler a Main Sequence com régua fixa e declarar `schemas` e `config` como estáveis por natureza

- Status: aceita
- Data: 2026-12-06
- Nível: software

## Contexto

A refatoração precisava de um critério de pronto observável, e não de opinião. A régua é fixa (requisito 3): componente é cada módulo `.py` de `app/helpdesk/` (exceto `__init__.py`); dependência é um import que resolve para outro componente; Ca, Ce, I = Ce / (Ce + Ca), A = classes que herdam de `Protocol` ou `ABC` / total de classes, D = |A + I − 1|. A zona de dor é A < 0,5, I < 0,5 e D ≥ 0,5. O script é `metrics/coupling.py` (testado em `metrics/test_coupling.py` contra casos que a v1 não exercita).

Medições ([v1](../../metrics/results/v1-coupled.csv), [v2](../../metrics/results/v2-decoupled.csv), [main](../../metrics/results/main.csv)):

| Componente | v1-coupled (Ca/Ce/I/A/D) | v2-decoupled | main |
|---|---|---|---|
| `config` | 6/0/0/0/**1,00** | 3/0/0/0/**1,00** | 3/0/0/0/**1,00** |
| `schemas` | 5/0/0/0/**1,00** | 5/0/0/0/**1,00** | 7/0/0/0/**1,00** |
| `llm` | 4/1/0,20/0/**0,80** | removido | removido |
| `ports` | não existia | 4/0/0/1,00/0,00 | 6/1/0,14/0,60/0,26 |
| `adapters.gateway` | não existia | 1/1/0,50/0/0,50 | 1/2/0,67/0/0,33 |
| features | 1/3–4/0,75–0,80/0/0,20–0,25 | 1/2/0,67/0/0,33 | 1/2/0,67/0/0,33 |

## Opções consideradas

1. Perseguir D baixo em todos os componentes, inclusive nas folhas concretas (criando abstrações ou imports só para mover pontos no gráfico).
2. Aceitar a fórmula sem leitura crítica e deixar a zona de dor sem explicação.
3. Usar a métrica para apontar onde olhar e declarar, com justificativa, os componentes concretos que estão na zona pela fórmula sem serem um problema real.

## Decisão

Opção 3. Pela fórmula, todo módulo concreto (A = 0) que não importa outro componente (Ce = 0) e é importado por alguém (Ca ≥ 1) tem I = 0 e D = 1, qualquer que seja o Ca. O piloto mostrou isso na prática: reduzir o Ca de `config` não o tirava da zona de dor (Revisão 1 do [plano](../refactoring-plan.md)). Ficam declarados como **estáveis por natureza**:

- **`schemas`**: tipos de valor do contrato HTTP (pydantic) e o estado da tarefa do relatório. Só mudam se o contrato das features mudar, e aí a mudança tem de atingir os dependentes mesmo. Não têm comportamento nem dependências.
- **`config`**: depois da refatoração, guarda só o endereço e a chave do gateway (vindos do ambiente), os quatro nomes lógicos, timeouts e parâmetros do relatório. O que era volátil e causava a dor (provider, modelo físico, credencial de provider, base URL de provider) saiu para o gateway. Só é importado pelo ponto de composição e pelos adapters; nenhuma feature o importa.

**Não podem ser exceção, e não são**: `adapters.gateway` (I = 0,67, D = 0,33) e as features (I = 0,67, D = 0,33) estão fora da zona de dor.

Leitura dos movimentos: na v1, os dois pontos mais estáveis (`config`, `llm`) eram concretos e guardavam o que mais muda. Na main, o ponto mais estável é abstrato (`ports`, A = 0,60, perto da Main Sequence), e os concretos que conhecem detalhes (os adapters) são instáveis, importados só por `main`. A dependência foi invertida: as features dependem de `ports`, e não do provider. O A de `ports` caiu de 1,00 (v2) para 0,60 (main) porque as exceções `ModelUnavailable` e `GenerationInterrupted` passaram a fazer parte do contrato da porta; o I subiu para 0,14 porque a porta `ReportJobs` usa o tipo `ReportJob` de `schemas`. Os dois movimentos são consequência de modelar o contrato, não de ajustar o gráfico.

## Consequências

- Um componente novo na zona de dor exige uma justificativa neste ADR, ou é um problema a corrigir.
- A métrica não mede qualidade: `main` tem D = 0 com Ce = 10, e isso é esperado (é o ponto de composição).

## Evidência

- `python metrics/coupling.py <checkout>/app/helpdesk --name <nome>` reproduz os CSVs; rodar o script da main num `git worktree` da `v1-coupled` reproduz `metrics/results/v1-coupled.csv`.
- Gráficos: `metrics/results/{v1-coupled,v2-decoupled,main}.png`.
