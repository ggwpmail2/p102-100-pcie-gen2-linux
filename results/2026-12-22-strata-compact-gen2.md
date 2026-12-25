# Qwen4-35B-A3B on Strata (P102-100, 10 GB): Compact pack, Gen2 x4

Date: 2026-12-22/23. Same P102-100 10 GB, host and prompts as the ninfer and
llama.cpp runs (Gen2 x4 state, `5.0 GT/s`).

## Setup

- Engine: `Niko1221/Strata` source (`68d642db5`), `strata-q4-lite 0.1.79`
  rebuilt for sm_61 (`engine/src/q4lite`, `cmake -G "Unix Makefiles"
-DQ4LITE_CUDA_ARCH=61 -DCMAKE_CUDA_COMPILER=/usr/local/cuda-12.9/bin/nvcc`).
- Pack: `strata-engine/Qwen4-35B-A3B-Strata`
  - `Qwen4-35B-A3B-Compact.strata` (11.49 GB)
  - `Qwen4-35B-A3B-PLE-Q4.gguf` (11.52 GB)
  - `Qwen4-35B-A3B-MTP.strata` (0.38 GB)
  - tokenizer dir converted with `strata_tokenizer.extract_hf(..., pre="qwen35")`
    (`vocab.json`, `merges.txt`, `token_type.json`, Strata `tokenizer.json`).
- Server: `terminal/serve/server.py --engine strata --config strata-qwen4-compact.json`
  on port 8085. Engine args: `--model Compact.strata --ple-gguf PLE-Q4.gguf
--mtp MTP.strata --spec 2 --kv int8 --max-context 32768`.
- Memory at ready: VRAM **9825 MiB / 10240**; **trunk 2.11 GiB**, experts
  8.00 GiB total: **7353/10240 (71.8%) on GPU, 2887 on pinned host RAM**;
  PLE table 10.7 GiB locked in RAM; MTP reserves 1124 MiB (floor).
- Host: 29 GiB RAM visible, ~14 GiB used.

## Results (Gen2 x4, same `p102_bench2.py` prompts)

| Scenario     | Context (tok) | Strata Compact | (reference: llama.cpp `-ncmoe 24`) |
| ------------ | ------------: | -------------: | ---------------------------------: |
| prefill 4k   |         3,969 |       43.6 t/s |                          252.9 t/s |
| prefill 32k  |        31,254 |       47.3 t/s |                          234.1 t/s |
| decode short |           ~51 |        5.0 t/s |                           24.5 t/s |
| decode 4k    |         3,980 |        5.3 t/s |                           24.1 t/s |
| decode 32k   |        31,265 |        3.8 t/s |                           22.3 t/s |

MTP draft acceptance: short 64/182, 4k 75/176, 32k 62/184. Wall clock:
prefill 4k 92 s, 32k 662 s, decode 32k 711 s.

Raw: [`p102_bench_strata_compact_gen2_2026-12-22.json`](raw/p102_bench_strata_compact_gen2_2026-12-22.json).

## Why so slow on this setup

- Compact is designed for a **12 GB** GPU; on 10 GB the packed model does not
  fit (trunk 2.11 + experts 8.0 + MTP/KV/reserve ≈ 11.5 GB), so ~28% of experts
  live in pinned host memory and are fetched/computed per token.
- **CPU expert pool is single-threaded on CUDA in this build**:
  `Rdna23CpuMoePool` (AVX2/AVX-512, `--threads`/`STRATA_RDNA23_THREADS`) is
  gated by `STRATA_RDNA23=1` and a HIP-only device guard (RX 7900 XT / 6700 XT);
  on CUDA it logs refusal / never initializes `ensure_cpu_moe()`. Observed
  `strata-q4-lite`: %CPU ≈ 93%, NLWP=5 → one busy thread.
- So this is a 10 GB / 1-thread CPU-expert limitation, not a PCIe-only limit
  (Gen2 helps, but the 28% host experts still serialize).
- Possible follow-ups: drop `--mtp` and lower `--vram-reserve-mib` (a bit more
  experts in VRAM), or port the CPU pool to CUDA / rebuild the main `strata`
  engine with `--pool-workers` for sm_61. Not done here.

Gen1 comparison for Strata was not run (32k prefill alone took 11 min at Gen2;
would be much longer). All Gen1/Gen2 comparisons for this card are in the
ninfer and llama.cpp result files.
