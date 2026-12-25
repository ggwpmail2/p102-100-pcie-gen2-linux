# Qwen4-35B-A3B Strata Compact on 2 × P102-100: main engine, layer split, Gen2 x4

Date: 2026-12-23. Same host (both P102-100 links Gen2 x4), model pack and
`bench/p102_bench2.py` prompts as the single-card and dual-card runs.

## Why the main engine instead of `strata-q4-lite`

- The standalone `strata-q4-lite` (`build-q4lite-sm61`, used for the
  single-card 10 GB result) only takes a single `--device N`; it has no
  layer-split / multi-GPU path. On one 10 GB card it kept ~28% of experts on
  host RAM with a single-threaded CUDA CPU-expert path (prefill 43.6/47.3 t/s,
  decode 3.8–5.3 t/s).
- With two cards the main `strata` engine (which supports `--layer-split auto`
  / `--gpu 0,1`) was built for sm_61 with `q4_lite` geometry and the
  experimental Pascal switch:

```bash
cd /root/dev/Strata
cmake -S engine -B build-strata-sm61 -G Ninja \
  -DCMAKE_BUILD_TYPE=Release -DSTRATA_ENABLE_CUDA=ON \
  -DSTRATA_NATIVE_EXPERTS=ON -DSTRATA_BUILD_TESTS=OFF \
  -DCMAKE_CUDA_ARCHITECTURES=61 \
  -DCMAKE_CUDA_COMPILER=/usr/local/cuda-12.9/bin/nvcc \
  -DSTRATA_GEOMETRY=q4_lite -DSTRATA_EXPERIMENTAL_SM60=ON \
  -DSTRATA_BUILD_INKLING2=OFF -DSTRATA_BUILD_HY4=OFF \
  -DSTRATA_BUILD_LING32=OFF -DSTRATA_BUILD_BRIDGE=OFF
cmake --build build-strata-sm61 -j8 --target strata
```

- The Compact pack is converted to the main-engine pack layout (dense half
  GGUF + pack + profile + MTP runtime) under
  `/root/models-strata-qwen4/main/compact/`:
  - `Compact.gguf` (dense Q8_0 half, 1.02 GB)
  - `pack/` (index 1.70 GiB arena + `native_experts.txt` Q4S v6 pointing to
    `Qwen4-35B-A3B-Compact.strata`, no expert duplication)
  - `profile.bin`, `mtp/rt/`
  - tokenizer-compat from the HF repo (`strata-engine/Qwen4-35B-A3B-Strata`,
    `tokenizer/tokenizer.json` etc. — the 448-byte `extract_hf` tokenizer is
    Strata-only and not accepted by the converter).
  - Conversion helper: `/root/prep-strata-compact.sh` (same pipeline as the
    old Ultra prep: `qwen4_strata_to_gguf.py` → `iq_pack.py --compat-bf16` →
    `qwen4_strata_pack_fix.py --q4s --strata` → debug profile →
    `qwen4_mtp_strata_rt.py`).
- Server config: `/root/dev/Strata/strata-qwen4-compact-2gpu.json`
  (`build-strata-sm61/strata`, `--pack ... --native ... --ple-gguf ...`,
  `--expert-profile`, `--ple-io direct --expert-cache auto --kv-grow
--prefill 4096 --kv int8 --spec 2 --max-context 32768`, `gpu: [0,1]`,
  `layer_split: auto`, `qwen4_mtp_mode: on`, `qwen4_mtp_spec: 2`).
  The server came up on port **8095** (config 8085; server chose 8095).

## Runtime layout on 2 cards

- Layer split auto: **CUDA0 layers 0–20, CUDA1 layers 21–39**, one hand-off per
  window; MTP draft head loaded (Q4S, 421 MiB VRAM).
- **100% of experts resident on GPU**: 5,376 slots on CUDA0 + 4,864 on CUDA1 =
  10,240/10,240 experts (expert cache 8.00 GiB total), no host-expert fallback.
- VRAM at ready: **7,789 MiB** (GPU 0) + **8,205 MiB** (GPU 1) of 10,240 MiB.
- CPU pool: 9 workers, but host experts are not used; prefill path runs 40/40
  layers on FP16 path; `--kv-grow` off (whole K/V in VRAM).

## Results (matched prompts: 3,969 and 31,254 tok; decode 200 tok, temp 0.7)

Server restarted fresh, GPU warm (`strata2gpu_run2`; raw JSON
[`p102_bench2_strata2gpu_warm_2026-12-23.json`](raw/p102_bench2_strata2gpu_warm_2026-12-23.json)):

| Scenario         | Context (tok) | 1 GPU `strata-q4-lite` | **2 GPU main strata** | 2 GPU / 1 GPU |
| ---------------- | ------------: | ---------------------: | --------------------: | ------------: |
| **prefill 4k**   |         3,969 |               43.6 t/s |         **293.7 t/s** |      **6.7×** |
| **prefill 32k**  |        31,254 |               47.3 t/s |         **485.2 t/s** |     **10.3×** |
| **decode short** |           ~51 |                5.0 t/s |          **49.4 t/s** |      **9.9×** |
| **decode 4k**    |         3,980 |                5.3 t/s |          **49.5 t/s** |      **9.3×** |
| **decode 32k**   |        31,265 |                3.8 t/s |          **49.1 t/s** |     **12.9×** |

Wall clock (2 GPU warm run): prefill 4k 13.6 s, 32k 64.5 s, decode 4k 17.5 s
(13.4 s prompt + 4.1 s gen), decode 32k 39.8 s (35.7 s prompt with 16,384-token
reuse + 4.1 s gen). MTP draft acceptance: 79/122, 84/117, 84/115 (short / 4k /
32k), ~65–73%.

### Cold first-request anomaly

On the very first run immediately after model load (`strata2gpu`, raw JSON
[`p102_bench2_strata2gpu_cold_2026-12-23.json`](raw/p102_bench2_strata2gpu_cold_2026-12-23.json))
the first short/long requests were ~2× slower (decode short **15.8 t/s**,
prefill 4k **142.1 t/s**), while 32k prefill (498.9 t/s) and 4k decode decode
speed (49.0 t/s) were already at steady state. A fresh server restarted with
warm GPUs gave the steady-state numbers above (decode short 49.4 t/s, prefill
4k 293.7 t/s). Cold first-request effect is GPU clock ramp / first long-prefill
warm-up, not a persistent bottleneck.

## Comparison with llama.cpp and ninfer on 2 × P102

| Engine (2 GPU)                                  |       Prefill 4k / 32k |    Decode short / 4k / 32k |
| ----------------------------------------------- | ---------------------: | -------------------------: |
| llama.cpp all experts GPU                       | **1199.9 / 958.8 t/s** | **50.1 / 48.2 / 41.4 t/s** |
| Strata main, layer split, 100% experts resident |      293.7 / 485.2 t/s |     49.4 / 49.5 / 49.1 t/s |
| ninfer 2 stages, 8 GB host experts + GPU cache  |      439.9 / 786.7 t/s |     14.5 / 19.7 / 21.1 t/s |

Strata 2-GPU decode is now on par with llama.cpp (~49 t/s across contexts) and
much better than single-card q4-lite; prefill remains below llama.cpp/ninfer,
likely due to fp16 prompt path on sm_61 / cross-GPU hand-off.

## Notes

- Strata main engine `strata-q4-lite` standalone is still single-GPU; use the
  main `strata` binary (`build-strata-sm61/strata`) for 2-card layer split.
- Server was stopped after the benchmark to free VRAM; artifacts
  (`build-strata-sm61`, `main/compact`, config) are kept on CT100
  (`/root/dev/Strata`, `/root/models-strata-qwen4`); CT100 free space 42 GB
  after conversion (was 47 GB).

## Update 2026-12-24: sm_61 turbo + Q4S prefill DP4A

A separate sm_61 build (`/root/dev/Strata-sm61-turbo`, forward-ported fork turbo
patch + new Q4S prefill DP4A path) improves the 4k/32k prefill to
**460.6 / 799.4 t/s** (same-day clean baseline 285.7 / 474.4 t/s, +61% / +69%);
decode stays ~49-51 t/s. See
[`2026-12-24-strata-sm61-turbo-q4sdp4a.md`](2026-12-24-strata-sm61-turbo-q4sdp4a.md)
and [`p102_bench2_turbo_q4sdp4a_clean_2026-12-24.json`](raw/p102_bench2_turbo_q4sdp4a_clean_2026-12-24.json).
Baseline build and configs are unchanged.
