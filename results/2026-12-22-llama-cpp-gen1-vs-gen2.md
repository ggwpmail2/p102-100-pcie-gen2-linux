# Qwen4-35B-A3B on llama.cpp (P102-100): Gen1 x4 vs Gen2 x4

Date: 2026-12-22/23. Same card, host, model and prompts as
[`2026-12-22-qwen4-q4-gen1-vs-gen2.md`](2026-12-22-qwen4-q4-gen1-vs-gen2.md).

## Setup

- GPU: **NVIDIA P102-100 10 GB** (sm_61), host `7.0.14-25-pve`, driver `580.196.07`
  (patched).
- llama.cpp: upstream `ggml-org/llama.cpp` `1e98336`, rebuilt for sm_61:
  `build-p102/bin/llama-server` (`cmake -G "Unix Makefiles" -DGGML_CUDA=ON
-DCMAKE_CUDA_ARCHITECTURES=61 -DCMAKE_CUDA_COMPILER=/usr/local/cuda-12.9/bin/nvcc
-DLLAMA_CURL=OFF`, target `llama-server llama-cli`).
- Model: `ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF`
  - `Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-00001-of-00002.gguf` (15.54 GB)
  - `ngram/Qwen4-35B-A3B-ngram-Q8_0.gguf` (21.76 GB), symlinked as
    `...-00002-of-00002.gguf` (per model card).
  - Files downloaded to host `/root/models-qwen4` (~37 GB; pve-root free went
    47→12 GB), bind-mounted read-only into CT100.
- Flags: `-m <model> -ngl 99 -c 32768 -fa on --jinja` and either
  `-cmoe` (all MoE experts on CPU) or `-ncmoe 24` (first 24 layers' experts
  CPU, rest GPU). No speculative decoding / MTP (llama.cpp ignores the MTP
  layer tensors `blk.40.*`). `n_threads = 10`.
  - Note: llama.cpp logs `Flash Attention over K/V rows not supported, set to
disabled` and `direct depthwise conv not supported, set to disabled` for
    this model on sm_61; the `-fa on` request is effectively off.
- VRAM: `-cmoe` → 3.3/10.2 GB; `-ncmoe 24` → 8.25/10.2 GB.
- Bench: same `bench/p102_bench2.py` prompts (3,969 and 31,254 tokens;
  decode generates 200 tokens, temp 0.7; prefill temp 0).
- Raw results: [`p102_bench_llama_gen1_ncmoe24_2026-12-22.json`](raw/p102_bench_llama_gen1_ncmoe24_2026-12-22.json),
  [`p102_bench_llama_gen2_ncmoe24_2026-12-22.json`](raw/p102_bench_llama_gen2_ncmoe24_2026-12-22.json),
  [`p102_bench_llama_gen2_2026-12-22.json`](raw/p102_bench_llama_gen2_2026-12-22.json) (`-cmoe`, Gen2 only).

## Results

| Config (-ncmoe 24) | Context (tok) | Gen1 x4 (2.5 GT/s) | Gen2 x4 (5.0 GT/s) | Gen2/Gen1 |
| ------------------ | ------------: | -----------------: | -----------------: | --------: |
| **prefill 4k**     |         3,969 |          144.7 t/s |      **252.9 t/s** | **1.75×** |
| **prefill 32k**    |        31,254 |          143.2 t/s |      **234.1 t/s** | **1.63×** |
| **decode, short**  |           ~51 |           23.3 t/s |       **24.5 t/s** |     1.05× |
| **decode, 4k**     |         3,980 |           22.6 t/s |       **24.1 t/s** |     1.07× |
| **decode, 32k**    |        31,265 |           21.1 t/s |       **22.3 t/s** |     1.06× |

Gen2 `-cmoe` (all experts CPU, VRAM 3.3 GB) for reference: prefill
4k **167.2 t/s**, 32k **164.3 t/s**; decode **18.5 / 18.1 / 17.4 t/s**
(short / 4k / 32k).

## Observations

- `-ncmoe 24` uses the free VRAM (8.25 GB) and beats `-cmoe` by ~40–50%
  prefill and ~30% decode on Gen2.
- With llama.cpp's local CPU/GPU expert split the **prefill** benefits strongly
  from Gen2 PCIe (+63–75%), while **decode** barely changes (+5–7%) because
  it is dominated by local CPU/GPU compute (weights stay in RAM/VRAM; no
  per-token expert streaming over PCIe).
- This complements ninfer, where host-resident experts are streamed over PCIe
  for every decode step, so decode improved by 1.3–1.6× on Gen2 (see the other
  results file). llama.cpp decode is ~2–3× faster than ninfer here
  (22–25 vs 8–10 t/s), while ninfer prefill is ~2–2.6× faster than llama.cpp
  (`-ncmoe 24`) at Gen2 (318/610 vs 253/234 t/s).
- Data for these numbers: raw JSON above; prompts identical to the ninfer run.
