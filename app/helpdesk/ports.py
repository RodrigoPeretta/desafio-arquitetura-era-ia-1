"""Portas da aplicação: o que as features precisam do mundo externo, sem saber quem fornece.

As exceções fazem parte do contrato das portas: é o que uma feature pode receber de volta.
"""

from collections.abc import Iterator
from datetime import date
from typing import Protocol

from .schemas import ReportJob


class ModelUnavailable(Exception):
    """Nenhum destino da capacidade respondeu (primário, fallback técnico e, se houver, o modelo fraco)."""


class GenerationInterrupted(Exception):
    """A geração em streaming falhou depois de já ter entregado parte do texto."""


class LanguageModel(Protocol):
    """Uma capacidade de linguagem já escolhida pelo ponto de composição.

    A feature não sabe qual provider, modelo físico ou credencial está por trás:
    pede a tarefa e recebe o texto gerado (inteiro ou em trechos).
    """

    def complete(self, task: str, content: str) -> str: ...

    def stream(self, task: str, content: str) -> Iterator[str]: ...


class TicketSource(Protocol):
    """Onde estão os tickets do helpdesk (hoje, data/tickets.jsonl)."""

    def in_period(self, start: date, end: date) -> list[dict]: ...


class ReportJobs(Protocol):
    """Onde ficam as tarefas assíncronas do relatório de temas e o seu estado."""

    def create(self, job: ReportJob) -> None: ...

    def get(self, job_id: str) -> ReportJob | None: ...

    def update(self, job_id: str, **changes) -> None: ...
