"""Fluxos de chamada (requisito 6), com o provider no modo normal."""

import json
import time

from .conftest import SNAPSHOTS, TICKET, stream_suggestion, wait_report


def test_f1_sincrono_em_ate_3s(client, provider):
    started = time.perf_counter()
    response = client.post("/tickets/classification", json=TICKET)
    elapsed = time.perf_counter() - started
    assert response.status_code == 200
    assert response.json() == {"ticket_id": "TK-00042", "category": "delivery", "priority": "high"}
    assert elapsed <= 3


def test_f2_streaming_primeiro_trecho_em_ate_1_5s(client, provider):
    result = stream_suggestion(client)
    assert result["status"] == 200
    assert result["content_type"].startswith("text/event-stream")
    assert result["first_chunk"] <= 1.5
    assert result["first_chunk"] < result["total"] / 2
    *chunks, last = result["events"]
    assert all(name == "message" and set(data) == {"chunk"} for name, data in chunks)
    assert last == ("end", {"ticket_id": "TK-00042"})


def test_f2_texto_do_stream_e_o_mesmo_da_v1(client, provider):
    """O modo de entrega mudou; o conteúdo não: os trechos somados dão a sugestão fixada na v1."""
    case = json.loads((SNAPSHOTS / "reply_suggestion.json").read_text(encoding="utf-8"))[0]
    result = stream_suggestion(client, case["request"])
    text = "".join(data["chunk"] for name, data in result["events"] if name == "message")
    assert text == case["response"]["suggestion"]


def test_f3_assincrono_mes_inteiro(client, provider):
    started = time.perf_counter()
    response = client.post("/reports/topics", json={"start": "2026-08-01", "end": "2026-08-31"})
    accepted_in = time.perf_counter() - started
    assert response.status_code == 202
    assert accepted_in <= 1
    location = response.headers["Location"]
    assert location.startswith("/reports/topics/status/")
    assert int(response.headers["Retry-After"]) > 0

    final, history, _ = wait_report(client, location, limit=120)
    assert final.status_code == 303, history[-1:]
    assert all(h["state"] in {"pending", "running"} for h in history)
    assert any("progress" in h for h in history)

    report = client.get(final.headers["Location"])
    assert report.status_code == 200
    body = report.json()
    assert body["total_tickets"] == 5000
    assert sum(t["count"] for t in body["topics"]) == 5000
    topics_calls = [c for c in provider.calls() if c["task"] == "topics" and c["status"] == 200]
    assert len(topics_calls) == 34  # 5000 tickets em lotes de 150


def test_f3_status_desconhecido_responde_404(client):
    assert client.get("/reports/topics/status/nao-existe").status_code == 404
