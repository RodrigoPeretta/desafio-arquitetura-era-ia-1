import os

# AI Gateway: a aplicação conhece só o endereço, a chave virtual (do gateway) e os nomes lógicos
# das capacidades. Provider, modelo físico e credencial do provider ficam em gateway/config.yaml.
GATEWAY_URL = os.environ["GATEWAY_URL"]
GATEWAY_KEY = os.environ["GATEWAY_KEY"]

CLASSIFICATION_CAPABILITY = "ticket-classification"
SUGGESTION_CAPABILITY = "reply-suggestion"
REPORT_CAPABILITY = "topics-report"
EXTRACTION_CAPABILITY = "order-extraction"

MAX_OUTPUT_TOKENS = 2000

TICKETS_FILE = "/data/tickets.jsonl"
TICKETS_PER_CALL = 150
