import json, os, subprocess, sys, time, urllib.request, random, string

sys.path.insert(0, "/root/qwen38")
import bench2

BASE_CFG = "/root/qwen38/mtp.json"
OUTDIR = "/root/qwen38/logs"
os.makedirs(OUTDIR, exist_ok=True)
RESULTS = "/root/qwen38/sweep_results.jsonl"


def set_flag(args, flag, val=None):
    # remove existing flag and its value if any (assume one value for non-bool)
    i = 0
    while i < len(args):
        if args[i] == flag:
            del args[i]
            if val is not None and i < len(args) and not args[i].startswith("--"):
                del args[i]
            continue
        i += 1
    if val is not None:
        args.extend([flag, str(val)])
    else:
        args.append(flag)


def apply_variant(name, args, base):
    c = json.loads(json.dumps(base))
    c["args"] = list(args)
    env = c.get("env") or {}
    if name == "prefill16k":
        set_flag(c["args"], "--prefill", "auto:16384")
    elif name == "prefill4k":
        set_flag(c["args"], "--prefill", "4096")
    elif name == "reserve256":
        set_flag(c["args"], "--vram-reserve-mib", "256")
    elif name == "reserve400":
        set_flag(c["args"], "--vram-reserve-mib", "400")
    elif name == "spec3":
        set_flag(c["args"], "--spec", "3")
    elif name == "specminp07":
        set_flag(c["args"], "--spec-min-p", "0.7")
    elif name == "pcie02":
        set_flag(c["args"], "--pcie-frac", "0.2")
    elif name == "pcie035":
        set_flag(c["args"], "--pcie-frac", "0.35")
    elif name == "pcie00":
        set_flag(c["args"], "--pcie-frac", "0.0")
    elif name == "mtpq4":
        set_flag(c["args"], "--mtp-q4", "all")
        set_flag(c["args"], "--mtp-hnorm", "stream")
    elif name == "trimstage":
        set_flag(c["args"], "--trim-stage-weights", None)
    elif name == "cpushare0":
        env["STRATA_PREFILL_CPU_SHARE"] = "0"
    elif name == "cpushare1":
        env["STRATA_PREFILL_CPU_SHARE"] = "1"
    elif name == "kva1":
        env["STRATA_KVA"] = "1"
    elif name == "kvq40":
        set_flag(c["args"], "--kv", "q4_0")
    elif name == "reserve256_kva1":
        set_flag(c["args"], "--vram-reserve-mib", "256")
        env["STRATA_KVA"] = "1"
    if env:
        c["env"] = env
    return c


def start_variant(name, cfg):
    cfg["log"] = f"{OUTDIR}/{name}.log"
    out = f"{OUTDIR}/{name}.out"
    cp = f"/root/qwen38/var_{name}.json"
    json.dump(cfg, open(cp, "w"), indent=2)
    t0 = time.time()
    p = subprocess.run(
        ["/root/qwen38/srv.sh", "start", cp, out, "8095"],
        capture_output=True,
        text=True,
        timeout=300,
    )
    return p, time.time() - t0, cp, out


def measure():
    # decode: 2 runs of 128 tokens, Russian chat
    res = {"decodes": [], "prefills": []}
    for i in range(2):
        dt, d = bench2.post(
            [
                {
                    "role": "user",
                    "content": "Напиши короткий абзац о зимнем утре в деревне.",
                }
            ],
            max_tokens=128,
        )
        t = d.get("timings", {})
        res["decodes"].append(
            {
                "wall": round(dt, 3),
                "pred": t.get("predicted_per_second"),
                "pred_n": t.get("predicted_n"),
                "draft_n": t.get("draft_n"),
                "acc": t.get("draft_n_accepted"),
                "ptps": t.get("prompt_per_second"),
                "pn": t.get("prompt_n"),
                "cache_n": t.get("cache_n"),
            }
        )
    # prefill: ~6737 tokens, max_tokens 1
    for target in (4096,):
        prompt = bench2.prompt_of_tokens(target)
        dt, d = bench2.post(
            [
                {
                    "role": "user",
                    "content": prompt + "\nОтветь одним словом: да или нет?",
                }
            ],
            max_tokens=1,
        )
        t = d.get("timings", {})
        res["prefills"].append(
            {
                "wall": round(dt, 2),
                "ptps": t.get("prompt_per_second"),
                "pn": t.get("prompt_n"),
                "pms": t.get("prompt_ms"),
            }
        )
    return res


def main():
    names = sys.argv[1:] or [
        "baseline",
        "prefill16k",
        "reserve256",
        "spec3",
        "specminp07",
        "pcie02",
        "pcie035",
        "mtpq4",
        "trimstage",
        "cpushare0",
        "kva1",
    ]
    base = json.load(open(BASE_CFG))
    for name in names:
        args = list(base["args"])
        cfg = apply_variant(name, args, base)
        print(f"=== {name}", flush=True)
        p, dur, cp, out = start_variant(name, cfg)
        rec = {
            "name": name,
            "start_sec": round(dur, 1),
            "start_rc": p.returncode,
            "start_out": p.stdout.strip()[-500:],
            "start_err": p.stderr.strip()[-200:],
        }
        if p.returncode == 0:
            try:
                rec.update(measure())
            except Exception as e:
                rec["bench_error"] = repr(e)
        else:
            rec["out_tail"] = open(out).read()[-1200:] if os.path.exists(out) else ""
        with open(RESULTS, "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(
            json.dumps(
                {k: v for k, v in rec.items() if k not in ("start_err",)},
                ensure_ascii=False,
            )[:900],
            flush=True,
        )


if __name__ == "__main__":
    main()
