# Comparação large × mini no provider simulado (evidência do ADR 0006)

Chamadas diretas ao `provider-fake` (sem gateway), modo normal, tickets de `data/tickets.jsonl`.
Script: [compare_models.py](compare_models.py) (`python compare_models.py data/tickets.jsonl 200`).

| Tarefa | Amostra | Mini diverge do large | Observação |
|---|---|---|---|
| `classify` | 200 tickets, nos dois providers | **0 / 200** | Mesma categoria e prioridade; latência média 0,39 s (mini) × 1,1 s (large) |
| `extract` | 200 tickets, nos dois providers | **60 / 200 (30%)** | Erros graves: troca o número do pedido pelo da nota fiscal e perde o produto |
| `topics` | os 34 lotes de 150 do mês | **0 / 34** | Mesmos temas, contagens e exemplos |
| `suggest` | 20 tickets | sempre | Texto com 44% do tamanho do large em média (mín. 43%, máx. 45%): frases a menos, mesmo tom |
| large OpenAI × large Anthropic | 20 tickets (`extract`) | 0 | Equivalentes, como declara o README do provider |

Exemplos de `extract` (mini × large):

| Ticket | Texto (trecho) | large | mini |
|---|---|---|---|
| TK-00002 | "nota fiscal 530720 ... pedido #605065" | `#605065` | `#530720` |
| TK-00015 | "nota fiscal 197527 ... troca do pedido 972600" | `#972600` | `#197527` |
| TK-00036 | "nota fiscal 927477 ... tapete de yoga ... pedido nº 389511" | `#389511`, `tapete de yoga` | `#927477`, `null` |
| TK-00007 | "entrega de o notebook 14 polegadas" | produto `notebook 14 polegadas` | produto `null` |
