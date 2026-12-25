# Qwen4-35B-A3B в Strata и vLLM Pascal на 2×P102 с P2P (2026-12-25)

Условия: 2×P102-100, Gen2 x4, 200 Вт, драйвер 580.196.07 с P2P
(`nvidia-smi topo -p2p r/w = OK`), lock-p0 (5508 МГц), `gpu-fan.service`.
Модели:

- Strata: Qwen4-35B-A3B Compact turbo (Q4S + Q4S prefill DP4A), конфиг
  `strata-qwen4-compact-2gpu-turbo.json` (ctx 32768, prefill 4096), порт 8095.
- vLLM Pascal: Qwen4-35B-A3B UD-IQ3_XXS (GGUF, 28,74 ГБ), `-pp 2`, скрипт
  `/root/serve-pascal-qwen4-iq3xxs.sh` (ctx 8192, KV 1 ГиБ/карту), порт 8092.

## Strata Qwen4 turbo — P2P не используется, результат как без P2P

Strata в этом конфиге — layer split по 2 картам, обмен между картами идёт
через host: в логе `PCIe probe: 1.6 GB/s host->device`, `--peer-device` не
задействован. Поэтому включённый P2P драйвера на скорость не влияет.

| Сценарий                | P2P on (2026-12-25) | без P2P (2026-12-24, два прогона) |
| ----------------------- | ------------------: | --------------------------------: |
| decode short            |            49.2 t/s |                          49.7 / — |
| prefill 4k (3969 tok)   |           435.3 t/s |                     460.6 / 465.9 |
| decode 4k (3980 tok)    |            51.3 t/s |                       50.6 / 49.3 |
| prefill 32k (31254 tok) |           773.0 t/s |                     799.4 / 800.7 |
| decode 32k (14881 tok)  |            48.4 t/s |                       47.2 / 47.9 |

Разница в пределах шума/температуры (prefill −3…−6%, decode +1…+2%);
P2P-выигрыша нет, т.к. layer-split транспорт — host. (У Strata есть отдельный
режим `--peer-device N` — вторая карта как expert-cache tier по P2P; в этом
замере не использовался.)

JSON: [`p102_bench2_strata_qwen4_turbo_p2p_2026-12-25.json`](raw/p102_bench2_strata_qwen4_turbo_p2p_2026-12-25.json).

## vLLM Pascal Qwen4 UD-IQ3_XXS — только PP=2, P2P не даёт выигрыша

- **TP=2 невозможен** для этого GGUF-пути: `NotImplementedError: pascal_gguf
streamed experts support tp=1, ep=1 only` (эксперты в GGUF стримятся, TP не
  поддерживается). Поэтому только `-pp 2`.
- В PP=2 NCCL обменивается только между стадиями (на границе слоёв), объём
  мал; в логах P2P-прогона `via P2P/CUMEM`, без P2P — `via SHM/direct/direct`.
- Первый (холодный) прогон без P2P был медленнее из-за холодного OS page cache
  для экспертов вне VRAM (prefill 199.8 t/s, decode 12.1 t/s — близко к
  прошлому замеру 180/13). После прогрева page cache тёплый прогон **без P2P**
  совпал с P2P-прогоном:

| Запрос (streaming)      |         без P2P, тёплый |   P2P (`via P2P/CUMEM`) |
| ----------------------- | ----------------------: | ----------------------: |
| warmup TTFT (31 tok)    |                  2.08 s |                  2.08 s |
| decode short (200 tok)  |               17.49 t/s |               17.54 t/s |
| prefill 1.6k (1621 tok) | TTFT 3.44 s → 470.7 t/s | TTFT 3.44 s → 470.6 t/s |
| decode 1.6k (200 tok)   |               19.35 t/s |               19.51 t/s |

(Абсолютные цифры выше прошлых 180/13 из-за прогретого page cache/экспертов;
сравнение P2P vs no-P2P — в одинаковых тёплых условиях, разницы нет.)

JSON:

- [`vllm_qwen4_pp2_p2p_2026-12-25.json`](raw/vllm_qwen4_pp2_p2p_2026-12-25.json)
- [`vllm_qwen4_pp2_nop2p_warm_2026-12-25.json`](raw/vllm_qwen4_pp2_nop2p_warm_2026-12-25.json)
- холодный прогон для справки:
  [`vllm_qwen4_pp2_nop2p_2026-12-25.json`](raw/vllm_qwen4_pp2_nop2p_2026-12-25.json)

## Вывод по Qwen4

- **Strata** (layer split, Qwen4 Compact turbo) — P2P не задействован,
  показатели прежние (~435–460 prefill 4k, ~773–799 prefill 32k,
  ~48–51 decode).
- **vLLM Pascal** Qwen4 UD-IQ3_XXS — только PP=2; P2P (`via P2P/CUMEM`) и
  SHM дают одинаковую скорость, т.к. обмен между стадиями мал. TP=2 для GGUF
  экспертов не поддерживается форком.
- P2P остаётся полезен там, где есть частый обмен крупными тензорами на каждом
  слое: vLLM TP2 на dense Muse (+11% prefill) и, слабее, llama.cpp `-sm
tensor` (+8% prefill 4k).
