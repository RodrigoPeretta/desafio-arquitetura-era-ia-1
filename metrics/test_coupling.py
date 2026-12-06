"""Testes do script de métrica contra a régua do requisito 3 (casos que a v1 não exercita)."""

import textwrap
from pathlib import Path

from coupling import measure


def build(tmp_path: Path, files: dict[str, str]) -> Path:
    root = tmp_path / "helpdesk"
    for rel, source in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(source), encoding="utf-8")
    return root


def as_dict(rows):
    return {r.component: (r.ca, r.ce, r.i, r.a, r.d) for r in rows}


def test_regua_com_subpacotes_imports_relativos_e_absolutos(tmp_path):
    root = build(tmp_path, {
        "__init__.py": "",
        "ports.py": """
            import abc
            from typing import Protocol
            class Gateway(Protocol): ...
            class Store(abc.ABC): ...
            class Value: ...
        """,
        "adapters/__init__.py": "from .gateway import HttpGateway",
        "adapters/gateway.py": """
            import httpx
            from ..ports import Gateway
            from helpdesk import config
            class HttpGateway: ...
        """,
        "config.py": "import os",
        "features/__init__.py": "",
        "features/classification.py": """
            from helpdesk.ports import Gateway
            from .. import ports
            import helpdesk.config
        """,
        "main.py": """
            from .adapters import gateway
            from .features import classification
            from . import adapters  # pacote (__init__) não é componente
        """,
    })
    m = as_dict(measure(root))
    assert set(m) == {"ports", "adapters.gateway", "config", "features.classification", "main"}
    # ports: importado por adapters.gateway e features.classification; 2 de 3 classes abstratas.
    assert m["ports"] == (2, 0, 0.0, 0.67, 0.33)
    assert m["adapters.gateway"] == (1, 2, 0.67, 0.0, 0.33)
    assert m["config"] == (2, 0, 0.0, 0.0, 1.0)
    assert m["features.classification"] == (1, 2, 0.67, 0.0, 0.33)
    assert m["main"] == (0, 2, 1.0, 0.0, 0.0)


def test_modulo_isolado_e_protocol_generico(tmp_path):
    root = build(tmp_path, {
        "solo.py": """
            from typing import Protocol, TypeVar
            T = TypeVar("T")
            class Repo(Protocol[T]): ...
        """,
    })
    assert as_dict(measure(root))["solo"] == (0, 0, 0.0, 1.0, 0.0)
