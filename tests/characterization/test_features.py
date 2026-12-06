"""Testes de caracterização das 4 features (Feathers): fixam o que a v1-coupled faz hoje.

Os valores esperados foram observados na aplicação recebida (modelos large, provider no modo normal).
Os textos longos (sugestão e relatório) estão em snapshots/ e são comparados por igualdade.
"""

import pytest

from .conftest import snapshot

# --- F1 Classificar ticket ---------------------------------------------------------------

@pytest.mark.parametrize("case", snapshot("classification.json"), ids=lambda c: c["request"]["ticket_id"])
def test_f1_classifica_ticket(client, case):
    response = client.post("/tickets/classification", json=case["request"])
    assert response.status_code == 200
    assert response.json() == case["response"]


def test_f1_entrada_sem_texto_e_recusada(client):
    response = client.post("/tickets/classification", json={"ticket_id": "TK-1"})
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "text"]
    assert response.json()["detail"][0]["type"] == "missing"


def test_f1_texto_vazio_e_recusado(client):
    response = client.post("/tickets/classification", json={"ticket_id": "TK-1", "text": ""})
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "text"]
    assert response.json()["detail"][0]["type"] == "string_too_short"


# --- F2 Sugerir resposta -----------------------------------------------------------------

@pytest.mark.parametrize("case", snapshot("reply_suggestion.json"), ids=lambda c: c["request"]["ticket_id"])
def test_f2_sugere_resposta(client, case):
    response = client.post("/tickets/reply-suggestion", json=case["request"])
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    assert response.json() == case["response"]


def test_f2_entrada_sem_ticket_id_e_recusada(client):
    response = client.post("/tickets/reply-suggestion", json={"text": "Meu pedido não chegou"})
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "ticket_id"]
    assert response.json()["detail"][0]["type"] == "missing"


# --- F3 Relatório de temas ---------------------------------------------------------------

@pytest.mark.parametrize("case", snapshot("topics_report.json"),
                         ids=lambda c: f'{c["request"]["start"]}..{c["request"]["end"]}')
def test_f3_relatorio_de_temas(client, case):
    response = client.post("/reports/topics", json=case["request"])
    assert response.status_code == 200
    assert response.json() == case["response"]


def test_f3_periodo_invertido_e_recusado(client):
    response = client.post("/reports/topics", json={"start": "2026-08-31", "end": "2026-08-01"})
    assert response.status_code == 422
    assert response.json() == {"detail": "A data inicial é posterior à data final"}


def test_f3_data_invalida_e_recusada(client):
    response = client.post("/reports/topics", json={"start": "2026-13-01", "end": "2026-08-31"})
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "start"]


# --- F4 Extrair dados do pedido ----------------------------------------------------------

@pytest.mark.parametrize("case", snapshot("extraction.json"), ids=lambda c: c["request"]["ticket_id"])
def test_f4_extrai_dados_do_pedido(client, case):
    response = client.post("/tickets/extraction", json=case["request"])
    assert response.status_code == 200
    assert response.json() == case["response"]


def test_f4_entrada_sem_texto_e_recusada(client):
    response = client.post("/tickets/extraction", json={"ticket_id": "TK-1", "text": ""})
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "text"]
    assert response.json()["detail"][0]["type"] == "string_too_short"
