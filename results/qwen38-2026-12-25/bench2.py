import json, sys, time, urllib.request, random, string

BASE = "http://127.0.0.1:8095"
KEY = "x"
MODEL = "qwen3.8-flash-next-q2_0"
SENT = (
    "В зимнем утре над заснеженной деревней медленно поднимается солнце, освещая крыши домов и верхушки деревьев. "
    "Река ещё спит подо льдом, и только вдалеке слышен звонкий смех детей. "
) * 3


def post(messages, max_tokens=1, extra=None, timeout=900):
    body = {
        "model": MODEL,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": 0.0,
        "top_p": 1.0,
        "stream": False,
        "chat_template_kwargs": {"enable_thinking": False},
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
        raw = r.read()
    dt = time.time() - t0
    d = json.loads(raw)
    return dt, d


def prompt_of_tokens(ntok):
    # roughly 2.2 tokens per Russian word; use random nonce prefix to defeat cache
    nonce = "".join(random.choices(string.ascii_lowercase + string.digits, k=12))
    text = nonce + " " + " ".join(["слово"] * int(ntok * 0.45))
    # build more natural: repeat sentence to target; calibrate with token count expected ~ ntok
    s = nonce + " " + SENT * max(1, int(ntok / 95))
    return s


if __name__ == "__main__":
    kind = sys.argv[1] if len(sys.argv) > 1 else "decode"
    if kind == "decode":
        n = int(sys.argv[2]) if len(sys.argv) > 2 else 128
        for i in range(3):
            dt, d = post(
                [
                    {
                        "role": "user",
                        "content": "Напиши короткий абзац о зимнем утре в деревне.",
                    }
                ],
                max_tokens=n,
            )
            t = d.get("timings", {})
            print(
                f"decode run{i}: wall={dt:.2f}s prompt_n={t.get('prompt_n')} prompt_tps={t.get('prompt_per_second')} pred_n={t.get('predicted_n')} pred_tps={t.get('predicted_per_second')} draft_n={t.get('draft_n')} accepted={t.get('draft_n_accepted')} cache_n={t.get('cache_n')} usage={d.get('usage')}"
            )
        print(
            "sample:",
            (d["choices"][0]["message"].get("content") or "")[:120].replace("\n", " "),
        )
    elif kind == "prefill":
        n = int(sys.argv[2]) if len(sys.argv) > 2 else 4096
        prompt = prompt_of_tokens(n)
        dt, d = post(
            [
                {
                    "role": "user",
                    "content": prompt + "\nОтветь одним словом: да или нет?",
                }
            ],
            max_tokens=1,
        )
        t = d.get("timings", {})
        print(
            f"prefill target={n}: wall={dt:.2f}s prompt_n={t.get('prompt_n')} prompt_tps={t.get('prompt_per_second')} prompt_ms={t.get('prompt_ms')} pred_n={t.get('predicted_n')} cache_n={t.get('cache_n')} usage={d.get('usage')}"
        )
    elif kind == "longdecode":
        n = int(sys.argv[2]) if len(sys.argv) > 2 else 4096
        gen = int(sys.argv[3]) if len(sys.argv) > 3 else 64
        prompt = prompt_of_tokens(n)
        dt, d = post(
            [
                {
                    "role": "user",
                    "content": prompt + "\nНапиши короткий абзац на эту тему.",
                }
            ],
            max_tokens=gen,
        )
        t = d.get("timings", {})
        print(
            f"longdecode ctx~{n} gen={gen}: wall={dt:.2f}s prompt_n={t.get('prompt_n')} prompt_tps={t.get('prompt_per_second')} pred_n={t.get('predicted_n')} pred_tps={t.get('predicted_per_second')} draft_n={t.get('draft_n')} accepted={t.get('draft_n_accepted')} cache_n={t.get('cache_n')}"
        )
