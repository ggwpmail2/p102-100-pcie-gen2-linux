# Reports and raw data

For the summary tables see [BENCHMARKS.md](../BENCHMARKS.md). This folder holds the details behind them. Reports are working notes, some in English and some in Russian. Paths such as `/root/...` refer to the test machine.

- [`benchmarks.csv`](benchmarks.csv): all summary rows as a spreadsheet
- [`runs.json`](runs.json): source list for the tables, edit this one
- [`raw/`](raw): unedited benchmark output

## Gen2 and P2P

| Date | Report | Language |
|---|---|---|
| 2026-12-22 | [ninfer, Qwen4-35B-A3B: Gen1 against Gen2](2026-12-22-qwen4-q4-gen1-vs-gen2.md) | EN |
| 2026-12-22 | [llama.cpp, Qwen4-35B-A3B: Gen1 against Gen2](2026-12-22-llama-cpp-gen1-vs-gen2.md) | EN |
| 2026-12-25 | [How P2P was enabled and verified](2026-12-25-p2p-enable.md) | RU |
| 2026-12-25 | [P0 lock together with P2P, after a reboot](2026-12-25-lockp0-p2p-reboot.md) | RU |
| 2026-12-25 | [P2P in vLLM and NInfer-all, Muse Glimmer](2026-12-25-vllm-ninfer-p2p.md) | RU |
| 2026-12-25 | [P2P in llama.cpp, Swift 1.5 27B](2026-12-25-llamacpp-swift-tensor-p2p.md) | RU |
| 2026-12-25 | [P2P in beellama.cpp, Swift 1.5 27B](2026-12-25-beellama-swift-tensor-p2p.md) | RU |
| 2026-12-25 | [P2P in Strata and vLLM, Qwen4-35B-A3B](2026-12-25-qwen4-strata-vllm-p2p.md) | RU |

## Models and engines

| Date | Report | Language |
|---|---|---|
| 2026-12-22 | [Strata, Qwen4 on one card](2026-12-22-strata-compact-gen2.md) | EN |
| 2026-12-23 | [llama.cpp and ninfer, Qwen4 on two cards](2026-12-23-dual-p102-2gpu.md) | EN |
| 2026-12-23 | [Strata, Qwen4 on two cards](2026-12-23-strata-compact-2gpu.md) | EN |
| 2026-12-23 | [Strata, Qwen4 with 128k context](2026-12-23-strata-compact-2gpu-128k.md) | EN |
| 2026-12-24 | [Strata with sm_61 kernels, Qwen4](2026-12-24-strata-sm61-turbo-q4sdp4a.md) | EN |
| 2026-12-24 | [Strata CPU pool and Muse Glimmer tuning](2026-12-24-strata-cpu-and-glimmer-tuning.md) | EN |
| 2026-12-24 | [llama.cpp, Swift 1.5 27B](2026-12-24-swift15-27b-llamacpp.md) | EN |
| 2026-12-24 | [beellama.cpp, Swift 1.5 27B](2026-12-24-beellama-swift15-27b.md) | RU |
| 2026-12-24 | [vLLM Pascal, Qwen4 and Muse Glimmer](2026-12-24-vllm-pascal-qwen4-muse.md) | RU |
| 2026-12-24 | [NInfer-all against vLLM, Muse Glimmer](2026-12-24-muse-glimmer-ninfer-vs-vllm-p102.md) | RU |
| 2026-12-25 | [Strata v0.2.42 port](2026-12-25-strata-v0242-sm61.md) | RU |
| 2026-12-25 | [Strata v0.2.42 speed comparison](2026-12-25-strata-v0242-bench.md) | RU |
| 2026-12-26 | [Qwen3.8-Flash-Next on Strata](qwen38-2026-12-25/REPORT.md) | RU |
