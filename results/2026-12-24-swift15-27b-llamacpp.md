# Swift 1.5 Qwen3.8-27B (dense, GSQ-RCO IQ3_S) on 2 × P102-100: llama.cpp layer vs tensor split

Date: 2026-12-24. Host `192.168.1.131` (2 × P102-100 10 GB, both PCIe Gen2 x4,
200 W power limit), LXC 100 (`192.168.1.107`), same bench harness as the
2026-12-23 dual-GPU runs.

## Setup

- Engine: upstream `ggml-org/llama.cpp` `1e98336` built for sm_61
  (`/root/dev/llama-q4/build-p102/bin/llama-server`).
- Model: `ukisai/Swift-1.5-Qwen3.8-27B-GSQ-RCO-GGUF`
  - `Swift-1.5-Qwen3.8-27B-GSQ-RCO-IQ3_S.gguf` — 11.77 GB,
    SHA256 `1333c6ea70ef348d4ac6d62732772e8ad6571ac5b3754c14ed54f1a0d904a786`
  - `Swift-1.5-Qwen3.8-27B-GSQ-RCO-IQ3_S-mtp.gguf` — 12.12 GB (IQ3_S + MTP head),
    SHA256 `9aecf1cd41b2cb2f32a74e0d889e33855ebef43b26f43b43f5720239e677e5`
  - Qwen3.5-text architecture (`qwen3_5_text`): 64 layers (10 full-attention +
    54 linear-attention, full attention every 4th layer), 24 heads / 4 KV heads,
    head_dim 256, hidden 5120, max context 262,144.
- Flags: `-ngl 99 -c 32768 --jinja -fa on -t 10`; default split mode is
  **layer** (`--split-mode layer`), tensor runs add `-sm tensor`.
  llama.cpp logs `Flash Attention over K/V rows not supported, set to disabled`
  (layer 3), so the run uses its fallback attention path.
- Bench: `scripts/p102_bench2.py <label> 8088 3450 27500` — 3,958 / 31,243-token
  prompts, decode 200 tokens at temp 0.7.

### Warm-up caveat (memory clock)

After GPU idle, one or both P102 can sit at **405 MHz** memory clock; decode then
drops to ~3 t/s (observed 2–3.3 t/s) until the card ramps to **5508 MHz** under
sustained load. The two cards ramp independently (tens of seconds to a few
minutes). Check with
`nvidia-smi --query-gpu=clocks.mem --format=csv,noheader,nounits`; all numbers
below were measured with **both cards at 5508 MHz** (a warm-up request was
repeated until both clocks were high, then the bench was started immediately).

## IQ3_S vs IQ3_S-mtp (layer split)

| Scenario         | Context (tok) |                   IQ3_S (layer) |   IQ3_S-mtp (layer) |
| ---------------- | ------------: | ------------------------------: | ------------------: |
| **prefill 4k**   |         3,958 |         **375.8 t/s** (10.84 s) |  373.8 t/s (10.9 s) |
| **prefill 32k**  |        31,243 |         **338.5 t/s** (92.98 s) | 334.3 t/s (94.15 s) |
| **decode short** |           ~40 | **15.0 t/s** (200 tok, 13.91 s) |  15.1 t/s (13.83 s) |
| **decode 4k**    |         3,980 |          **14.6 t/s** (16.43 s) |  14.7 t/s (16.35 s) |
| **decode 32k**   |        31,265 |          **12.5 t/s** (20.45 s) |  12.7 t/s (20.16 s) |
| VRAM per GPU     |               |                 ≈ 6.8 / 7.7 GiB |     ≈ 7.2 / 7.5 GiB |

`-mtp` gives no speedup: llama.cpp ignores the MTP head and reports
`model has unused tensor blk.64.* -- ignoring`; timings show `draft None/None`.
Use the plain IQ3_S file.

## Layer vs tensor split (IQ3_S)

| Scenario         | Context (tok) | layer (default) |           `-sm tensor` | tensor / layer |
| ---------------- | ------------: | --------------: | ---------------------: | -------------: |
| **prefill 4k**   |         3,958 |   **375.8 t/s** |    301.7 t/s (13.47 s) |          0.80× |
| **prefill 32k**  |        31,243 |   **338.5 t/s** |   254.4 t/s (123.49 s) |          0.75× |
| **decode short** |           ~40 |        15.0 t/s |  **22.6 t/s** (9.56 s) |      **1.51×** |
| **decode 4k**    |         3,980 |        14.6 t/s | **22.0 t/s** (11.54 s) |      **1.51×** |
| **decode 32k**   |        31,265 |        12.5 t/s | **18.4 t/s** (14.35 s) |      **1.47×** |

Tensor split is ~50% faster on decode (both cards work on every layer), but
prefill is 20–25% slower — likely the per-layer cross-GPU exchange over PCIe
Gen2 x4 with no P2P. Pick layer split for long prompts, tensor split for
decode-heavy use.

## Raw JSON

- [`p102_bench2_swift_iq3s_layer_2026-12-24.json`](p102_bench2_swift_iq3s_layer_2026-12-24.json)
- [`p102_bench2_swift_iq3s_mtp_layer_2026-12-24.json`](p102_bench2_swift_iq3s_mtp_layer_2026-12-24.json)
- [`p102_bench2_swift_iq3s_tensor_2026-12-24.json`](p102_bench2_swift_iq3s_tensor_2026-12-24.json)

## Notes

- Earlier runs right after server start showed ~3 t/s decode and were discarded
  as cold-memory-clock artefacts (see warm-up caveat).
- HyperQwen (vLLM) is not applicable to P102: repo has no Pascal/sm_61 support.
- Server processes were stopped after the runs.
