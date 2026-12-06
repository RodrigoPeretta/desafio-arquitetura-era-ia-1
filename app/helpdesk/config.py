import os

# AI Gateway: a aplicação conhece só o endereço, a chave virtual (do gateway) e os nomes lógicos
# das capacidades. Provider, modelo físico, credencial do provider, retry e fallback ficam em gateway/.
GATEWAY_URL = os.environ["GATEWAY_URL"]
GATEWAY_KEY = os.environ["GATEWAY_KEY"]

CLASSIFICATION_CAPABILITY = "ticket-classification"
SUGGESTION_CAPABILITY = "reply-suggestion"
REPORT_CAPABILITY = "topics-report"
EXTRACTION_CAPABILITY = "order-extraction"

# Quanto a aplicação espera, no máximo, por uma resposta do gateway (segundos). Fica acima do pior caso
# da cadeia de fallback do gateway para a capacidade e abaixo dos limites do contrato (ADR 0005):
# F1/F4 respondem em até 15 s mesmo com o provider travado; em streaming, é o intervalo máximo entre trechos.
CLASSIFICATION_TIMEOUT = 13
EXTRACTION_TIMEOUT = 13
SUGGESTION_TIMEOUT = 12
REPORT_TIMEOUT = 45

MAX_OUTPUT_TOKENS = 2000

TICKETS_FILE = "/data/tickets.jsonl"
TICKETS_PER_CALL = 150
REPORT_PARALLEL_BATCHES = 12
REPORT_RETRY_AFTER_SECONDS = 5
