#!/bin/sh
# Sobe o LiteLLM Proxy e, em seguida, cria as chaves virtuais (gateway/keys.json) sem passo manual.
# O healthcheck do serviço só fica verde depois que as chaves existem (/tmp/keys-ready).
set -e
rm -f /tmp/keys-ready
litellm --config /gateway/config.yaml --port 4000 &
PROXY_PID=$!
python /gateway/bootstrap_keys.py || { kill "$PROXY_PID"; exit 1; }
wait "$PROXY_PID"
