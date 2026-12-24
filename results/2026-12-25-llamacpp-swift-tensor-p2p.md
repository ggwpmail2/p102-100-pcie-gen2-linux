# Swift 1.5 Qwen3.8-27B IQ3_S, llama.cpp `-sm tensor` с P2P на 2×P102-100

Дата: 2026-12-25. Хост 192.168.1.131 (2×P102-100 10 ГБ, Gen2 x4, 200 Вт,
P2P включён, lock-p0: обе карты 5508 МГц в ходе замера), CT100.
Та же методика, модель, бинарь и флаги, что в
[`2026-12-24-swift15-27b-llamacpp.md`](2026-12-24-swift15-27b-llamacpp.md):
upstream llama.cpp `1e98336` (`/root/dev/llama-q4/build-p102/bin/llama-server`),
`Swift-1.5-Qwen3.8-27B-GSQ-RCO-IQ3_S.gguf`, `-ngl 99 -c 32768 --jinja -fa on
-t 10 -sm tensor`, `p102_bench2.py` (W4=3450, W32=27500).

## Что изменилось относительно прошлого замера

- Включён P2P между картами (конфиг в `/etc/modprobe.d/99-p102-gen2.conf`;
  сначала прогрет/перезагружен, `nvidia-smi topo -p2p r/w = OK`).
- Сервер запущен с `NCCL_P2P_DISABLE=0 NCCL_P2P_LEVEL=PHB NCCL_IB_DISABLE=1`.
  В логе NCCL 2.22.3: `Channel 00/0 : 0[0] -> 1[1] via P2P/direct pointer`
  и обратная сторона, оба канала — т.е. tensor allreduce реально шёл через
  прямой peer-доступ, не через host/SHM.
- Память обеих карт 5508 МГц (lock-p0; tensor-режим сам по себе на 405 МГц
  память не разгонял).

## Результаты

| Сценарий         | Контекст (ток) | без P2P (2026-12-24) |         P2P (2026-12-25) |         Δ |
| ---------------- | -------------: | -------------------: | -----------------------: | --------: |
| **prefill 4k**   |          3,958 |  301.7 t/s (13.47 s) |  **326.2 t/s** (12.47 s) | **+8.1%** |
| **prefill 32k**  |         31,243 | 254.4 t/s (123.49 s) | **261.4 t/s** (120.22 s) | **+2.8%** |
| **decode short** |            ~40 |    22.6 t/s (9.56 s) |    **23.0 t/s** (9.37 s) |     +1.8% |
| **decode 4k**    |          3,980 |   22.0 t/s (11.54 s) |   **22.3 t/s** (11.29 s) |     +1.4% |
| **decode 32k**   |         31,265 |   18.4 t/s (14.35 s) |   **17.5 t/s** (14.91 s) |     −4.9% |

Для сравнения, layer split на той же модели (без P2P, 2026-12-24):
prefill 4k **375.8**, 32k **338.5** t/s; decode 15.0/14.6/12.5 t/s.
С P2P tensor split по-прежнему медленнее layer на prefill (326 vs 376,
261 vs 338) и ~1.5× быстрее на decode (~23 vs ~15).

## Вывод

P2P работает в tensor-режиме llama.cpp (NCCL `via P2P/direct pointer`),
но выигрыш небольшой: prefill 4k +8%, 32k +3%, decode — в пределах шума
(одиночный прогон, разброс ±5%). Баланс layer/tensor почти не изменился:
для длинных промптов layer лучше, для decode — tensor. Прирост от P2P
ограничен объёмом обмена на слой и вычислительной частью, а не каналом
Gen2 x4; для больших MoE/TP стоит проверять отдельно.

## Сырые данные

- [`p102_bench2_swift_iq3s_ts_p2p_2026-12-25.json`](p102_bench2_swift_iq3s_ts_p2p_2026-12-25.json)
- Прошлый замер без P2P:
  [`p102_bench2_swift_iq3s_tensor_2026-12-24.json`](p102_bench2_swift_iq3s_tensor_2026-12-24.json),
  [`p102_bench2_swift_iq3s_layer_2026-12-24.json`](p102_bench2_swift_iq3s_layer_2026-12-24.json)
