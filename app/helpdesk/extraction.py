"""F4 Extrair dados do pedido: síncrono, com timeout explícito e SEM fallback para modelo fraco (ADR 0006).

Alimenta uma automação de troca sem revisão humana: sem um modelo large disponível, a extração falha
explicitamente em vez de arriscar um número de pedido errado.
"""

import json
import re

from fastapi import HTTPException

from .ports import LanguageModel, ModelUnavailable
from .schemas import OrderData, TicketInput

ORDER_FORMAT = re.compile(r"^#\d{6}$")


def extract(ticket: TicketInput, model: LanguageModel) -> OrderData:
    try:
        text = model.complete("extract", ticket.text)
    except ModelUnavailable:
        raise HTTPException(status_code=503, detail="Extração indisponível: nenhum modelo confiável respondeu; "
                                                    "nenhum dado foi gerado para a automação")
    data = json.loads(text)
    order_number = data.get("order_number")
    if order_number is not None and not ORDER_FORMAT.match(order_number):
        raise HTTPException(status_code=502, detail="Número de pedido em formato inválido")
    return OrderData(ticket_id=ticket.ticket_id, order_number=order_number, product=data.get("product"))
