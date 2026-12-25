# Qwen4-35B-A3B Q4 on P102-100: PCIe Gen1 x4 vs Gen2 x4

Date: 2026-12-22. Same host, same card, same model/artifacts, same prompts.
Only the PCIe link speed differs:

- **Gen1 x4** — `p102gen2.service` disabled + cold reboot (stock `2.5 GT/s x4`)
- **Gen2 x4** — `p102gen2.service` enabled + cold reboot (`5.0 GT/s x4`)

## Setup

- GPU: **NVIDIA P102-100 10 GB** (`0000:03:00.0`, GP102, sm_61), single card,
  one root port (`00:03.0`, max 5 GT/s)
- Host: Huananzhi X99-BD4 v1.2, Xeon E5-2666 v3, 2×16 GB DDR4, Proxmox VE 9.2.2,
  kernel `7.0.14-25-pve`, driver `580.196.07` (NVIDIA-patcher P1xx patch + 2-byte
  Gen1-downgrade blocker)
- Engine: `ninfer-serve` `2026-12-14.2+37bbc59` (CUDA 12.9, arch list
  `sm60/61/70/75/80/86/89`, calibrated `p102-100-sm61` route profile)
- Model: `Qwen4-35B-A3B-UD-Q4_K_M-ninfer-v3.ninfer` (24.8 GB, 4-bit) +
  `Qwen4-35B-A3B-ngram-table-Q8_0-ninfer-v3.ninfer` (21.8 GB)
- Flags: `--device 0 --expert-residency host --expert-host-mib 14000
--ngram-table ... --lookup-ngram 8 --lookup-draft-tokens 6
--max-context 32768 --kv-dtype int8 --lm-head-q6 --structured-output
--banned-script Han/Hiragana/Katakana/Hangul` (MTP speculative decoding and
  context lookup are engine defaults; temperature 0.7 for decode scenarios,
  0 for prefill scenarios, `enable_thinking: false`)
- VRAM at ready: 9.8/10.2 GB used (`weights 2.97 GiB`, `KV 32768 int8`,
  free headroom 383 MiB), host RAM ~22/29 GB used (14 GB host experts pinned)
- Raw results: [`p102_bench2_gen1_2026-12-22.json`](raw/p102_bench2_gen1_2026-12-22.json), [`p102_bench2_gen2_2026-12-22.json`](raw/p102_bench2_gen2_2026-12-22.json), warm-up run with smaller prompts:
  [`p102_bench_warmup_gen2_2026-12-22.json`](raw/p102_bench_warmup_gen2_2026-12-22.json)

## Results (matched prompts)

Prompt sizes: **3,969** tokens (~4k) and **31,254** tokens (~32k). Each decode
scenario generates 200 tokens; `prompt_tok` is the full context including the
prefix cache hit for decode scenarios (4k: 3,980; 32k: 31,265).

| Scenario                       | Context (tok) | Gen1 x4 (2.5 GT/s) | Gen2 x4 (5.0 GT/s) | Gen2/Gen1 |
| ------------------------------ | ------------: | -----------------: | -----------------: | --------: |
| **prefill 4k** (fresh prompt)  |         3,969 |          204.6 t/s |      **317.5 t/s** | **1.55×** |
| **prefill 32k** (fresh prompt) |        31,254 |          474.0 t/s |      **610.2 t/s** | **1.29×** |
| **decode, short prompt**       |           ~51 |            5.3 t/s |        **8.4 t/s** | **1.58×** |
| **decode, 4k context**         |         3,980 |            6.6 t/s |        **9.6 t/s** | **1.45×** |
| **decode, 32k context**        |        31,265 |            6.8 t/s |        **9.0 t/s** | **1.32×** |

Speculative draft stats (accepted/drafted) over the 200-token decodes —
not normalized, they vary between runs: Gen1 short 29/54, 4k 17/19, 32k
`None`; Gen2 short 26/56, 4k 11/26, 32k 47/84. PCIe bandwidth shows up in all
metrics because Q4 experts (14 GiB pinned in host RAM, the rest read from the
artifact) cross PCIe for the GPU to compute.

Sanity check earlier in the same session (Gen2, smaller prompts): prefill
2,365 tokens 237.7 t/s, prefill 15,913 tokens 601.6 t/s, decode 8.5–9.2 t/s;
consistent with the matched run.

## Reproduce

```bash
# Gen2 state (p102gen2.service enabled) or Gen1 state (disabled + reboot)
cat /sys/bus/pci/devices/0000:03:00.0/current_link_speed
# start ninfer-serve with the flags above on 127.0.0.1:8090, then:
python3 bench/p102_bench2.py gen2 8090 3450 27500
```

The benchmark script uses fixed random seeds and sends the same prompts in
both states.
