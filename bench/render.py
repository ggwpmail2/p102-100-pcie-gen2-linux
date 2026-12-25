#!/usr/bin/env python3
"""Build BENCHMARKS.md, BENCHMARKS.ru.md, results/benchmarks.csv and docs/img/*.svg
from results/runs.json and results/raw/*.json. Standard library only.

Usage: python3 bench/render.py [--check]
"""

import csv
import io
import json
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = json.loads((ROOT / "results/runs.json").read_text())
FIELDS = [
    "prompt_mid",
    "prefill_mid",
    "prompt_long",
    "prefill_long",
    "decode_short",
    "decode_mid",
    "decode_long",
]


def load(run):
    values = dict.fromkeys(FIELDS)
    values.update(run.get("values", {}))
    if "raw" in run:
        raw = json.loads((ROOT / "results/raw" / run["raw"]).read_text())
        rows = {r["name"]: r for r in raw["results"]}
        for name, row in rows.items():
            size = {"short": "short", "4k": "mid", "1.6k": "mid"}.get(
                name.split("_")[1] if "_" in name else "", "long"
            )
            if name.startswith("prefill_"):
                values["prompt_" + size] = row["prompt_n"]
                values["prefill_" + size] = row["prompt_per_second"]
            elif name.startswith("decode_"):
                values["decode_" + size] = row["predicted_per_second"]
    return {**run, **values}


RUNS = [load(r) for r in DATA["runs"]]
BY_ID = {r["id"]: r for r in RUNS}
MODELS = list(dict.fromkeys(r["model"] for r in RUNS))

T = {
    "en": {
        "other": "[Русский](BENCHMARKS.ru.md)",
        "title": "Benchmarks",
        "intro": "All speeds are tokens per second, higher is better. **Prefill** is how fast the "
        "model reads your prompt; it sets the wait before the first token. **Decode** is how fast it "
        "writes the answer. Bold marks the best value in each table column. Click an engine name to open the detailed report.",
        "toc": "Contents",
        "chart": "Engines compared on two cards",
        "alt": "Bar chart: prefill and decode speed of each engine on two P102-100 cards",
        "cards": {1: "one card", 2: "two cards"},
        "head": ["Engine", "Quant", "Setup", "P2P", "Prefill {m}", "Prefill {l}", "Decode short", "Decode {m}", "Decode {l}"],
        "link": "Link",
        "long": "Long context (two cards)",
        "long_intro": "Cold prompt, nothing cached.",
        "long_head": ["Model", "Quant", "Engine", "Setup", "Context", "Prompt", "Prefill", "First token", "Decode"],
        "sec": "s",
        "gen": "What Gen2 changes",
        "gen_intro": "Same card, model and prompts. Only the link speed differs. One P102-100, Qwen4-35B-A3B, part of the experts in host RAM.",
        "gen_head": ["Engine", "Test", "Gen1 x4", "Gen2 x4", "Change"],
        "p2p": "What P2P changes",
        "p2p_intro": "Same engine and settings, two cards. Decode differences of a few percent are noise. "
        "The llama.cpp and beellama.cpp pairs were measured on different days, vLLM and NInfer on the same day or a day apart.",
        "p2p_head": ["Engine", "Model", "Test", "P2P off", "P2P on", "Change"],
        "tests": {"prefill_mid": "prefill, medium prompt", "prefill_long": "prefill, long prompt", "decode_short": "decode, short prompt", "decode_mid": "decode, medium prompt", "decode_long": "decode, long prompt"},
        "method_title": "How this was measured",
        "method": [
            "**Cards:** P102-100 10 GB, PCIe Gen2 x4 unless a row says Gen1, NVIDIA driver 580.196.07.",
            "**Power:** 200 W per card from 24 December. Most runs of 22-23 December used the stock 250 W.",
            "**Host:** Huananzhi X99-BD4. Xeon E5-2666 v3 with 32 GB RAM; Qwen3.8-Flash-Next ran on a Xeon E5-2673 v4 with 64 GB.",
            "**Test:** [`bench/p102_bench2.py`](bench/p102_bench2.py), or [`bench/vllm_bench_muse_p102.py`](bench/vllm_bench_muse_p102.py) for vLLM. Prefill uses a fresh prompt, decode generates 200 tokens at temperature 0.7. Qwen3.8-Flash-Next used its own scripts, stored next to its report.",
            "**Accuracy:** mostly one run per point. Treat differences under 5% as noise.",
            "**Different quants:** engines often need their own file format, so rows compare whole setups, not engines alone. Output quality was not compared across engines.",
            "**Speculative decoding:** MTP and DFlash2 depend on how many draft tokens are accepted, so decode varies with the text.",
        ],
        "notes": {
            "Qwen4-35B-A3B": "llama.cpp reads prompts fastest; patched Strata writes fastest. With vLLM all 256 experts per layer do not fit in 2×10 GB, which is why it lags. "
            "vLLM was tested on a 1.6k prompt instead of 4k; its 471 t/s needs a warm page cache, a cold run gave 200.",
            "Swift 1.5 Qwen3.8-27B": "A dense model. Layer split is better for long prompts, tensor split for long answers.",
            "Muse Glimmer 1.5 30B": "A dense model. Use `-tp 2` for chat and agents, `-pp 2` for long cold prompts. NInfer-all reaches 381-400 t/s prefill on the medium prompt with `--tensor-parallel-prompt-partials int8`; its cards were split `--tensor-split 45,55`.",
            "Qwen3.8-Flash-Next": "The largest model here: about 60-70% of its experts stay in host RAM and stream over PCIe. "
            "Q2_0 decode is a range over two test prompts. IQ3_XXS was tested on longer prompts, 7.7k and 27k.",
        },
        "patch": "\"sm_61 patch\" is a local set of Pascal kernels for Strata. It is not part of this repository, so stock Strata will be slower.",
        "gen_note": "Generated by [`bench/render.py`](bench/render.py) from [`results/runs.json`](results/runs.json). Do not edit by hand. The same data as a spreadsheet: [`results/benchmarks.csv`](results/benchmarks.csv).",
        "yes": "on",
        "no": "–",
    },
    "ru": {
        "other": "[English](BENCHMARKS.md)",
        "title": "Результаты тестов",
        "intro": "Все скорости в токенах в секунду, больше — лучше. **Prefill** — как быстро модель читает "
        "ваш запрос, от него зависит ожидание первого токена. **Decode** — как быстро она пишет ответ. "
        "Жирным выделено лучшее значение в столбце. По клику на движок открывается подробный отчёт.",
        "toc": "Содержание",
        "chart": "Сравнение движков на двух картах",
        "alt": "Диаграмма: скорость prefill и decode разных движков на двух P102-100",
        "cards": {1: "одна карта", 2: "две карты"},
        "head": ["Движок", "Квант", "Настройка", "P2P", "Prefill {m}", "Prefill {l}", "Decode, короткий", "Decode {m}", "Decode {l}"],
        "link": "Шина",
        "long": "Длинный контекст (две карты)",
        "long_intro": "Холодный запрос, в кеше ничего нет.",
        "long_head": ["Модель", "Квант", "Движок", "Настройка", "Контекст", "Запрос", "Prefill", "Первый токен", "Decode"],
        "sec": "с",
        "gen": "Что даёт Gen2",
        "gen_intro": "Та же карта, модель и запросы, отличается только скорость шины. Одна P102-100, Qwen4-35B-A3B, часть экспертов в оперативной памяти.",
        "gen_head": ["Движок", "Тест", "Gen1 x4", "Gen2 x4", "Разница"],
        "p2p": "Что даёт P2P",
        "p2p_intro": "Тот же движок и настройки, две карты. Разница decode в несколько процентов — шум. "
        "Пары llama.cpp и beellama.cpp сняты в разные дни, vLLM и NInfer — в один день или с разницей в день.",
        "p2p_head": ["Движок", "Модель", "Тест", "Без P2P", "С P2P", "Разница"],
        "tests": {"prefill_mid": "prefill, средний запрос", "prefill_long": "prefill, длинный запрос", "decode_short": "decode, короткий запрос", "decode_mid": "decode, средний запрос", "decode_long": "decode, длинный запрос"},
        "method_title": "Как измеряли",
        "method": [
            "**Карты:** P102-100 10 ГБ, PCIe Gen2 x4, если в строке не указан Gen1, драйвер NVIDIA 580.196.07.",
            "**Мощность:** 200 Вт на карту с 24 декабря. Большинство замеров 22–23 декабря сделано на штатных 250 Вт.",
            "**Компьютер:** Huananzhi X99-BD4. Xeon E5-2666 v3 и 32 ГБ памяти; Qwen3.8-Flash-Next тестировали на Xeon E5-2673 v4 с 64 ГБ.",
            "**Тест:** [`bench/p102_bench2.py`](bench/p102_bench2.py), для vLLM — [`bench/vllm_bench_muse_p102.py`](bench/vllm_bench_muse_p102.py). Prefill меряется на новом запросе, decode — на ответе в 200 токенов при температуре 0.7. Для Qwen3.8-Flash-Next свои скрипты, они лежат рядом с её отчётом.",
            "**Точность:** в основном один прогон на точку. Разницу меньше 5% считайте шумом.",
            "**Разные кванты:** движкам часто нужен свой формат файла, поэтому строки сравнивают связку целиком, а не движок отдельно. Качество ответов между движками не сравнивали.",
            "**Спекулятивная генерация:** скорость с MTP и DFlash2 зависит от доли принятых черновиков, поэтому decode меняется от текста к тексту.",
        ],
        "notes": {
            "Qwen4-35B-A3B": "Быстрее всех читает llama.cpp, быстрее всех пишет Strata с патчем. В vLLM все 256 экспертов на слой не влезают в 2×10 ГБ, поэтому он отстаёт. "
            "vLLM проверяли на запросе 1,6k вместо 4k; 471 t/s получается с прогретым дисковым кешем, холодный прогон дал 200.",
            "Swift 1.5 Qwen3.8-27B": "Плотная модель. Для длинных запросов лучше деление по слоям (layer), для длинных ответов — tensor.",
            "Muse Glimmer 1.5 30B": "Плотная модель. Для чата и агентов берите `-tp 2`, для длинных холодных запросов — `-pp 2`. NInfer-all с `--tensor-parallel-prompt-partials int8` даёт 381–400 t/s prefill на среднем запросе; веса делили через `--tensor-split 45,55`.",
            "Qwen3.8-Flash-Next": "Самая большая модель здесь: около 60–70% экспертов лежат в оперативной памяти и идут через PCIe. "
            "Decode у Q2_0 — диапазон по двум тестовым запросам. IQ3_XXS проверяли на запросах длиннее: 7,7k и 27k.",
        },
        "patch": "«sm_61 patch» — локальный набор ядер под Pascal для Strata. В этот репозиторий он не входит, обычная Strata будет медленнее.",
        "gen_note": "Файл собран скриптом [`bench/render.py`](bench/render.py) из [`results/runs.json`](results/runs.json), руками его не правят. Те же данные таблицей: [`results/benchmarks.csv`](results/benchmarks.csv).",
        "yes": "да",
        "no": "–",
    },
}


def num(value):
    if value is None:
        return "–"
    if isinstance(value, str):
        return value
    return f"{value:.0f}" if value >= 100 else f"{value:.1f}"


def tokens(n):
    return f"{n / 1000:.1f}k" if n < 10000 else f"{n / 1000:.0f}k"


def table(head, rows, right=()):
    out = ["| " + " | ".join(head) + " |"]
    out.append("|" + "|".join("---:" if i in right else "---" for i in range(len(head))) + "|")
    out += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(out)


def anchor(text):
    return "".join(c for c in text.lower() if c.isalnum() or c in " -_").replace(" ", "-")


def src(r):
    return f"[{r['engine']}](results/{r['report']})"


def change(a, b):
    return f"{(b / a - 1) * 100:+.0f}%".replace("-", "−")


def model_table(runs, t):
    sizes = {}
    for key in ("mid", "long"):
        counts = [r["prompt_" + key] for r in runs if r["prompt_" + key]]
        sizes[key[0]] = tokens(max(counts, key=counts.count)) if counts else ""
    cols = ["prefill_mid", "prefill_long", "decode_short", "decode_mid", "decode_long"]
    best = {}
    for c in cols:
        values = [r[c] for r in runs if isinstance(r[c], (int, float))]
        if len(values) > 1:
            best[c] = max(values)
    head = [h.format(**sizes) for h in t["head"]]
    gen1 = any(r["link"].startswith("Gen1") for r in runs)
    if gen1:
        head[3] = t["link"]
    rows = []
    for r in runs:
        cells = [src(r), r["quant"], r["config"]]
        cells.append(r["link"] if gen1 else t["yes"] if r["p2p"] else t["no"])
        for c in cols:
            s = num(r[c])
            cells.append(f"**{s}**" if r[c] is not None and r[c] == best.get(c) else s)
        rows.append(cells)
    return table(head, rows, right=range(4, 9))


def pair_rows(pairs, t, with_model):
    rows = []
    for a_id, b_id in pairs:
        a, b = BY_ID[a_id], BY_ID[b_id]
        first = True
        for key, label in t["tests"].items():
            if not (a[key] and b[key]):
                continue
            engine = f"{a['engine']}, `{a['config']}`" if with_model else a["engine"]
            if "peer-write" in b["config"]:
                engine = a["engine"] + ", host → peer-write"
            row = [engine if first else ""]
            if with_model:
                row.append(a["model"] if first else "")
            rows.append(row + [label, num(a[key]), num(b[key]), change(a[key], b[key])])
            first = False
    return rows


GEN = [("qwen4-1x-ninfer-gen1", "qwen4-1x-ninfer-gen2"), ("qwen4-1x-llama-gen1", "qwen4-1x-llama-gen2")]
P2P = [
    ("muse-2x-vllm-tp2", "muse-2x-vllm-tp2-p2p"),
    ("swift-2x-llama-tensor", "swift-2x-llama-tensor-p2p"),
    ("swift-2x-bee-tensor", "swift-2x-bee-tensor-p2p"),
    ("muse-2x-ninfer", "muse-2x-ninfer-peerwrite"),
]


def markdown(lang):
    t = T[lang]
    sections = []
    for model in MODELS:
        for cards in (2, 1):
            runs = [r for r in RUNS if r["model"] == model and r["cards"] == cards]
            if runs:
                body = model_table(runs, t)
                if cards == 2:
                    body = t["notes"][model] + "\n\n" + body
                sections.append((f"{model}, {t['cards'][cards]}", body))
    long_rows = [
        [r["model"], r["quant"], src(r), r["config"], r["context"], tokens(r["prompt"]), num(r["prefill"]), f"{r['ttft_s']} {t['sec']}", num(r["decode"])]
        for r in DATA["long_context"]
    ]
    sections.append((t["long"], t["long_intro"] + "\n\n" + table(t["long_head"], long_rows, right=range(4, 9))))
    sections.append((t["gen"], t["gen_intro"] + "\n\n" + table(t["gen_head"], pair_rows(GEN, t, False), right=(2, 3, 4))))
    sections.append((t["p2p"], t["p2p_intro"] + "\n\n" + table(t["p2p_head"], pair_rows(P2P, t, True), right=(3, 4, 5))))
    sections.append((t["method_title"], "\n".join("- " + m for m in t["method"])))
    out = [f"# {t['title']}", t["other"] + " · [README](" + ("README.md" if lang == "en" else "README.ru.md") + ")", t["intro"]]
    out.append(f"## {t['chart']}")
    out.append(picture(t["alt"]))
    out.append(f"## {t['toc']}")
    out.append("\n".join(f"- [{h}](#{anchor(h)})" for h, _ in sections))
    for h, body in sections:
        out += [f"## {h}", body]
    out += ["---", t["patch"], t["gen_note"]]
    return "\n\n".join(out) + "\n"


def picture(alt):
    return (
        "<picture>\n"
        '  <source media="(prefers-color-scheme: dark)" srcset="docs/img/engines-dark.svg">\n'
        f'  <img alt="{alt}" src="docs/img/engines-light.svg" width="860">\n'
        "</picture>"
    )


def svg(theme):
    c = {
        "light": dict(bg="#ffffff", ink="#191919", sub="#666666", bar="#257de0", grid="#e4e4e4"),
        "dark": dict(bg="#191919", ink="#efefef", sub="#9c9c9c", bar="#338ced", grid="#383838"),
    }[theme]
    width, left, panel, gap, bar, step = 860, 236, 250, 62, 14, 24
    groups = [(m, [r for r in RUNS if r["model"] == m and r.get("chart")]) for m in MODELS]
    panels = [("Prefill, long prompt (t/s)", "prefill_long"), ("Decode, medium prompt (t/s)", "decode_mid")]
    body, y = [], 86
    xs = [left, left + panel + gap]
    peak = {k: max(r[k] for _, g in groups for r in g) for _, k in panels}
    for title, x in zip((p[0] for p in panels), xs):
        body.append(f'<text x="{x}" y="58" fill="{c["ink"]}" font-weight="600">{title}</text>')
    top = 70
    for model, runs in groups:
        size = tokens(runs[0]["prompt_long"])
        body.append(f'<text x="16" y="{y + 11}" fill="{c["ink"]}" font-weight="600">{escape(model)}<tspan fill="{c["sub"]}" font-weight="400"> · {size} prompt</tspan></text>')
        y += step
        for r in sorted(runs, key=lambda r: -r["decode_mid"]):
            body.append(f'<text x="{left - 10}" y="{y + 11}" text-anchor="end" fill="{c["sub"]}">{escape(r["chart"])}</text>')
            for (_, key), x in zip(panels, xs):
                w = r[key] / peak[key] * panel
                body.append(f'<path d="M{x} {y}h{w - 4:.1f}a4 4 0 0 1 4 4v{bar - 8}a4 4 0 0 1 -4 4H{x}z" fill="{c["bar"]}"/>')
                body.append(f'<text x="{x + w + 6:.1f}" y="{y + 11}" fill="{c["ink"]}">{num(r[key])}</text>')
            y += step
        y += 12
    axis = "".join(f'<line x1="{x}" x2="{x}" y1="{top}" y2="{y - 10}" stroke="{c["grid"]}"/>' for x in xs)
    height = y + 10
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'font-family="system-ui, -apple-system, Segoe UI, Roboto, sans-serif" font-size="12.5" role="img" aria-label="Prefill and decode speed by engine">'
        f'<rect width="{width}" height="{height}" fill="{c["bg"]}"/>'
        f'<text x="16" y="28" fill="{c["ink"]}" font-size="17" font-weight="600">Two P102-100 cards: speed by model and engine</text>'
        + axis + "".join(body) + "</svg>\n"
    )


def csv_text():
    buf = io.StringIO()
    cols = ["id", "model", "quant", "engine", "cards", "link", "p2p", "config", *FIELDS, "report"]
    w = csv.DictWriter(buf, cols, extrasaction="ignore", lineterminator="\n")
    w.writeheader()
    w.writerows(RUNS)
    return buf.getvalue()


def main():
    files = {
        "BENCHMARKS.md": markdown("en"),
        "BENCHMARKS.ru.md": markdown("ru"),
        "results/benchmarks.csv": csv_text(),
        "docs/img/engines-light.svg": svg("light"),
        "docs/img/engines-dark.svg": svg("dark"),
    }
    stale = [n for n, s in files.items() if not (ROOT / n).exists() or (ROOT / n).read_text() != s]
    if "--check" in sys.argv:
        print("stale: " + ", ".join(stale) if stale else "up to date")
        return 1 if stale else 0
    for name in stale:
        (ROOT / name).parent.mkdir(parents=True, exist_ok=True)
        (ROOT / name).write_text(files[name])
        print("wrote", name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
