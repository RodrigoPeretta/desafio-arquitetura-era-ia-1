"""Portas da aplicação: o que as features precisam do mundo externo, sem saber quem fornece."""

from datetime import date
from typing import Protocol


class LanguageModel(Protocol):
    """Uma capacidade de linguagem já escolhida pelo ponto de composição.

    A feature não sabe qual provider, modelo físico ou credencial está por trás:
    pede a tarefa e recebe o texto gerado.
    """

    def complete(self, task: str, content: str) -> str: ...


class TicketSource(Protocol):
    """Onde estão os tickets do helpdesk (hoje, data/tickets.jsonl)."""

    def in_period(self, start: date, end: date) -> list[dict]: ...
