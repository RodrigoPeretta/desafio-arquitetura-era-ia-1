from .ports import LanguageModel
from .schemas import ReplySuggestion, TicketInput


def suggest(ticket: TicketInput, model: LanguageModel) -> ReplySuggestion:
    text = model.complete("suggest", ticket.text)
    return ReplySuggestion(ticket_id=ticket.ticket_id, suggestion=text)
