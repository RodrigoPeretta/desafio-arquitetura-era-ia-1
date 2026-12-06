"""Suíte de aceitação da main: modos de execução, resiliência e governança, medidos pela borda.

Usa os endpoints /admin do provider simulado para provocar falhas e conferir, em /admin/calls,
para qual provider/modelo cada requisição foi e quantas tentativas aconteceram.
"""

import json
import os
import time
from pathlib import Path

import httpx
import pytest

BASE_URL = os.environ.get("HELPDESK_URL", "http://localhost:8000")
PROVIDER_URL = os.environ.get("PROVIDER_URL", "http://localhost:8090")
GATEWAY_URL = os.environ.get("GATEWAY_URL", "http://localhost:4000")
TICKET = {"ticket_id": "TK-00042", "text": "Meu pedido #481516 não chegou e já passou do prazo, urgente"}
SNAPSHOTS = Path(__file__).resolve().parents[1] / "characterization" / "snapshots"


class Provider:
    def __init__(self):
        self.http = httpx.Client(base_url=PROVIDER_URL, timeout=10)

    def reset(self):
        self.http.post("/admin/reset").raise_for_status()

    def fail(self, provider: str, mode: str, model: str | None = None):
        body = {"provider": provider, "mode": mode} | ({"model": model} if model else {})
        self.http.post("/admin/failures", json=body).raise_for_status()

    def calls(self, last: int = 200) -> list[dict]:
        """Chamadas recebidas, da mais antiga para a mais recente."""
        return self.http.get("/admin/calls", params={"last": last}).json()[::-1]


@pytest.fixture
def provider():
    p = Provider()
    p.reset()
    yield p
    p.reset()


@pytest.fixture(scope="session")
def client():
    with httpx.Client(base_url=BASE_URL, timeout=90) as c:
        yield c


def stream_suggestion(client: httpx.Client, ticket: dict = TICKET) -> dict:
    """Consome a F2 e devolve status, content-type, eventos e os tempos (primeiro trecho e total)."""
    started = time.perf_counter()
    first_chunk_at = None
    events, event_name = [], None
    with client.stream("POST", "/tickets/reply-suggestion", json=ticket) as response:
        if response.headers.get("content-type", "").startswith("application/json"):
            response.read()
            return {"status": response.status_code, "json": response.json(),
                    "total": time.perf_counter() - started}
        for line in response.iter_lines():
            if line.startswith("event: "):
                event_name = line[len("event: "):]
            elif line.startswith("data: "):
                data = json.loads(line[len("data: "):])
                if event_name is None and first_chunk_at is None:
                    first_chunk_at = time.perf_counter() - started
                events.append((event_name or "message", data))
                event_name = None
        return {"status": response.status_code, "content_type": response.headers["content-type"],
                "events": events, "first_chunk": first_chunk_at, "total": time.perf_counter() - started}


def wait_report(client: httpx.Client, location: str, limit: float) -> tuple[httpx.Response, list[dict], float]:
    """Consulta o status até 303 ou failed (ou estourar o limite). Devolve a última resposta e o histórico."""
    started = time.perf_counter()
    history = []
    while True:
        response = client.get(location, follow_redirects=False)
        assert response.status_code != 504
        if response.status_code == 303:
            return response, history, time.perf_counter() - started
        body = response.json()
        history.append(body)
        if body["state"] == "failed" or time.perf_counter() - started > limit:
            return response, history, time.perf_counter() - started
        time.sleep(1)
