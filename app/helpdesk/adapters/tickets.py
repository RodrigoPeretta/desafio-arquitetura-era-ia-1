"""Fonte de tickets: leitura de data/tickets.jsonl (montado no container em /data)."""

import json
from datetime import date, datetime

from .. import config


class JsonlTicketSource:
    def __init__(self, path: str = config.TICKETS_FILE):
        self._path = path

    def in_period(self, start: date, end: date) -> list[dict]:
        selected = []
        with open(self._path, encoding="utf-8") as file:
            for line in file:
                ticket = json.loads(line)
                day = datetime.fromisoformat(ticket["created_at"]).date()
                if start <= day <= end:
                    selected.append(ticket)
        return selected
