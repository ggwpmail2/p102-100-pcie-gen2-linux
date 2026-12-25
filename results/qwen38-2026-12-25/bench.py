import json, sys, time, urllib.request, statistics, random, string

BASE = "http://127.0.0.1:8095"
KEY = "x"
MODEL = "qwen3.8-flash-next-q2_0"


def call_stream(messages, max_tokens=128, extra=None, timeout=600):
    body = {
        "model": MODEL,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": 0.0,
        "top_p": 1.0,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    if extra:
        body.update(extra)
    req = urllib.request.Request(
        BASE + "/v1/chat/completions",
        method="POST",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + KEY},
    )
    t0 = time.time()
    first = None
    last = None
    content = []
    reasoning = []
    usage = None
    n_delta = 0
    with urllib.request.urlopen(req, timeout=timeout) as r:
        for raw in r:
            if not raw.startswith(b"data: "):
                continue
            data = raw[6:].strip()
            if data == b"[DONE]":
                break
            d = json.loads(data)
            if d.get("usage"):
                usage = d["usage"]
            ch = d.get("choices") or []
            if not ch:
                continue
            delta = ch[0].get("delta") or {}
            c = delta.get("content")
            rc = delta.get("reasoning_content")
            if c:
                content.append(c)
                n_delta += 1
                if first is None:
                    first = time.time() - t0
                last = time.time() - t0
            if rc:
                reasoning.append(rc)
                if first is None:
                    first = time.time() - t0
                last = time.time() - t0
            if ch[0].get("finish_reason"):
                fin = ch[0]["finish_reason"]
    total = time.time() - t0
    return {
        "total": total,
        "ttft": first,
        "last": last,
        "n_delta": n_delta,
        "content": "".join(content),
        "reasoning": "".join(reasoning),
        "usage": usage,
        "finish": fin if "fin" in locals() else None,
    }


def call_nonstream(messages, max_tokens=1, extra=None, timeout=600):
    body = {
        "model": MODEL,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": 0.0,
        "stream": False,
    }
    if extra:
        body.update(extra)
    req = urllib.request.Request(
        BASE + "/v1/chat/completions",
        method="POST",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + KEY},
    )
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.loads(r.read())
    return time.time() - t0, d


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "short"
    if mode == "thinkoff":
        dt = call_nonstream(
            [{"role": "user", "content": "Скажи привет одним словом"}],
            max_tokens=16,
            extra={"chat_template_kwargs": {"enable_thinking": False}},
        )
        print(json.dumps(dt[1], ensure_ascii=False)[:1200])
    elif mode == "short":
        for i in range(3):
            r = call_stream(
                [
                    {
                        "role": "user",
                        "content": "Напиши короткий абзац о зимнем утре в деревне.",
                    }
                ],
                max_tokens=128,
                extra={"chat_template_kwargs": {"enable_thinking": False}},
            )
            u = r["usage"] or {}
            n = u.get("completion_tokens", r["n_delta"])
            dec = (
                (n - 1) / (r["last"] - r["ttft"])
                if r["ttft"] and r["last"] and r["last"] > r["ttft"]
                else None
            )
            print(
                f"run{i}: ttft={r['ttft']:.3f}s total={r['total']:.3f}s n={n} delta={r['n_delta']} decode={dec:.2f} t/s usage={u} finish={r['finish']} content={r['content'][:80]!r}"
            )
    elif mode == "prompt":
        # build long prompt of approx target tokens: use repeated lorem russian; test max_tokens=1
        ntok = int(sys.argv[2]) if len(sys.argv) > 2 else 4096
        words = (
            "В зимнем утре над заснеженной деревней медленно поднимается солнце, освещая крыши домов и верхушки деревьев. "
            "Река ещё спит подо льдом, и только вдалеке слышен звонкий смех детей. "
        )
        # ~30 tokens per sentence; replicate
        text = (words * ((ntok // 30) + 2))[:tok_est]
        r = call_stream(
            [{"role": "user", "content": text + "\nОтветь одним словом: сколько?"}],
            max_tokens=2,
            extra={"chat_template_kwargs": {"enable_thinking": False}},
        )
        print(
            {k: r[k] for k in ("total", "ttft", "n_delta", "usage", "finish")},
            "content=",
            r["content"][:100],
        )
