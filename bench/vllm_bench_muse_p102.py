import json, os, random, sys, time, urllib.request

port = int(os.environ.get("PORT", "8093"))
model = os.environ.get("M", "muse-glimmer")
label = os.environ.get("LABEL", "vllm_muse")
url = f"http://127.0.0.1:{port}/v1/chat/completions"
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
        "stream": True,
        "stream_options": {"include_usage": True},
        "chat_template_kwargs": {"enable_thinking": thinking},
    }
    req = urllib.request.Request(
        url, json.dumps(body).encode(), {"Content-Type": "application/json"}
    )
    t0 = time.time()
    t_first = None
    t_last = None
    usage = None
    n_chunks = 0
    got_reasoning = 0
    got_content = 0
    try:
        with urllib.request.urlopen(req, timeout=1800) as resp:
            for raw in resp:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data: "):
                    continue
                data = line[6:]
                if data == "[DONE]":
                    break
                try:
                    j = json.loads(data)
                except Exception:
                    continue
                if j.get("usage"):
                    usage = j["usage"]
                for ch in j.get("choices") or []:
                    d = ch.get("delta") or {}
                    txt = (
                        d.get("content")
                        or d.get("reasoning_content")
                        or d.get("reasoning")
                    )
                    if txt:
                        t_last = time.time()
                        if t_first is None:
                            t_first = t_last
                        n_chunks += 1
                        if d.get("content"):
                            got_content += len(d["content"])
                        if d.get("reasoning_content") or d.get("reasoning"):
                            got_reasoning += 1
    except Exception as e:
        print(f"{name}: ERROR {e}", flush=True)
        return {"name": name, "error": str(e)}
    t_end = time.time()
    wall = t_end - t0
    usage = usage or {}
    pt = usage.get("prompt_tokens")
    ct = usage.get("completion_tokens")
    ttft = (t_first or t_end) - t0
    dec_t = max(t_end - (t_first or t_end), 1e-6)
    prefill_tps = (pt / ttft) if (pt and ttft) else None
    decode_tps = ((ct - 1) / dec_t) if (ct and ct > 1) else None
    row = {
        "name": name,
        "wall_s": round(wall, 2),
        "ttft_s": round(ttft, 2),
        "prompt_n": pt,
        "prompt_per_second": round(prefill_tps, 1) if prefill_tps else None,
        "predicted_n": ct,
        "predicted_per_second": round(decode_tps, 2) if decode_tps else None,
        "chunks": n_chunks,
        "usage": usage,
        "got_content_chars": got_content,
        "got_reasoning_chunks": got_reasoning,
    }
    print(
        f"{name}: prompt {pt} tok, TTFT {ttft:.2f}s (~{row['prompt_per_second']} t/s); "
        f"gen {ct} tok, decode {row['predicted_per_second']} t/s; wall {wall:.1f}s; "
        f"reasoning_chunks {got_reasoning}",
        flush=True,
    )
    return row


p4 = make_text(2050, 11)
p15 = make_text(14000, 33)
q = "\n\nОтветь на русском подробно: о чём этот текст? Минимум 200 слов."
q_short = "\n\nОдним словом: готово?"

results = []
results.append(ask("warmup", "Ответь одним словом: готово?", 8))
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
results.append(ask("prefill_15k", p15 + q_short, 8))
results.append(ask("decode_15k", p15 + q, 200, 0.7))

out = {
    "label": label,
    "model": model,
    "port": port,
    "ts": time.strftime("%F %T"),
    "results": results,
}
path = f"/root/{label}.json"
open(path, "w").write(json.dumps(out, ensure_ascii=False, indent=2))
print("saved", path)
