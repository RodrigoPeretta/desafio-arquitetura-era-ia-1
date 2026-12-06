from fastapi import FastAPI

from . import classification, config, extraction, report, suggestion
from .adapters.gateway import GatewayModel, gateway_client
from .adapters.tickets import JsonlTicketSource
from .schemas import (Classification, OrderData, PeriodInput, ReplySuggestion, TicketInput,
                      TopicsReport)

app = FastAPI(title="Helpdesk")

# Ponto de composição: cria os adapters e entrega a cada feature a sua capacidade lógica.
_gateway = gateway_client()
classification_model = GatewayModel(_gateway, config.CLASSIFICATION_CAPABILITY)
suggestion_model = GatewayModel(_gateway, config.SUGGESTION_CAPABILITY)
report_model = GatewayModel(_gateway, config.REPORT_CAPABILITY)
extraction_model = GatewayModel(_gateway, config.EXTRACTION_CAPABILITY)
ticket_source = JsonlTicketSource()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/tickets/classification")
def classify_ticket(ticket: TicketInput) -> Classification:
    return classification.classify(ticket, classification_model)


@app.post("/tickets/reply-suggestion")
def suggest_reply(ticket: TicketInput) -> ReplySuggestion:
    return suggestion.suggest(ticket, suggestion_model)


@app.post("/tickets/extraction")
def extract_order_data(ticket: TicketInput) -> OrderData:
    return extraction.extract(ticket, extraction_model)


@app.post("/reports/topics")
def topics_report(period: PeriodInput) -> TopicsReport:
    return report.topics(period, report_model, ticket_source, config.TICKETS_PER_CALL)
