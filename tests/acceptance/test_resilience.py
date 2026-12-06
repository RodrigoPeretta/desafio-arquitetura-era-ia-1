"""Resiliência (requisitos 5 e 6): fallback técnico, modelo fraco, timeout e erro no meio do stream.

Máximo de tentativas por destino declarado no README: 2 (1 + 1 retry) para erro transitório;
1 para timeout (timeout não é repetido).
"""

import time

import pytest

from .conftest import TICKET, stream_suggestion, wait_report

MAX_ATTEMPTS_PER_DESTINATION = 2

# capacidade -> (rota, provider primário, modelo primário, modelo do fallback técnico, tarefa)
SYNC = {
    "F1": ("/tickets/classification", "openai", "gpt-fake-large", "claude-fake-large", "classify"),
    "F4": ("/tickets/extraction", "openai", "gpt-fake-large", "claude-fake-large", "extract"),
}


@pytest.mark.parametrize("feature", SYNC)
def test_sincrona_com_primario_em_500_usa_fallback_tecnico(client, provider, feature):
    route, primary_provider, primary, fallback, task = SYNC[feature]
    provider.fail(primary_provider, "error_500", primary)
    response = client.post(route, json=TICKET)
    assert response.status_code == 200
    calls = [c for c in provider.calls() if c["task"] == task]
    primary_attempts = [c for c in calls if c["model"] == primary]
    assert 1 <= len(primary_attempts) <= MAX_ATTEMPTS_PER_DESTINATION
    assert all(c["status"] == 500 for c in primary_attempts)
    assert calls[-1]["model"] == fallback and calls[-1]["status"] == 200


def test_f2_com_primario_em_500_usa_fallback_tecnico(client, provider):
    provider.fail("anthropic", "error_500", "claude-fake-large")
    result = stream_suggestion(client)
    assert result["status"] == 200 and result["events"][-1][0] == "end"
    calls = [c for c in provider.calls() if c["task"] == "suggest"]
    assert len([c for c in calls if c["model"] == "claude-fake-large"]) <= MAX_ATTEMPTS_PER_DESTINATION
    assert calls[-1]["model"] == "gpt-fake-large" and calls[-1]["status"] == 200


def test_f3_com_primario_em_500_usa_fallback_tecnico(client, provider):
    provider.fail("anthropic", "error_500", "claude-fake-large")
    location = client.post("/reports/topics", json={"start": "2026-08-01", "end": "2026-08-01"}).headers["Location"]
    final, _, _ = wait_report(client, location, limit=60)
    assert final.status_code == 303
    calls = [c for c in provider.calls() if c["task"] == "topics"]
    assert [c["model"] for c in calls if c["status"] == 200] == ["gpt-fake-large"]


class TestSemNenhumLarge:
    """Os dois modelos large em error_500: cada feature segue a tabela de fallback do README."""

    @pytest.fixture(autouse=True)
    def larges_down(self, provider):
        provider.fail("openai", "error_500", "gpt-fake-large")
        provider.fail("anthropic", "error_500", "claude-fake-large")

    def test_f1_responde_com_o_mini(self, client, provider):
        response = client.post("/tickets/classification", json=TICKET)
        assert response.status_code == 200
        assert response.json() == {"ticket_id": "TK-00042", "category": "delivery", "priority": "high"}
        assert [c for c in provider.calls() if c["task"] == "classify"][-1]["model"] == "gpt-fake-mini"

    def test_f2_responde_com_o_mini(self, client, provider):
        result = stream_suggestion(client)
        assert result["status"] == 200 and result["events"][-1] == ("end", {"ticket_id": "TK-00042"})
        assert [c for c in provider.calls() if c["task"] == "suggest"][-1]["model"] == "claude-fake-mini"

    def test_f3_conclui_com_o_mini(self, client, provider):
        location = client.post("/reports/topics", json={"start": "2026-08-01", "end": "2026-08-01"}).headers["Location"]
        final, _, _ = wait_report(client, location, limit=60)
        assert final.status_code == 303
        assert client.get(final.headers["Location"]).json()["total_tickets"] == 137
        assert {c["model"] for c in provider.calls() if c["task"] == "topics" and c["status"] == 200} == {"claude-fake-mini"}

    def test_f4_falha_explicitamente_sem_chamar_o_mini(self, client, provider):
        started = time.perf_counter()
        response = client.post("/tickets/extraction", json=TICKET)
        assert response.status_code == 503
        assert "Extração indisponível" in response.json()["detail"]
        assert time.perf_counter() - started <= 15
        models = {c["model"] for c in provider.calls() if c["task"] == "extract"}
        assert models == {"gpt-fake-large", "claude-fake-large"}  # nenhum mini foi chamado


def test_f3_com_os_dois_providers_fora_chega_a_failed_em_ate_60s(client, provider):
    provider.fail("openai", "error_500")
    provider.fail("anthropic", "error_500")
    response = client.post("/reports/topics", json={"start": "2026-08-01", "end": "2026-08-31"})
    assert response.status_code == 202
    final, history, elapsed = wait_report(client, response.headers["Location"], limit=60)
    assert final.status_code == 200
    assert history[-1]["state"] == "failed" and history[-1]["reason"]
    assert elapsed <= 60


def test_f1_com_primario_em_timeout_responde_em_ate_15s(client, provider):
    provider.fail("openai", "timeout", "gpt-fake-large")
    started = time.perf_counter()
    response = client.post("/tickets/classification", json=TICKET)
    elapsed = time.perf_counter() - started
    assert response.status_code in {200, 503}
    assert elapsed <= 15
    primary = [c for c in provider.calls() if c["model"] == "gpt-fake-large" and c["task"] == "classify"]
    assert len(primary) == 1  # timeout não é repetido


def test_f2_com_primario_em_midstream_error_envia_evento_error(client, provider):
    provider.fail("anthropic", "midstream_error", "claude-fake-large")
    result = stream_suggestion(client)
    assert result["status"] == 200
    assert result["events"][0][0] == "message"
    assert result["events"][-1] == ("error", {"ticket_id": "TK-00042", "message": "A geração foi interrompida"})


def test_f2_sem_nenhum_destino_responde_503_antes_do_stream(client, provider):
    provider.fail("openai", "error_500")
    provider.fail("anthropic", "error_500")
    result = stream_suggestion(client)
    assert result["status"] == 503
    assert result["total"] <= 15
