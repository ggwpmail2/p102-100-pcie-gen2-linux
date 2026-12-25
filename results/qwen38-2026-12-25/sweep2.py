import json, os, subprocess, sys, time, statistics

sys.path.insert(0, "/root/qwen38")
import bench2

BASE_CFG = "/root/qwen38/mtp.json"
OUTDIR = "/root/qwen38/logs2"
os.makedirs(OUTDIR, exist_ok=True)
RESULTS = "/root/qwen38/sweep2_results.jsonl"


def set_flag(args, flag, val=None):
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


def apply_variant(name, c):
    env = c.setdefault("env", {})
    if name == "i8grid":
        env["STRATA_I8_PASCAL_GRID"] = "1"
    elif name == "q2bit":
        env["STRATA_Q2_BITPLANE"] = "1"
    elif name == "l3pf":
        env["STRATA_L3_PF"] = "1"
    elif name == "cpushare_max":
        env["STRATA_PREFILL_CPU_SHARE_MAX"] = "8192"
        env["STRATA_PREFILL_CPU_SHARE_NT"] = "32"
    elif name == "cpushare1max":
        env["STRATA_PREFILL_CPU_SHARE"] = "1"
        env["STRATA_PREFILL_CPU_SHARE_MAX"] = "8192"
        env["STRATA_PREFILL_CPU_SHARE_NT"] = "32"
    elif name == "mtpq4":
        set_flag(c["args"], "--mtp-q4", "all")
        set_flag(c["args"], "--mtp-hnorm", "stream")
    elif name == "spec3":
        set_flag(c["args"], "--spec", "3")
    elif name == "routeprior":
        env["STRATA_ROUTE_PRIOR"] = "1.5"
    elif name == "reserve256_spec3_mtpq4":
        set_flag(c["args"], "--vram-reserve-mib", "256")
        set_flag(c["args"], "--spec", "3")
        set_flag(c["args"], "--mtp-q4", "all")
        set_flag(c["args"], "--mtp-hnorm", "stream")
    elif name == "kvq40":
        set_flag(c["args"], "--kv", "q4_0")
    elif name == "kvgrow":
        set_flag(c["args"], "--kv-grow", None)
    elif name == "hostc":
        set_flag(c["args"], "--host-core", "last")
    elif name == "pool19":
        set_flag(c["args"], "--pool-workers", "19")
    elif name == "pool12":
        set_flag(c["args"], "--pool-workers", "12")
    elif name == "preshare_pf4k":
        env["STRATA_PREFILL_CPU_SHARE_MAX"] = "8192"
        env["STRATA_PREFILL_CPU_SHARE_NT"] = "32"
    return c


def start_variant(name, cfg):
    cfg["log"] = f"{OUTDIR}/{name}.log"
    out = f"{OUTDIR}/{name}.out"
    cp = f"/root/qwen38/var2_{name}.json"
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
    res = {"decodes": [], "prefills": []}
    # warmup
    bench2.post([{"role": "user", "content": "Привет, ответь коротко."}], max_tokens=16)
    for i in range(3):
        dt, d = bench2.post(
            [
                {
                    "role": "user",
                    "content": "Напиши короткий абзац о зимнем утре в деревне.",
                }
            ],
            max_tokens=192,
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
    # prefill
    prompt = bench2.prompt_of_tokens(4096)
    dt, d = bench2.post(
        [{"role": "user", "content": prompt + "\nОтветь одним словом: да или нет?"}],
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
        "i8grid",
        "q2bit",
        "l3pf",
        "cpushare_max",
        "cpushare1max",
        "mtpq4",
        "spec3",
        "routeprior",
    ]
    base = json.load(open(BASE_CFG))
    for name in names:
        cfg = apply_variant(name, json.loads(json.dumps(base)))
        print(f"=== {name}", flush=True)
        p, dur, cp, out = start_variant(name, cfg)
        rec = {
            "name": name,
            "start_sec": round(dur, 1),
            "start_rc": p.returncode,
            "start_out": p.stdout.strip()[-300:],
        }
        if p.returncode == 0:
            try:
                rec.update(measure())
                ds = [x["pred"] for x in rec["decodes"] if x["pred"] is not None]
                ps = [x["ptps"] for x in rec["prefills"] if x["ptps"] is not None]
                accs = ["%s/%s" % (x["acc"], x["draft_n"]) for x in rec["decodes"]]
                print(
                    f"{name}: start={dur:.0f}s decode={ds} med={statistics.median(ds) if ds else None} prefill={ps} acc={accs}",
                    flush=True,
                )
            except Exception as e:
                rec["bench_error"] = repr(e)
                print(name, "BENCHERR", e, flush=True)
        else:
            rec["out_tail"] = open(out).read()[-800:] if os.path.exists(out) else ""
            print(name, "FAIL", rec["out_tail"][-300:], flush=True)
        with open(RESULTS, "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
