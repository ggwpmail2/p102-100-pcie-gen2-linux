# Strata Compact on 2 × P102-100: 128k context (prefill + decode)

Date: 2026-12-23. Same 2-card host/build/config as
[`2026-12-23-strata-compact-2gpu.md`](2026-12-23-strata-compact-2gpu.md),
only `--max-context` raised from 32768 to **131072**
(config `/root/dev/Strata/strata-qwen4-compact-2gpu-128k.json`, log
`strata-qwen4-compact-2gpu-128k.log`, server port 8095).

- Engine: main `strata` 0.1.79, sm_61 experimental (`STRATA_EXPERIMENTAL_SM60=ON`),
  q4_lite geometry, `--layer-split auto` (CUDA0 layers 0–20, CUDA1 21–39),
  `--kv int8`, `--spec 2` (MTP), `--kv-grow`, `--prefill 4096`,
  `--expert-cache auto`, `--ple-io direct`.
- Memory at ready: VRAM **8,369 MiB / 10,240** (GPU0) and **7,615 MiB / 10,240**
  (GPU1); **100% experts resident on GPU** (5,376 + 4,864 = 10,240 slots,
  8 GiB), dense 2.10 GiB, MTP 421 MiB, prompt buffers 1.26 GiB per card;
  free 1,775 / 2,529 MiB is reserve/workspace.
- Bench script: `p102_bench128k.py`; prompt `W128=112000` words
  = **127,214 tokens**; decode 200 tokens, temp 0.7, thinking off.
  The first 16k warm-up request is deliberately separate (`seed=44`), the
  128k prompt uses `seed=55`, so prefill is fresh and GPU is already warm.
- Raw JSON: [`p102_bench128k_strata2gpu_2026-12-23.json`](p102_bench128k_strata2gpu_2026-12-23.json).

## Results (2 × P102-100, both Gen2 x4)

| Scenario                  |                                       Tokens |   Prompt rate |  Decode rate |                               Wall |
| ------------------------- | -------------------------------------------: | ------------: | -----------: | ---------------------------------: |
| **prefill 128k** (fresh)  |                                      127,214 | **314.9 t/s** |            — |                            404.3 s |
| **decode 128k** (200 tok) | 127,225 total (114,688 cached + 12,537 read) |     321.9 t/s | **44.1 t/s** | 43.6 s (39.0 s prompt + 4.5 s gen) |

- MTP draft acceptance at 128k: **79/121** (~65%); 6 checkpoints.
- Versus 32k on the same build: prefill 485.2 → **314.9 t/s** (0.65× for 4×
  context, attention cost), decode 49.1 → **44.1 t/s** (-10%).
- Versus 4k on the same build: prefill 293.7 → **314.9 t/s** (longer prompt
  amortizes chunk startup), decode 49.5 → **44.1 t/s**.

## How the 128k KV fits

Qwen4-Compact uses hybrid GDN/SSM layers plus a small set of QSA attention
layers, so the int8 KV at 128k is much smaller than a full-attention 40-layer
model would need: total VRAM at 131072 context is nearly the same as at 32768
(~16.0 GiB used on the two cards). The extra host RAM is the conversation
cache snapshot (`parked 127218 tokens = 2.58 GB`).

## Can VRAM be loaded harder?

No useful headroom for model weights: **all 10,240 experts are already in
VRAM** (100% resident), plus dense weights and MTP; the remaining ~4.2 GiB is
reserve/workspace/prompt buffers. During prefill both GPUs were at ~99–100%
utilization. The only ways to consume the spare VRAM would be a larger
`--prefill` chunk (4096 → 8192; GPU0 only has 1.7 GiB free, would need a lower
`--vram-reserve-mib` / might evict experts) or fp16 KV (more VRAM for small
gain in precision, slower), not more experts. Not changed in this run.
