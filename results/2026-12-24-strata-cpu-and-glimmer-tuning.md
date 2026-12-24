# Strata CPU engagement and Muse Glimmer tuning on 2×P102-100 (2026-12-24)

Host `192.168.1.131`, LXC 100, 2 × P102-100 10 GB (sm_61, PCIe Gen2 x4, 200 W cap),
CPU Xeon E5-2666 v3 (10 physical / 20 logical). Model for Glimmer:
`Muse-Glimmer-1.5-30B-GSQ-RCO-IQ3_XXS.gguf` (11.76 GiB) + optional
`dflash-Muse-Glimmer-1.5-30B-Q4_K.gguf` (1.84 GB), engine
`/root/dev/Strata-v0241/build-glimmer-sm61/strata-glimmer` (v0.2.41, sm_61,
`GLIMMER_DISABLE_IQ_REPACK=1`). Qwen4: `/root/dev/Strata-sm61-turbo` Qwen4 Compact
turbo, 2-GPU layer split.

## 1. CPU engagement (`--cpu-ffn`, `--pool-workers`)

### Glimmer: `--cpu-ffn N` (N of 78 FFN groups per layer on CPU)

|            N | CPU during decode                     |             Prefill | Decode (short / 4k) |
| -----------: | ------------------------------------- | ------------------: | ------------------- |
| 0 (baseline) | only `strata-host` ~1 core            |           120.9 t/s | 13.1 / 12.2 t/s     |
|            1 | 9 workers + host                      |  27.6 t/s (163 tok) | 8.9 t/s             |
|            2 | 9 workers + host                      |  25.8 t/s (163 tok) | 8.1–8.3 t/s         |
|            4 | 9 workers + host                      |  24.7 t/s (163 tok) | 7.7 t/s             |
|           16 | 9 workers + host, 1.47 GiB FFN in RAM | 12.4 t/s (2.5k tok) | 2.8 t/s             |

`--cpu-ffn > 0` starts `HostFfnPool` (9 workers, 10 physical cores minus host), but
it disables CUDA graphs and several fast paths (`!has_cpu_ffn` in
`glimmer_engine.cu`), and the CPU itself becomes the bottleneck. Every tested
split is much slower. Keep `--cpu-ffn 0`.

### Qwen4: CPU pool only runs when experts are not all in VRAM

Base config `strata-qwen4-compact-2gpu-turbo.json`: all 10240 experts resident in
VRAM (5376 + 4864 slots); the 9 pool workers are created but sleep; only
`strata-host` is busy (~98–99% of one core, CUDA spin-wait). `--pool-workers 4`
or `--vram-reserve-mib 1200/2400` did not change the cache (still 100% resident)
and speeds were unchanged.

| Config                       | Experts in VRAM | CPU during decode             |  Prefill 4k | Decode 4k |
| ---------------------------- | --------------: | ----------------------------- | ----------: | --------: |
| base (`--expert-cache auto`) |    10240 (100%) | `strata-host` ~98–99%         | 443–445 t/s |  48.8 t/s |
| `--vram-reserve-mib 4000`    |      7860 (77%) | 9 workers + host, ~543% total |     226 t/s |  46.4 t/s |
| `--vram-reserve-mib 5000`    |      5015 (49%) | 9 workers + host, ~912% total |     426 t/s |  40.6 t/s |

Forcing misses does engage all 9 CPU workers, but decode falls and prefill does
not improve; the GPU-only resident path remains faster. Keep `--expert-cache auto`.

Raw JSONs:

- `p102_glimmer_cpu_ffn16_2026-12-24.json`
- `p102_glimmer_cpu_ffn_decode_2026-12-24.json`
- `p102_qwen4_cpu_sweep_base_2026-12-24.json`
- `p102_qwen4_cpu_sweep_4000_5000_2026-12-24.json`

## 2. Muse Glimmer tuning sweep

| Variant                                    | Prefill 4k | Decode short | Decode 4k | Notes                                                 |
| ------------------------------------------ | ---------: | -----------: | --------: | ----------------------------------------------------- |
| base (norepack, chunk auto=2048)           |  120.9 t/s |     13.1 t/s |  12.2 t/s | reference                                             |
| `GLIMMER_PREFILL_CHUNK=4096`               |  122.3 t/s |     12.9 t/s |  12.0 t/s | no gain                                               |
| `GLIMMER_PREFILL_CHUNK=8192`               |  121.5 t/s |     12.7 t/s |  11.9 t/s | no gain                                               |
| `GLIMMER_FAST_EXP2=1`                      |  119.2 t/s |     3.3 t/s* |  12.2 t/s | prefill/decode_4k no gain; short-decode cold outlier  |
| `--draft dflash-...Q4_K.gguf` (draft-k 15) |  117.9 t/s |      1.5 t/s |   2.4 t/s | 945 drafts / 133 accepted; verify makes it ~5× slower |

`*` fast-exp2 short-decode was slow on the first requests (same cold-start
behaviour seen elsewhere); after the 4k prompt decode returned to 12.2 t/s.

Tested and stopped (not completed): `draft-k 7`, `--host-selector 0`,
`GLIMMER_KV_SPLITS_T1/T16=16` — sweep was stopped at the user's request after
the draft result.

### Why prefill is far below vLLM (Strata ~121 t/s vs vLLM ~636–1425 t/s)

On sm_61 the Glimmer dense prefill path (Section 4c in `glimmer_engine.cu`) is
`dequant tile -> FP16 panel -> cublasGemmEx(CUBLAS_COMPUTE_32F, CUBLAS_GEMM_DEFAULT)`,
i.e. no tensor cores (GP102 has none in use here). The engine's Pascal DP4A
acceleration (`allow_sm61_dp4a`) is wired only for `qt == 12` (Q4_K), while this
model is IQ3_XXS (qt 18). `GLIMMER_DISABLE_IQ_REPACK=1` was already needed for
usable decode; without it decode was ~2.6–3.3 t/s.

Next options for another session:

1. Try `Muse-Glimmer-1.5-30B-UD-Q4_K_XL.gguf` (14.61 GiB, fits in 2×10 GB
   without draft; most matrices Q4_K) so the sm_61 DP4A prefill/verify kernels
   are used; download completed in `/root/models-muse-glimmer-strata/`
   (15,686,273,120 bytes, matches Hugging Face content-length).
2. Or port an i-quant (IQ3_XXS) DP4A/sm_61 prefill kernel.
3. Keep `GLIMMER_DISABLE_IQ_REPACK=1`, `--cpu-ffn 0`, no DFlash draft on sm_61.
