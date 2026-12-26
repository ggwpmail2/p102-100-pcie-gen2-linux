# Benchmarks

[Русский](BENCHMARKS.ru.md) · [README](README.md)

All speeds are tokens per second, higher is better. **Prefill** is how fast the model reads your prompt; it sets the wait before the first token. **Decode** is how fast it writes the answer. Bold marks the best value in each table column. Click an engine name to open the detailed report.

## Engines compared on two cards

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/engines-dark.svg">
  <img alt="Bar chart: prefill and decode speed of each engine on two P102-100 cards" src="docs/img/engines-light.svg" width="860">
</picture>

## Contents

- [Qwen4-35B-A3B, two cards](#qwen4-35b-a3b-two-cards)
- [Qwen4-35B-A3B, one card](#qwen4-35b-a3b-one-card)
- [Swift 1.5 Qwen3.8-27B, two cards](#swift-15-qwen38-27b-two-cards)
- [Muse Glimmer 1.5 30B, two cards](#muse-glimmer-15-30b-two-cards)
- [Qwen3.8-Flash-Next, two cards](#qwen38-flash-next-two-cards)
- [Long context (two cards)](#long-context-two-cards)
- [What Gen2 changes](#what-gen2-changes)
- [What P2P changes](#what-p2p-changes)
- [How this was measured](#how-this-was-measured)

## Qwen4-35B-A3B, two cards

llama.cpp reads prompts fastest; patched Strata writes fastest. With vLLM all 256 experts per layer do not fit in 2×10 GB, which is why it lags. vLLM was tested on a 1.6k prompt instead of 4k; its 471 t/s needs a warm page cache, a cold run gave 200.

| Engine | Quant | Setup | P2P | Prefill 4.0k | Prefill 31k | Decode short | Decode 4.0k | Decode 31k |
|---|---|---|---|---:|---:|---:|---:|---:|
| [llama.cpp 1e98336](results/2026-12-23-dual-p102-2gpu.md) | GSQ-RCO IQ3_XXS | layer split, all on GPU | – | **1200** | **959** | 50.1 | 48.2 | 41.4 |
| [Strata v0.2.42 + sm_61 patch](results/2026-12-25-strata-v0242-bench.md) | Strata Compact | layer split, MTP, all on GPU | – | 436 | 755 | **59.1** | **61.3** | **62.5** |
| [Strata v0.2.30 + sm_61 patch](results/2026-12-24-strata-sm61-turbo-q4sdp4a.md) | Strata Compact | layer split, MTP, all on GPU | – | 466 | 801 | 49.7 | 49.3 | 47.9 |
| [Strata v0.2.30](results/2026-12-23-strata-compact-2gpu.md) | Strata Compact | layer split, MTP, all on GPU | – | 294 | 485 | 49.4 | 49.5 | 49.1 |
| [ninfer 2026-12-14.2](results/2026-12-23-dual-p102-2gpu.md) | UD-Q4_K_M | 2 stages, 8 GB experts in RAM, MTP | – | 440 | 787 | 14.5 | 19.7 | 21.1 |
| [vLLM Pascal 0.32](results/2026-12-25-qwen4-strata-vllm-p2p.md) | UD-IQ3_XXS | -pp 2, warm page cache | on | 471 | – | 17.5 | 19.5 | – |
| [vLLM Pascal 0.32](results/2026-12-24-vllm-pascal-qwen4-muse.md) | UD-Q4_K_XL | -pp 2, experts streamed | – | 68.0 | – | – | 2.7 | – |

## Qwen4-35B-A3B, one card

| Engine | Quant | Setup | Link | Prefill 4.0k | Prefill 31k | Decode short | Decode 4.0k | Decode 31k |
|---|---|---|---|---:|---:|---:|---:|---:|
| [llama.cpp 1e98336](results/2026-12-22-llama-cpp-gen1-vs-gen2.md) | GSQ-RCO IQ3_XXS | -ncmoe 24 | Gen1 x4 | 145 | 143 | 23.3 | 22.6 | 21.1 |
| [llama.cpp 1e98336](results/2026-12-22-llama-cpp-gen1-vs-gen2.md) | GSQ-RCO IQ3_XXS | -ncmoe 24 | Gen2 x4 | 253 | 234 | **24.5** | **24.1** | **22.3** |
| [llama.cpp 1e98336](results/2026-12-22-llama-cpp-gen1-vs-gen2.md) | GSQ-RCO IQ3_XXS | -cmoe | Gen2 x4 | 167 | 164 | 18.5 | 18.1 | 17.4 |
| [ninfer 2026-12-14.2](results/2026-12-22-qwen4-q4-gen1-vs-gen2.md) | UD-Q4_K_M | experts in RAM, MTP | Gen1 x4 | 205 | 474 | 5.3 | 6.6 | 6.8 |
| [ninfer 2026-12-14.2](results/2026-12-22-qwen4-q4-gen1-vs-gen2.md) | UD-Q4_K_M | experts in RAM, MTP | Gen2 x4 | **318** | **610** | 8.4 | 9.6 | 9.0 |
| [strata-q4-lite 0.1.79](results/2026-12-22-strata-compact-gen2.md) | Strata Compact | MTP, 28% experts in RAM | Gen2 x4 | 43.6 | 47.3 | 5.0 | 5.3 | 3.8 |

## Swift 1.5 Qwen3.8-27B, two cards

A dense model. Layer split is better for long prompts, tensor split for long answers.

| Engine | Quant | Setup | P2P | Prefill 4.0k | Prefill 31k | Decode short | Decode 4.0k | Decode 31k |
|---|---|---|---|---:|---:|---:|---:|---:|
| [llama.cpp 1e98336](results/2026-12-24-swift15-27b-llamacpp.md) | GSQ-RCO IQ3_S | layer split | – | **376** | **338** | 15.0 | 14.6 | 12.5 |
| [llama.cpp 1e98336](results/2026-12-24-swift15-27b-llamacpp.md) | GSQ-RCO IQ3_S | -sm tensor | – | 302 | 254 | 22.6 | 22.0 | **18.4** |
| [llama.cpp 1e98336](results/2026-12-25-llamacpp-swift-tensor-p2p.md) | GSQ-RCO IQ3_S | -sm tensor | on | 326 | 261 | **23.0** | **22.3** | 17.5 |
| [beellama.cpp 1cef3bf](results/2026-12-24-beellama-swift15-27b.md) | GSQ-RCO IQ3_S | layer split | – | 312 | 261 | 14.1 | 13.7 | 11.9 |
| [beellama.cpp 1cef3bf](results/2026-12-24-beellama-swift15-27b.md) | GSQ-RCO IQ3_S | layer split, MTP n=1 | – | 229 | 166 | 20.2 | 19.6 | 16.3 |
| [beellama.cpp 1cef3bf](results/2026-12-24-beellama-swift15-27b.md) | GSQ-RCO IQ3_S | -sm tensor | – | 278 | 234 | 21.6 | 21.0 | 17.6 |
| [beellama.cpp 1cef3bf](results/2026-12-25-beellama-swift-tensor-p2p.md) | GSQ-RCO IQ3_S | -sm tensor | on | 295 | 244 | 21.8 | 21.1 | 17.8 |

## Muse Glimmer 1.5 30B, two cards

A dense model. Use `-tp 2` for chat and agents, `-pp 2` for long cold prompts. NInfer-all reaches 381-400 t/s prefill on the medium prompt with `--tensor-parallel-prompt-partials int8`; its cards were split `--tensor-split 45,55`.

| Engine | Quant | Setup | P2P | Prefill 2.4k | Prefill 15k | Decode short | Decode 2.4k | Decode 15k |
|---|---|---|---|---:|---:|---:|---:|---:|
| [vLLM Pascal 0.32](results/2026-12-25-vllm-ninfer-p2p.md) | INT4 | -tp 2 | on | 446 | 393 | **33.3** | **31.2** | **22.8** |
| [vLLM Pascal 0.32](results/2026-12-25-vllm-ninfer-p2p.md) | INT4 | -tp 2 | – | 400 | 355 | 32.7 | 30.6 | 22.5 |
| [vLLM Pascal 0.32](results/2026-12-24-muse-glimmer-ninfer-vs-vllm-p102.md) | INT4 | -pp 2 | – | **641** | **638** | 22.0 | 20.8 | 16.5 |
| [NInfer-all 2026-12-24.4](results/2026-12-24-muse-glimmer-ninfer-vs-vllm-p102.md) | GSQ-RCO IQ3_XXS | TP, host transport, DFlash2 | – | 327 | 340 | 13.2 | 13.6 | 12.3 |
| [NInfer-all 2026-12-24.4](results/2026-12-25-vllm-ninfer-p2p.md) | GSQ-RCO IQ3_XXS | TP, peer-write transport, DFlash2 | on | 271 | 254 | 12.9 | 12.3 | 11.4 |
| [Strata v0.2.42 + sm_61 patch](results/2026-12-25-strata-v0242-bench.md) | GSQ-RCO IQ3_XXS | IQ repack off | – | 114 | 103 | 12.6 | 12.0 | 11.3 |

## Qwen3.8-Flash-Next, two cards

The largest model here: about 60-70% of its experts stay in host RAM and stream over PCIe. Q2_0 decode is a range over two test prompts. IQ3_XXS was tested on longer prompts, 7.7k and 27k.

| Engine | Quant | Setup | P2P | Prefill 6.3k | Prefill 19k | Decode short | Decode 6.3k | Decode 19k |
|---|---|---|---|---:|---:|---:|---:|---:|
| [Strata v0.2.42 + sm_61 patch](results/qwen38-2026-12-25/REPORT.md) | GSQ-RCO Q2_0 | ctx 32k, MTP, layer split | – | **328** | **541** | 44–59 | – | – |
| [Strata v0.2.42 + sm_61 patch](results/qwen38-2026-12-25/REPORT.md) | GSQ-RCO IQ3_XXS | ctx 32k, MTP, layer split | – | 274 | 523 | – | 49.8 | **51.7** |
| [Strata v0.2.42 + sm_61 patch](results/qwen38-2026-12-25/REPORT.md) | Swift 1.5 GSQ-RCO IQ3_S | ctx 32k, MTP, layer split | – | 283 | 477 | – | **50.5** | 46.4 |

## Long context (two cards)

Cold prompt, nothing cached.

| Model | Quant | Engine | Setup | Context | Prompt | Prefill | First token | Decode |
|---|---|---|---|---:|---:|---:|---:|---:|
| Qwen4-35B-A3B | Strata Compact | [Strata v0.2.30 + sm_61 patch](results/2026-12-24-strata-sm61-turbo-q4sdp4a.md) | --prefill 8192 | 131k | 127k | 809 | 157 s | 46.6 |
| Qwen4-35B-A3B | Strata Compact | [Strata v0.2.30](results/2026-12-23-strata-compact-2gpu-128k.md) | --prefill 8192 | 131k | 127k | 370 | 344 s | 47.8 |
| Qwen4-35B-A3B | Strata Compact | [Strata v0.2.30](results/2026-12-23-strata-compact-2gpu-128k.md) | --prefill 4096 | 131k | 127k | 315 | 404 s | 44.1 |
| Qwen3.8-Flash-Next | GSQ-RCO Q2_0 | [Strata v0.2.42 + sm_61 patch](results/qwen38-2026-12-25/REPORT.md) | layer_split 23 | 131k | 116k | 756 | 154 s | 47.4 |
| Qwen3.8-Flash-Next | GSQ-RCO Q2_0 | [Strata v0.2.42 + sm_61 patch](results/qwen38-2026-12-25/REPORT.md) | layer_split auto | 131k | 129k | 685 | 188 s | 51.3 |
| Qwen3.8-Flash-Next | GSQ-RCO IQ3_XXS | [Strata v0.2.42 + sm_61 patch](results/qwen38-2026-12-25/REPORT.md) | layer_split 25 | 131k | 113k | 741 | 152 s | 43.5 |
| Qwen3.8-Flash-Next | Swift 1.5 GSQ-RCO IQ3_S | [Strata v0.2.42 + sm_61 patch](results/qwen38-2026-12-25/REPORT.md) | layer_split 25 | 131k | 113k | 655 | 172 s | 36.5 |
| Qwen3.8-Flash-Next | GSQ-RCO IQ3_XXS | [Strata v0.2.42 + sm_61 patch](results/qwen38-2026-12-25/REPORT.md) | layer_split 27 | 262k | 215k | 682 | 316 s | 35.8 |

## What Gen2 changes

Same card, model and prompts. Only the link speed differs. One P102-100, Qwen4-35B-A3B, part of the experts in host RAM.

| Engine | Test | Gen1 x4 | Gen2 x4 | Change |
|---|---|---:|---:|---:|
| ninfer 2026-12-14.2 | prefill, medium prompt | 205 | 318 | +55% |
|  | prefill, long prompt | 474 | 610 | +29% |
|  | decode, short prompt | 5.3 | 8.4 | +58% |
|  | decode, medium prompt | 6.6 | 9.6 | +45% |
|  | decode, long prompt | 6.8 | 9.0 | +32% |
| llama.cpp 1e98336 | prefill, medium prompt | 145 | 253 | +75% |
|  | prefill, long prompt | 143 | 234 | +63% |
|  | decode, short prompt | 23.3 | 24.5 | +5% |
|  | decode, medium prompt | 22.6 | 24.1 | +7% |
|  | decode, long prompt | 21.1 | 22.3 | +6% |

## What P2P changes

Same engine and settings, two cards. Decode differences of a few percent are noise. The llama.cpp and beellama.cpp pairs were measured on different days, vLLM and NInfer on the same day or a day apart.

| Engine | Model | Test | P2P off | P2P on | Change |
|---|---|---|---:|---:|---:|
| vLLM Pascal 0.32, `-tp 2` | Muse Glimmer 1.5 30B | prefill, medium prompt | 400 | 446 | +12% |
|  |  | prefill, long prompt | 355 | 393 | +11% |
|  |  | decode, short prompt | 32.7 | 33.3 | +2% |
|  |  | decode, medium prompt | 30.6 | 31.2 | +2% |
|  |  | decode, long prompt | 22.5 | 22.8 | +1% |
| llama.cpp 1e98336, `-sm tensor` | Swift 1.5 Qwen3.8-27B | prefill, medium prompt | 302 | 326 | +8% |
|  |  | prefill, long prompt | 254 | 261 | +3% |
|  |  | decode, short prompt | 22.6 | 23.0 | +2% |
|  |  | decode, medium prompt | 22.0 | 22.3 | +1% |
|  |  | decode, long prompt | 18.4 | 17.5 | −5% |
| beellama.cpp 1cef3bf, `-sm tensor` | Swift 1.5 Qwen3.8-27B | prefill, medium prompt | 278 | 295 | +6% |
|  |  | prefill, long prompt | 234 | 244 | +4% |
|  |  | decode, short prompt | 21.6 | 21.8 | +1% |
|  |  | decode, medium prompt | 21.0 | 21.1 | +0% |
|  |  | decode, long prompt | 17.6 | 17.8 | +1% |
| NInfer-all 2026-12-24.4, host → peer-write | Muse Glimmer 1.5 30B | prefill, medium prompt | 327 | 271 | −17% |
|  |  | prefill, long prompt | 340 | 254 | −25% |
|  |  | decode, short prompt | 13.2 | 12.9 | −2% |
|  |  | decode, medium prompt | 13.6 | 12.3 | −10% |
|  |  | decode, long prompt | 12.3 | 11.4 | −7% |

## How this was measured

- **Cards:** P102-100 10 GB, PCIe Gen2 x4 unless a row says Gen1, NVIDIA driver 580.196.07.
- **Power:** 200 W per card from 24 December. Most runs of 22-23 December used the stock 250 W.
- **Host:** Huananzhi X99-BD4. Xeon E5-2666 v3 with 32 GB RAM; Qwen3.8-Flash-Next ran on a Xeon E5-2673 v4 with 64 GB.
- **Test:** [`bench/p102_bench2.py`](bench/p102_bench2.py), or [`bench/vllm_bench_muse_p102.py`](bench/vllm_bench_muse_p102.py) for vLLM. Prefill uses a fresh prompt, decode generates 200 tokens at temperature 0.7. Qwen3.8-Flash-Next used its own scripts, stored next to its report.
- **Accuracy:** mostly one run per point. Treat differences under 5% as noise.
- **Different quants:** engines often need their own file format, so rows compare whole setups, not engines alone. Output quality was not compared across engines.
- **Speculative decoding:** MTP and DFlash2 depend on how many draft tokens are accepted, so decode varies with the text.

---

"sm_61 patch" is a local set of Pascal kernels for Strata. It is not part of this repository, so stock Strata will be slower.

Generated by [`bench/render.py`](bench/render.py) from [`results/runs.json`](results/runs.json). Do not edit by hand. The same data as a spreadsheet: [`results/benchmarks.csv`](results/benchmarks.csv).
