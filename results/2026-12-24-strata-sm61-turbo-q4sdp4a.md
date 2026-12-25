# Strata sm_61 turbo + Q4S DP4A prefill on 2 × P102-100 (Qwen4-35B-A3B Compact)

Date: 2026-12-24. The test host (2 × P102-100 10 GB, GP102 sm_61,
both PCIe Gen2 x4, 200 W power limit), LXC 100 (`llm-test`). Same model
(`Qwen4-35B-A3B-Compact` Q4S `.strata` main-pack), same prompts and bench
scripts as the 2026-12-23 dual-P102 runs.

## Result

Prefill **4k: 460.6 t/s** (baseline 285.7, **+61%**); **32k: 799.4 t/s**
(baseline 474.4, **+69%**); **128k (`--prefill 8192`): 809.0 t/s** (baseline
370.0, **+119%**). Decode is unchanged (~50 t/s short/4k, 47 t/s 32k/128k).

Raw JSONs:

- Turbo + Q4S DP4A, clean 32k run:
  [`p102_bench2_turbo_q4sdp4a_clean_2026-12-24.json`](raw/p102_bench2_turbo_q4sdp4a_clean_2026-12-24.json)
- Same binary, warm server with `STRATA_PREFILL_TIMING=1` (decode_short valid):
  [`p102_bench2_turbo_q4sdp4a_2026-12-24.json`](raw/p102_bench2_turbo_q4sdp4a_2026-12-24.json)
- Fork turbo patch only (before Q4S prefill DP4A):
  [`p102_bench2_turbo3_2026-12-24.json`](raw/p102_bench2_turbo3_2026-12-24.json)
- Baseline (current `build-strata-sm61/strata`, same warm-up):
  [`p102_bench2_base_clean_2026-12-24.json`](raw/p102_bench2_base_clean_2026-12-24.json)
- 128k `--prefill 8192` turbo + Q4S DP4A:
  [`p102_bench128k_turbo_q4sdp4a_p8192_2026-12-24.json`](raw/p102_bench128k_turbo_q4sdp4a_p8192_2026-12-24.json)

### 32k (`--prefill 4096`)

| Build / env                                      |    Prefill 4k |   Prefill 32k | Decode short / 4k / 32k |
| ------------------------------------------------ | ------------: | ------------: | ----------------------: |
| Baseline `build-strata-sm61/strata`              |     285.7 t/s |     474.4 t/s |  51.0 / 51.3 / 49.8 t/s |
| Fork sm_61 turbo patch (dense MMQ, HC, GDN, QSA) |     311.4 t/s |     528.7 t/s |  48.3 / 46.6 / 47.2 t/s |
| **Turbo + Q4S prefill DP4A**                     | **460.6 t/s** | **799.4 t/s** | 49.7* / 50.6 / 47.2 t/s |

\* decode_short from the warm timing run (the clean run's first decode request
paid a one-time CUDA module load; prefill rows are from the clean run).
Older 2026-12-23 baseline was 293.7 / 485.2 t/s prefill, so the numbers move a
few percent with thermal/clock state; the same-day clean baseline is used for
the ratios above.

Wall clock: prefill 4k 8.7 s (was 14.0 s), prefill 32k 39.2 s (was 66.0 s).

### 128k (`--max-context 131072 --prefill 8192`, 127,214-token fresh prompt)

| Build                                            |  Prefill 128k | Decode 128k (200 tok) | Wall prefill |
| ------------------------------------------------ | ------------: | --------------------: | -----------: |
| Baseline `build-strata-sm61/strata` (2026-12-23) |     370.0 t/s |              47.8 t/s |      344.1 s |
| **Turbo + Q4S prefill DP4A**                     | **809.0 t/s** |              46.6 t/s |      157.4 s |

Decode 128k prompt read was 444.8 t/s (baseline 261.8), MTP accepted 83/116.

## What was built

Separate tree `/root/dev/Strata-sm61-turbo` on Strata **0.1.79** (`68d642db5`);
the working baseline `/root/dev/Strata` and `build-strata-sm61/strata` were
left untouched.

1. **Fork sm_61 turbo patch** (`7mz4-dev/sm_61-Strata-Special-Kernels`
   `strata-sm61-turbo-opt.patch`) forward-ported to 0.1.79:
   - `mmq_dense_sm61.cuh` — sm_61 `__dp4a` dense prefill MMQ (Q8_0/Q4_K/Q5_K/
     Q6_K/IQ4_NL/IQ4_XS) with `STRATA_MMQ_SWPIPE=1`; hooked into
     `Gemm::native` for our Q8_0 dense half.
   - `Gemm::hc_q8_mmq` — direct HC Q8_0 DP4A down/up (`STRATA_HC_PREFILL_Q8_MMQ=1`).
   - GDN 2-barrier double-buffered recurrence (`STRATA_GDN_PIPE=1`), vectorized
     `gr_mix_r`/`gr_write_norm_rs`/`split_q`/`gate_attn` glue kernels.
   - QSA `STRATA_SELECT_SIMT=4` per-32 INT8 DP4A scorer (adapted to 0.1.79's
     QSA dispatch), `STRATA_PATTN_SM60=1` + `STRATA_QSA_INT8_DP4A=1` int8 DP4A
     attention score kernel.
   - **Bug fixed vs fork:** `gr_mix_r_kernel_vec8` wrote `mixed` unconditionally;
     0.1.79 passes `nullptr` for `mixed` on half 0 (`STRATA_PREFILL_TIMING`),
     which caused illegal memory access / Xid 31. Guarded with `if (mixed)`.
2. **New Q4S prefill DP4A path** in `q4s_expert.cu` (the main win; Q4S scalar
   prefill was ~80% of the 4k prompt GPU timeline):
   - `q4s_prefill_prep_x` quantizes the layer's FWHT-128 rotated input `Xr` to
     int8 + per-64 float scales once per layer/chunk.
   - `k_q4s_scalar_tile_dp4a` keeps the 16-entry tile weight reuse, replaces the
     8-FMA FP32 dot with 2 × `__dp4a`, uses register accumulators, and is
     templated by code 1..8 and full-tile/predicated tail.
   - `k_q4s_prefill_act_dp4a` fuses SwiGLU / S_xd + FWHT-128 + int8 quantization
     of the down-projection input.
   - Opt-in `STRATA_Q4S_PREFILL_DP4A=1`; operations for Q4S experts otherwise
     remain the exact scalar tile path.
3. **Not ported:** fork decode sm60 `kq_*`/`fused_gr` kernels and upstream
   `q4s_grouped_dp4a` decode/verify path. Decode is ~49–50 t/s as before;
   upstream main now has Q4S DP4A decode kernels (0.2.37+) if decode is
   pursued next.

Build flags are the same as baseline (`/root/build-strata-sm61-turbo.sh`):
`-DCMAKE_CUDA_ARCHITECTURES=61 -DSTRATA_EXPERIMENTAL_SM60=ON
-DSTRATA_GEOMETRY=q4_lite -DSTRATA_NATIVE_EXPERTS=ON`, CUDA 12.9, target
`strata`; binary `/root/dev/Strata-sm61-turbo/build-strata-sm61-turbo/strata`.
Full local diff: `/root/dev/Strata-sm61-turbo/strata-sm61-turbo-q4sdp4a.patch`.

## Phase profile (4k prompt, warm, `STRATA_PREFILL_TIMING=1`)

GPU timeline summed over the two GPUs (20 layers each), baseline-vs-turbo:

| Phase                    | Turbo (no Q4S DP4A) | Turbo + Q4S DP4A |
| ------------------------ | ------------------: | ---------------: |
| gemm gate/up (Q4S GU+DN) |        9.71 s (81%) | **5.63 s (71%)** |
| GDN (all)                |              0.56 s |           0.55 s |
| QSA (proj+select+attn)   |              0.50 s |           0.49 s |
| HC read/write            |              0.54 s |           0.53 s |
| Total GPU timeline       |             11.99 s |       **7.97 s** |

## Runtime config

Turbo configs in `/root/dev/Strata-sm61-turbo/`:

- `strata-qwen4-compact-2gpu-turbo.json` (ctx 32768, prefill 4096)
- `strata-qwen4-compact-2gpu-128k-turbo.json` (ctx 131072, prefill 4096)
- `strata-qwen4-compact-2gpu-128k-p8192-turbo.json` (ctx 131072, prefill 8192)

Env on the new binary:

```
STRATA_PREFILL_CPU_SHARE=auto
STRATA_DENSE_MMQ=1
STRATA_HC_PREFILL_Q8_MMQ=1
STRATA_MMQ_SWPIPE=1
STRATA_GDN_PIPE=1
STRATA_QSA_INT8_DP4A=1
STRATA_SELECT_SIMT=4
STRATA_PATTN_SM60=1
STRATA_Q4S_PREFILL_DP4A=1
```

Start: `cd /root/dev/Strata && .venv/bin/python terminal/serve/server.py
--engine strata --config /root/dev/Strata-sm61-turbo/<config>.json`.
Baseline remains startable with the old configs and
`/root/dev/Strata/build-strata-sm61/strata`.

## Quality / caveats

- Q4S prefill DP4A is **not bit-exact** with the scalar prefill: activations
  are rounded to int8 per 64 elements (the same scheme upstream uses for Q4S
  DP4A decode). Sanity prompts on the turbo server: "Париж", `17*23` → `391`,
  clean Russian explanation of photosynthesis. No CUDA errors/Xid after the
  `gr_mix_r_kernel_vec8` fix.
- First request after engine start pays a one-time CUDA module load (both
  baseline and turbo); do one throwaway long prompt before benchmarking.
- VRAM check: 100% of experts resident, ~1.9–2.3 GiB free per card after load
  (the new DP4A workspace adds ~17 MB/card at 4k, ~34 MB/card at 8k chunk).
- Server was stopped after benchmarks; power limit stayed 200 W per card.
- Remaining gap to llama.cpp all-GPU: 4k prefill 460.6 vs 1199.9 t/s, 32k
  799.4 vs 958.8 t/s. Next lever is the Q4S expert kernel (still 71% of the
  prompt timeline): fewer activation loads per weight tile (more rows/warp or
  staged shared activations) or the new upstream Q4S DP4A decode/verify path.
