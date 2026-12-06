"""Configuração da suíte de caracterização.

A suíte exercita a aplicação pela API HTTP, através da borda (http://localhost:8000),
com o compose no ar. Ela fixa o comportamento observado na tag v1-coupled.
"""

import json
import os
from pathlib import Path

import httpx
import pytest

BASE_URL = os.environ.get("HELPDESK_URL", "http://localhost:8000")
PROVIDER_URL = os.environ.get("PROVIDER_URL", "http://localhost:8090")
SNAPSHOTS = Path(__file__).parent / "snapshots"


@pytest.fixture(scope="session", autouse=True)
def provider_normal():
    """Garante o provider simulado no modo normal antes da suíte (o comportamento fixado é o do modo normal)."""
    httpx.post(f"{PROVIDER_URL}/admin/reset", timeout=10).raise_for_status()
    yield


@pytest.fixture(scope="session")
def client():
    # A borda corta em 30 s; o timeout do cliente fica acima para que um 504 apareça como falha do teste.
    with httpx.Client(base_url=BASE_URL, timeout=60) as c:
        yield c


def snapshot(name: str):
    return json.loads((SNAPSHOTS / name).read_text(encoding="utf-8"))
