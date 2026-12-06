"""Cria as chaves virtuais do gateway sem passo manual (idempotente).

Roda dentro do container do gateway, depois que o proxy responde. As chaves (gateway/keys.json) têm valor fixo,
vindo do ambiente, para que a aplicação e o roteiro de governança as conheçam de antemão.
Se a chave já existe (reinício do gateway com o banco preservado), ela é mantida como está.
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:4000"
MASTER = os.environ["LITELLM_MASTER_KEY"]
READY_FLAG = "/tmp/keys-ready"

KEYS_FILE = os.environ.get("GATEWAY_KEYS_FILE", "/gateway/keys.json")


def load_keys() -> list[dict]:
    """Lê gateway/keys.json; o valor de cada chave vem da variável de ambiente indicada em key_env."""
    with open(KEYS_FILE, encoding="utf-8") as file:
        specs = json.load(file)
    keys = []
    for spec in specs:
        spec = dict(spec)
        spec["key"] = os.environ[spec.pop("key_env")]
        keys.append(spec)
    return keys


def request(method: str, path: str, body: dict | None = None) -> tuple[int, dict | str]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{BASE}{path}", data=data, method=method, headers={
        "Authorization": f"Bearer {MASTER}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw = resp.read().decode()
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as err:
        return err.code, err.read().decode()
    except (urllib.error.URLError, ConnectionError, TimeoutError) as err:
        return 0, str(err)


def wait_ready() -> None:
    for _ in range(180):
        status, _ = request("GET", "/health/readiness")
        if status == 200:
            return
        time.sleep(1)
    sys.exit("gateway não ficou pronto em 180 s")


def ensure(key: dict) -> None:
    status, _ = request("GET", f"/key/info?key={key['key']}")
    if status == 200:
        print(f"[bootstrap] chave {key['key_alias']} já existe")
        return
    status, body = request("POST", "/key/generate", key)
    if status != 200:
        sys.exit(f"[bootstrap] falha ao criar {key['key_alias']}: {status} {body}")
    print(f"[bootstrap] chave {key['key_alias']} criada")


def main() -> None:
    wait_ready()
    for key in load_keys():
        ensure(key)
    open(READY_FLAG, "w").close()
    print("[bootstrap] chaves prontas")


if __name__ == "__main__":
    main()
