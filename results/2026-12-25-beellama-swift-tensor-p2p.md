# Swift 1.5 Qwen3.8-27B IQ3_S, beellama.cpp `-sm tensor` с P2P на 2×P102-100

Дата: 2026-12-25. Продолжение `2026-12-24-beellama-swift15-27b.md`: та же
модель (`Swift-1.5-Qwen3.8-27B-GSQ-RCO-IQ3_S.gguf`), тот же бинарь
`/root/dev/llama/beellama/build-p102/bin/llama-server` (`1cef3bf`, sm_61),
флаги `-ngl 99 -c 32768 --jinja -fa on -t 10 -sm tensor`, бенч
`p102_bench2.py ... 8088 3450 27500` (`M=swift`). MTP не использовался.
Условия: P2P включён, Gen2 x4, 200 Вт, lock-p0 (5508 МГц), `gpu-fan.service`.

В логе NCCL: `Channel 00/0 : 0[0] -> 1[1] via P2P/direct pointer` и обратная
сторона, оба канала (NCCL 2.22.3, system libnccl). Т.е. tensor allreduce шёл
через прямой peer-доступ.

| Сценарий                | без P2P (2026-12-24, tensor2) | P2P (2026-12-25) |         Δ |
| ----------------------- | ----------------------------: | ---------------: | --------: |
| prefill 4k (3958 tok)   |                     278.1 t/s |    **295.2 t/s** | **+6.1%** |
| prefill 32k (31243 tok) |                     233.8 t/s |    **243.5 t/s** | **+4.1%** |
| decode short            |                      21.6 t/s |     **21.8 t/s** |     +0.9% |
| decode 4k               |                      21.0 t/s |     **21.1 t/s** |     +0.5% |
| decode 32k              |                      17.6 t/s |     **17.8 t/s** |     +1.1% |

Для сравнения, llama.cpp tensor с P2P (тот же день): prefill 326.2/261.4 t/s,
decode 23.0/22.3/17.5 t/s. beellama tensor с P2P остаётся медленнее llama.cpp
tensor примерно на 7–10% по prefill и ~4–5% по decode, но даёт тот же
небольшой плюс от P2P (prefill +4–6%, decode ~+1%).

Температура в прогоне: GPU0 дошёл до 90 °C к концу, GPU1 69 °C; часовые
частоты 5508 МГц, троттлинга slowdown (93 °C) не было.

JSON: [`p102_bench2_beellama_tensor_p2p_2026-12-25.json`](raw/p102_bench2_beellama_tensor_p2p_2026-12-25.json).
