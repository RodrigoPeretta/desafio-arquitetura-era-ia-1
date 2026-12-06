"""Compara large x mini nas tarefas classify/extract (e uma amostra de suggest/topics) direto no provider-fake."""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import urllib.request

BASE = "http://localhost:8090"
N = int(sys.argv[2]) if len(sys.argv) > 2 else 80
TICKETS = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8")][:N]


def call(model, task, content):
    if model.startswith("gpt"):
        url = f"{BASE}/openai/v1/chat/completions"
        body = {"model": model, "messages": [{"role": "user", "content": f"TASK: {task}\n{content}"}]}
        headers = {"Authorization": "Bearer sk-fake-openai-0001"}
    else:
        url = f"{BASE}/anthropic/v1/messages"
        body = {"model": model, "max_tokens": 2000, "messages": [{"role": "user", "content": f"TASK: {task}\n{content}"}]}
        headers = {"x-api-key": "sk-ant-fake-0001", "anthropic-version": "2023-06-01"}
    req = urllib.request.Request(url, json.dumps(body).encode(), {**headers, "Content-Type": "application/json"})
    t = time.time()
    data = json.loads(urllib.request.urlopen(req, timeout=120).read())
    dt = time.time() - t
    text = data["choices"][0]["message"]["content"] if model.startswith("gpt") else data["content"][0]["text"]
    return text, dt


def compare(task, large, mini):
    with ThreadPoolExecutor(40) as ex:
        L = list(ex.map(lambda t: call(large, task, t["text"]), TICKETS))
        M = list(ex.map(lambda t: call(mini, task, t["text"]), TICKETS))
    diffs = [(t["id"], t["text"], l[0], m[0]) for t, l, m in zip(TICKETS, L, M) if json.loads(l[0]) != json.loads(m[0])]
    print(f"\n=== {task}: {large} x {mini} | {len(diffs)}/{len(TICKETS)} divergem "
          f"| lat média large {sum(x[1] for x in L)/len(L):.2f}s mini {sum(x[1] for x in M)/len(M):.2f}s")
    for d in diffs[:8]:
        print(f"  {d[0]}: {d[1][:110]}\n    large={d[2]}\n    mini ={d[3]}")
    return diffs


for task in ("classify", "extract"):
    for large, mini in (("gpt-fake-large", "gpt-fake-mini"), ("claude-fake-large", "claude-fake-mini")):
        compare(task, large, mini)

# large openai x large anthropic devem ser idênticos
with ThreadPoolExecutor(40) as ex:
    a = list(ex.map(lambda t: call("gpt-fake-large", "extract", t["text"])[0], TICKETS[:20]))
    b = list(ex.map(lambda t: call("claude-fake-large", "extract", t["text"])[0], TICKETS[:20]))
print("\nlarge openai == large anthropic (extract, 20):", a == b)

# suggest: um ticket, large x mini
for m in ("claude-fake-large", "claude-fake-mini"):
    text, dt = call(m, "suggest", TICKETS[0]["text"])
    print(f"\n=== suggest {m} ({dt:.1f}s, {len(text)} chars):\n{text[:300]}...")

# topics: um lote de 150
content = "\n".join(f"[{t['id']}] {t['text']}" for t in [json.loads(l) for l in open(sys.argv[1], encoding='utf-8')][:150])
for m in ("claude-fake-large", "claude-fake-mini"):
    text, dt = call(m, "topics", content)
    print(f"\n=== topics {m} ({dt:.1f}s): {text[:600]}")
