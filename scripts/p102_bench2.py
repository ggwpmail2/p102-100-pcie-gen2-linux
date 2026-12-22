#!/usr/bin/env python3
"""Qwen4 Q4 on P102-100: 4k/32k prefill+decode bench.
Usage: p102_bench2.py LABEL [PORT] [W4] [W32]"""

import json, os, random, sys, time, urllib.request

label = sys.argv[1] if len(sys.argv) > 1 else "run"
port = int(sys.argv[2]) if len(sys.argv) > 2 else 8090
W4 = int(sys.argv[3]) if len(sys.argv) > 3 else 2050
W32 = int(sys.argv[4]) if len(sys.argv) > 4 else 14000
url = f"http://127.0.0.1:{port}/v1/chat/completions"
model = os.environ.get("M", "qwen4-q4")
W = (
    "система модель токен память кэш карта слой эксперт запрос ответ сервер порт "
    "файл поток данные задача проект встреча решение вопрос очередь контекст"
).split()


def make_text(words, seed=7):
    r = random.Random(seed)
    return " ".join(r.choice(W) for _ in range(words))


def ask(name, prompt, max_tokens, temperature=0.0, thinking=False):
    body = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": temperature,
        "chat_template_kwargs": {"enable_thinking": thinking},
    }
    headers = {"Content-Type": "application/json"}
    key = os.environ.get("KEY")
    if key:
        headers["Authorization"] = "Bearer " + key
    req = urllib.request.Request(url, json.dumps(body).encode(), headers)
    t0 = time.time()
    try:
        resp = json.load(urllib.request.urlopen(req, timeout=1800))
    except Exception as e:
        print(f"{name}: ERROR {e}", flush=True)
        return {"name": name, "error": str(e)}
    wall = time.time() - t0
    tm = resp.get("timings") or {}
    row = {
        "name": name,
        "wall_s": round(wall, 2),
        "prompt_n": tm.get("prompt_n"),
        "prompt_per_second": round(tm.get("prompt_per_second", 0), 1),
        "predicted_n": tm.get("predicted_n"),
        "predicted_per_second": round(tm.get("predicted_per_second", 0), 1),
        "draft_n": tm.get("draft_n"),
        "draft_n_accepted": tm.get("draft_n_accepted"),
        "cache_n": tm.get("cache_n"),
        "usage": resp.get("usage"),
    }
    print(
        f"{name}: prompt {row['prompt_n']} tok @ {row['prompt_per_second']} t/s; "
        f"gen {row['predicted_n']} tok @ {row['predicted_per_second']} t/s; "
        f"draft {row['draft_n_accepted']}/{row['draft_n']}; wall {row['wall_s']}s",
        flush=True,
    )
    return row


p4 = make_text(W4, 11)
p32 = make_text(W32, 33)
q = "\n\nОтветь на русском подробно: о чём этот текст? Минимум 200 слов."
q_short = "\n\nОдним словом: готово?"

results = []
ask("warmup", "Ответь одним словом: готово?", 8)
results.append(
    ask(
        "decode_short",
        "Объясни подробно, как устроена MoE-модель, на русском. Минимум 400 слов.",
        200,
        0.7,
    )
)
results.append(ask("prefill_4k", p4 + q_short, 8))
results.append(ask("decode_4k", p4 + q, 200, 0.7))
results.append(ask("prefill_32k", p32 + q_short, 8))
results.append(ask("decode_32k", p32 + q, 200, 0.7))
out = {
    "label": label,
    "model": model,
    "port": port,
    "W4": W4,
    "W32": W32,
    "ts": time.strftime("%F %T"),
    "results": results,
}
path = f"/root/p102_bench2_{label}.json"
open(path, "w").write(json.dumps(out, ensure_ascii=False, indent=2))
print("saved", path)
