"""F1 Classificar ticket: síncrono, com timeout explícito (ADR 0005)."""

import json

from fastapi import HTTPException

from .ports import LanguageModel, ModelUnavailable
from .schemas import Classification, TicketInput

CATEGORIES = {"delivery", "payment", "exchange_return", "product_defect", "other"}
PRIORITIES = {"low", "medium", "high"}


def classify(ticket: TicketInput, model: LanguageModel) -> Classification:
    try:
        text = model.complete("classify", ticket.text)
    except ModelUnavailable:
        raise HTTPException(status_code=503, detail="Classificação indisponível: nenhum modelo respondeu")
    data = json.loads(text)
    if data.get("category") not in CATEGORIES or data.get("priority") not in PRIORITIES:
        raise HTTPException(status_code=502, detail="Classificação fora dos valores permitidos")
    return Classification(ticket_id=ticket.ticket_id, **data)
