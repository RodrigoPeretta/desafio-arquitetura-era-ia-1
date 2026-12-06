"""Grava os snapshots da suíte de caracterização a partir da aplicação no ar (golden master).

Foi executado uma única vez contra a v1-coupled (app/ idêntico ao repositório base), pela borda.
Não rode de novo para "fazer o teste passar": o snapshot é o registro do comportamento antigo.

    python tests/characterization/record_snapshots.py
"""

import json
import os
from pathlib import Path

import httpx

BASE_URL = os.environ.get("HELPDESK_URL", "http://localhost:8000")
SNAPSHOTS = Path(__file__).parent / "snapshots"
TICKETS = Path(__file__).resolve().parents[2] / "data" / "tickets.jsonl"

# Tickets escolhidos para cobrir categorias, prioridades e as armadilhas da extração
# (nota fiscal ao lado do pedido, pedido sem "#", ticket sem pedido, sem produto).
CLASSIFICATION_IDS = ["TK-00001", "TK-00002", "TK-00003", "TK-00015", "TK-00020", "TK-00022", "TK-00031"]
EXTRACTION_IDS = ["TK-00001", "TK-00002", "TK-00003", "TK-00007", "TK-00015", "TK-00030", "TK-00036"]
SUGGESTION_IDS = ["TK-00001", "TK-00002"]
PERIODS = [
    {"start": "2026-08-01", "end": "2026-08-01"},  # 137 tickets: 1 lote
    {"start": "2026-08-01", "end": "2026-08-02"},  # 274 tickets: 2 lotes (fixa a soma entre lotes)
    {"start": "2026-09-01", "end": "2026-09-30"},  # sem tickets
]


def load_tickets() -> dict[str, dict]:
    with TICKETS.open(encoding="utf-8") as file:
        return {t["id"]: t for t in map(json.loads, file)}


def record(client: httpx.Client, path: str, requests: list[dict], name: str) -> None:
    cases = []
    for body in requests:
        response = client.post(path, json=body)
        response.raise_for_status()
        cases.append({"request": body, "response": response.json()})
        print(f"{path} {body} -> {response.status_code}")
    (SNAPSHOTS / name).write_text(json.dumps(cases, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    tickets = load_tickets()

    def ticket_body(ticket_id: str) -> dict:
        return {"ticket_id": ticket_id, "text": tickets[ticket_id]["text"]}

    SNAPSHOTS.mkdir(exist_ok=True)
    with httpx.Client(base_url=BASE_URL, timeout=60) as client:
        record(client, "/tickets/classification",
               [{"ticket_id": "TK-00042", "text": "Meu pedido #481516 não chegou e já passou do prazo, urgente"}]
               + [ticket_body(i) for i in CLASSIFICATION_IDS], "classification.json")
        record(client, "/tickets/extraction", [ticket_body(i) for i in EXTRACTION_IDS], "extraction.json")
        record(client, "/tickets/reply-suggestion", [ticket_body(i) for i in SUGGESTION_IDS], "reply_suggestion.json")
        record(client, "/reports/topics", PERIODS, "topics_report.json")


if __name__ == "__main__":
    main()
