import sys, json, statistics, time

sys.path.insert(0, "/root/qwen38")
import bench2

label = sys.argv[1] if len(sys.argv) > 1 else "run"
bench2.post([{"role": "user", "content": "Привет, ответь коротко."}], max_tokens=16)
dec = []
for i in range(3):
    dt, d = bench2.post(
        [{"role": "user", "content": "Напиши короткий абзац о зимнем утре в деревне."}],
        max_tokens=192,
    )
    t = d.get("timings", {})
    dec.append(
        {
            "pred": t.get("predicted_per_second"),
            "draft_n": t.get("draft_n"),
            "acc": t.get("draft_n_accepted"),
            "wall": round(dt, 2),
        }
    )
p = bench2.prompt_of_tokens(4096)
dt, d = bench2.post(
    [{"role": "user", "content": p + "\nОтветь одним словом: да или нет?"}],
    max_tokens=1,
)
t = d.get("timings", {})
pre = {
    "ptps": t.get("prompt_per_second"),
    "pn": t.get("prompt_n"),
    "wall": round(dt, 2),
}
print(label, json.dumps({"decode": dec, "prefill": pre}, ensure_ascii=False))
