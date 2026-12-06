from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class TicketInput(BaseModel):
    ticket_id: str = Field(min_length=1)
    text: str = Field(min_length=1)


class Classification(BaseModel):
    ticket_id: str
    category: str
    priority: str


class OrderData(BaseModel):
    ticket_id: str
    order_number: str | None
    product: str | None


class PeriodInput(BaseModel):
    start: date
    end: date


class Topic(BaseModel):
    topic: str
    count: int
    examples: list[str]


class TopicsReport(BaseModel):
    start: date
    end: date
    total_tickets: int
    topics: list[Topic]


JobState = Literal["pending", "running", "done", "failed"]


class ReportJob(BaseModel):
    """Tarefa assíncrona do relatório de temas (Asynchronous Request-Reply)."""

    id: str
    period: PeriodInput
    state: JobState = "pending"
    processed: int = 0
    total: int = 0
    reason: str | None = None
    result: TopicsReport | None = None


class ReportStatus(BaseModel):
    """Corpo de GET /reports/topics/status/{id} enquanto a tarefa não termina com sucesso."""

    state: JobState
    progress: str | None = None
    reason: str | None = None
