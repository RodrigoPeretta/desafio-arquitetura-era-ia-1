"""Governança (requisito 5): recusa por orçamento e por limite de requisições, antes do provider.

Chamam o gateway direto, com as chaves de demonstração criadas no boot (gateway/keys.json).
"""

import os

import httpx
from .conftest import GATEWAY_URL

LAB_KEY = os.environ.get("LAB_GATEWAY_KEY", "sk-helpdesk-lab-0001")
INTEGRATION_KEY = os.environ.get("INTEGRATION_GATEWAY_KEY", "sk-helpdesk-integracao-0001")


def ask(key: str, capability: str, task: str) -> httpx.Response:
    return httpx.post(f"{GATEWAY_URL}/v1/chat/completions", timeout=60,
                      headers={"Authorization": f"Bearer {key}"},
                      json={"model": capability, "max_tokens": 2000,
                            "messages": [{"role": "user", "content": f"TASK: {task}\nMeu pedido não chegou"}]})


def test_orcamento_estourado_e_recusado_antes_do_provider(provider):
    # A primeira chamada (sugestão, ~US$ 0,009) passa o orçamento de US$ 0,005 da chave helpdesk-lab.
    # Se a chave já estourou numa execução anterior, ela já é recusada: as duas situações provam a regra.
    ask(LAB_KEY, "reply-suggestion", "suggest")
    before = len(provider.calls())
    refused = ask(LAB_KEY, "ticket-classification", "classify")
    assert refused.status_code == 429
    assert refused.json()["error"]["type"] == "budget_exceeded"
    assert len(provider.calls()) == before


def test_limite_de_requisicoes_e_recusado_antes_do_provider(provider):
    statuses = []
    for _ in range(3):
        before = len(provider.calls())
        response = ask(INTEGRATION_KEY, "ticket-classification", "classify")
        statuses.append(response.status_code)
        if response.status_code == 429:
            assert "Rate limit exceeded" in response.json()["error"]["message"]
            assert len(provider.calls()) == before
    assert 429 in statuses  # rpm_limit = 2: a 3ª requisição no mesmo minuto é recusada
