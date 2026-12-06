"""F2 Sugerir resposta: streaming (Server-Sent Events).

O atendente começa a ler e editar assim que o texto aparece; a saída é longa (ADR 0005).
"""

import json
from collections.abc import Iterator

from .ports import GenerationInterrupted, LanguageModel
from .schemas import TicketInput

INTERRUPTED_MESSAGE = "A geração foi interrompida"


def _event(data: dict, name: str | None = None) -> str:
    head = f"event: {name}\n" if name else ""
    return f"{head}data: {json.dumps(data, ensure_ascii=False)}\n\n"


def suggest_stream(ticket: TicketInput, model: LanguageModel) -> Iterator[str]:
    """Devolve o stream de eventos SSE da sugestão.

    O primeiro trecho é obtido antes de devolver o stream: se nenhum destino responder, a exceção
    ModelUnavailable sobe aqui, enquanto ainda dá para responder com um status HTTP de erro.
    """
    chunks = model.stream("suggest", ticket.text)
    first = next(chunks, "")
    return _events(ticket.ticket_id, first, chunks)


def _events(ticket_id: str, first: str, chunks: Iterator[str]) -> Iterator[str]:
    try:
        if first:
            yield _event({"chunk": first})
        for chunk in chunks:
            yield _event({"chunk": chunk})
    except GenerationInterrupted:
        # O status 200 já foi enviado: o erro vai como evento dentro do próprio stream.
        yield _event({"ticket_id": ticket_id, "message": INTERRUPTED_MESSAGE}, "error")
        return
    yield _event({"ticket_id": ticket_id}, "end")
