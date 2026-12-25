import sys

sys.path.insert(0, "/root/qwen38")
import bench2

label = sys.argv[1] if len(sys.argv) > 1 else "run"
bench2.post([{"role": "user", "content": "Привет, ответь коротко."}], max_tokens=16)
ds = []
acc = []
for i in range(3):
    dt, d = bench2.post(
        [{"role": "user", "content": "Напиши короткий абзац о зимнем утре в деревне."}],
        max_tokens=192,
    )
    t = d.get("timings", {})
    ds.append(t.get("predicted_per_second"))
    acc.append("%s/%s" % (t.get("draft_n_accepted"), t.get("draft_n")))
p = bench2.prompt_of_tokens(4096)
dt, d = bench2.post(
    [{"role": "user", "content": p + "\nОтветь одним словом: да или нет?"}],
    max_tokens=1,
)
t = d.get("timings", {})
pre = t.get("prompt_per_second")
print(
    "%s dec=%s pre=%s acc=%s"
    % (
        label,
        ",".join("%.1f" % x for x in ds if x),
        ("%.1f" % pre if pre else "None"),
        ",".join(acc),
    )
)
