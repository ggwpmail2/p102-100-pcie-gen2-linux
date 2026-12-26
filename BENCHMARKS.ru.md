# Результаты тестов

[English](BENCHMARKS.md) · [README](README.ru.md)

Все скорости в токенах в секунду, больше — лучше. **Prefill** — как быстро модель читает ваш запрос, от него зависит ожидание первого токена. **Decode** — как быстро она пишет ответ. Жирным выделено лучшее значение в столбце. По клику на движок открывается подробный отчёт.

## Сравнение движков на двух картах

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/engines-dark.svg">
  <img alt="Диаграмма: скорость prefill и decode разных движков на двух P102-100" src="docs/img/engines-light.svg" width="860">
</picture>

## Содержание

- [Qwen4-35B-A3B, две карты](#qwen4-35b-a3b-две-карты)
- [Qwen4-35B-A3B, одна карта](#qwen4-35b-a3b-одна-карта)
- [Swift 1.5 Qwen3.8-27B, две карты](#swift-15-qwen38-27b-две-карты)
- [Muse Glimmer 1.5 30B, две карты](#muse-glimmer-15-30b-две-карты)
- [Qwen3.8-Flash-Next, две карты](#qwen38-flash-next-две-карты)
- [Длинный контекст (две карты)](#длинный-контекст-две-карты)
- [Что даёт Gen2](#что-даёт-gen2)
- [Что даёт P2P](#что-даёт-p2p)
- [Как измеряли](#как-измеряли)

## Qwen4-35B-A3B, две карты

Быстрее всех читает llama.cpp, быстрее всех пишет Strata с патчем. В vLLM все 256 экспертов на слой не влезают в 2×10 ГБ, поэтому он отстаёт. vLLM проверяли на запросе 1,6k вместо 4k; 471 t/s получается с прогретым дисковым кешем, холодный прогон дал 200.

| Движок | Квант | Настройка | P2P | Prefill 4.0k | Prefill 31k | Decode, короткий | Decode 4.0k | Decode 31k |
|---|---|---|---|---:|---:|---:|---:|---:|
| [llama.cpp 1e98336](results/2026-12-23-dual-p102-2gpu.md) | GSQ-RCO IQ3_XXS | layer split, all on GPU | – | **1200** | **959** | 50.1 | 48.2 | 41.4 |
| [Strata v0.2.42 + sm_61 patch](results/2026-12-25-strata-v0242-bench.md) | Strata Compact | layer split, MTP, all on GPU | – | 436 | 755 | **59.1** | **61.3** | **62.5** |
| [Strata v0.2.30 + sm_61 patch](results/2026-12-24-strata-sm61-turbo-q4sdp4a.md) | Strata Compact | layer split, MTP, all on GPU | – | 466 | 801 | 49.7 | 49.3 | 47.9 |
| [Strata v0.2.30](results/2026-12-23-strata-compact-2gpu.md) | Strata Compact | layer split, MTP, all on GPU | – | 294 | 485 | 49.4 | 49.5 | 49.1 |
| [ninfer 2026-12-14.2](results/2026-12-23-dual-p102-2gpu.md) | UD-Q4_K_M | 2 stages, 8 GB experts in RAM, MTP | – | 440 | 787 | 14.5 | 19.7 | 21.1 |
| [vLLM Pascal 0.32](results/2026-12-25-qwen4-strata-vllm-p2p.md) | UD-IQ3_XXS | -pp 2, warm page cache | да | 471 | – | 17.5 | 19.5 | – |
| [vLLM Pascal 0.32](results/2026-12-24-vllm-pascal-qwen4-muse.md) | UD-Q4_K_XL | -pp 2, experts streamed | – | 68.0 | – | – | 2.7 | – |

## Qwen4-35B-A3B, одна карта

| Движок | Квант | Настройка | Шина | Prefill 4.0k | Prefill 31k | Decode, короткий | Decode 4.0k | Decode 31k |
|---|---|---|---|---:|---:|---:|---:|---:|
| [llama.cpp 1e98336](results/2026-12-22-llama-cpp-gen1-vs-gen2.md) | GSQ-RCO IQ3_XXS | -ncmoe 24 | Gen1 x4 | 145 | 143 | 23.3 | 22.6 | 21.1 |
| [llama.cpp 1e98336](results/2026-12-22-llama-cpp-gen1-vs-gen2.md) | GSQ-RCO IQ3_XXS | -ncmoe 24 | Gen2 x4 | 253 | 234 | **24.5** | **24.1** | **22.3** |
| [llama.cpp 1e98336](results/2026-12-22-llama-cpp-gen1-vs-gen2.md) | GSQ-RCO IQ3_XXS | -cmoe | Gen2 x4 | 167 | 164 | 18.5 | 18.1 | 17.4 |
| [ninfer 2026-12-14.2](results/2026-12-22-qwen4-q4-gen1-vs-gen2.md) | UD-Q4_K_M | experts in RAM, MTP | Gen1 x4 | 205 | 474 | 5.3 | 6.6 | 6.8 |
| [ninfer 2026-12-14.2](results/2026-12-22-qwen4-q4-gen1-vs-gen2.md) | UD-Q4_K_M | experts in RAM, MTP | Gen2 x4 | **318** | **610** | 8.4 | 9.6 | 9.0 |
| [strata-q4-lite 0.1.79](results/2026-12-22-strata-compact-gen2.md) | Strata Compact | MTP, 28% experts in RAM | Gen2 x4 | 43.6 | 47.3 | 5.0 | 5.3 | 3.8 |

## Swift 1.5 Qwen3.8-27B, две карты

Плотная модель. Для длинных запросов лучше деление по слоям (layer), для длинных ответов — tensor.

| Движок | Квант | Настройка | P2P | Prefill 4.0k | Prefill 31k | Decode, короткий | Decode 4.0k | Decode 31k |
|---|---|---|---|---:|---:|---:|---:|---:|
| [llama.cpp 1e98336](results/2026-12-24-swift15-27b-llamacpp.md) | GSQ-RCO IQ3_S | layer split | – | **376** | **338** | 15.0 | 14.6 | 12.5 |
| [llama.cpp 1e98336](results/2026-12-24-swift15-27b-llamacpp.md) | GSQ-RCO IQ3_S | -sm tensor | – | 302 | 254 | 22.6 | 22.0 | **18.4** |
| [llama.cpp 1e98336](results/2026-12-25-llamacpp-swift-tensor-p2p.md) | GSQ-RCO IQ3_S | -sm tensor | да | 326 | 261 | **23.0** | **22.3** | 17.5 |
| [beellama.cpp 1cef3bf](results/2026-12-24-beellama-swift15-27b.md) | GSQ-RCO IQ3_S | layer split | – | 312 | 261 | 14.1 | 13.7 | 11.9 |
| [beellama.cpp 1cef3bf](results/2026-12-24-beellama-swift15-27b.md) | GSQ-RCO IQ3_S | layer split, MTP n=1 | – | 229 | 166 | 20.2 | 19.6 | 16.3 |
| [beellama.cpp 1cef3bf](results/2026-12-24-beellama-swift15-27b.md) | GSQ-RCO IQ3_S | -sm tensor | – | 278 | 234 | 21.6 | 21.0 | 17.6 |
| [beellama.cpp 1cef3bf](results/2026-12-25-beellama-swift-tensor-p2p.md) | GSQ-RCO IQ3_S | -sm tensor | да | 295 | 244 | 21.8 | 21.1 | 17.8 |

## Muse Glimmer 1.5 30B, две карты

Плотная модель. Для чата и агентов берите `-tp 2`, для длинных холодных запросов — `-pp 2`. NInfer-all с `--tensor-parallel-prompt-partials int8` даёт 381–400 t/s prefill на среднем запросе; веса делили через `--tensor-split 45,55`.

| Движок | Квант | Настройка | P2P | Prefill 2.4k | Prefill 15k | Decode, короткий | Decode 2.4k | Decode 15k |
|---|---|---|---|---:|---:|---:|---:|---:|
| [vLLM Pascal 0.32](results/2026-12-25-vllm-ninfer-p2p.md) | INT4 | -tp 2 | да | 446 | 393 | **33.3** | **31.2** | **22.8** |
| [vLLM Pascal 0.32](results/2026-12-25-vllm-ninfer-p2p.md) | INT4 | -tp 2 | – | 400 | 355 | 32.7 | 30.6 | 22.5 |
| [vLLM Pascal 0.32](results/2026-12-24-muse-glimmer-ninfer-vs-vllm-p102.md) | INT4 | -pp 2 | – | **641** | **638** | 22.0 | 20.8 | 16.5 |
| [NInfer-all 2026-12-24.4](results/2026-12-24-muse-glimmer-ninfer-vs-vllm-p102.md) | GSQ-RCO IQ3_XXS | TP, host transport, DFlash2 | – | 327 | 340 | 13.2 | 13.6 | 12.3 |
| [NInfer-all 2026-12-24.4](results/2026-12-25-vllm-ninfer-p2p.md) | GSQ-RCO IQ3_XXS | TP, peer-write transport, DFlash2 | да | 271 | 254 | 12.9 | 12.3 | 11.4 |
| [Strata v0.2.42 + sm_61 patch](results/2026-12-25-strata-v0242-bench.md) | GSQ-RCO IQ3_XXS | IQ repack off | – | 114 | 103 | 12.6 | 12.0 | 11.3 |

## Qwen3.8-Flash-Next, две карты

Самая большая модель здесь: около 60–70% экспертов лежат в оперативной памяти и идут через PCIe. Decode у Q2_0 — диапазон по двум тестовым запросам. IQ3_XXS проверяли на запросах длиннее: 7,7k и 27k.

| Движок | Квант | Настройка | P2P | Prefill 6.3k | Prefill 19k | Decode, короткий | Decode 6.3k | Decode 19k |
|---|---|---|---|---:|---:|---:|---:|---:|
| [Strata v0.2.42 + sm_61 patch](results/qwen38-2026-12-25/REPORT.md) | GSQ-RCO Q2_0 | ctx 32k, MTP, layer split | – | **328** | **541** | 44–59 | – | – |
| [Strata v0.2.42 + sm_61 patch](results/qwen38-2026-12-25/REPORT.md) | GSQ-RCO IQ3_XXS | ctx 32k, MTP, layer split | – | 274 | 523 | – | 49.8 | **51.7** |
| [Strata v0.2.42 + sm_61 patch](results/qwen38-2026-12-25/REPORT.md) | Swift 1.5 GSQ-RCO IQ3_S | ctx 32k, MTP, layer split | – | 283 | 477 | – | **50.5** | 46.4 |

## Длинный контекст (две карты)

Холодный запрос, в кеше ничего нет.

| Модель | Квант | Движок | Настройка | Контекст | Запрос | Prefill | Первый токен | Decode |
|---|---|---|---|---:|---:|---:|---:|---:|
| Qwen4-35B-A3B | Strata Compact | [Strata v0.2.30 + sm_61 patch](results/2026-12-24-strata-sm61-turbo-q4sdp4a.md) | --prefill 8192 | 131k | 127k | 809 | 157 с | 46.6 |
| Qwen4-35B-A3B | Strata Compact | [Strata v0.2.30](results/2026-12-23-strata-compact-2gpu-128k.md) | --prefill 8192 | 131k | 127k | 370 | 344 с | 47.8 |
| Qwen4-35B-A3B | Strata Compact | [Strata v0.2.30](results/2026-12-23-strata-compact-2gpu-128k.md) | --prefill 4096 | 131k | 127k | 315 | 404 с | 44.1 |
| Qwen3.8-Flash-Next | GSQ-RCO Q2_0 | [Strata v0.2.42 + sm_61 patch](results/qwen38-2026-12-25/REPORT.md) | layer_split 23 | 131k | 116k | 756 | 154 с | 47.4 |
| Qwen3.8-Flash-Next | GSQ-RCO Q2_0 | [Strata v0.2.42 + sm_61 patch](results/qwen38-2026-12-25/REPORT.md) | layer_split auto | 131k | 129k | 685 | 188 с | 51.3 |
| Qwen3.8-Flash-Next | GSQ-RCO IQ3_XXS | [Strata v0.2.42 + sm_61 patch](results/qwen38-2026-12-25/REPORT.md) | layer_split 25 | 131k | 113k | 741 | 152 с | 43.5 |
| Qwen3.8-Flash-Next | Swift 1.5 GSQ-RCO IQ3_S | [Strata v0.2.42 + sm_61 patch](results/qwen38-2026-12-25/REPORT.md) | layer_split 25 | 131k | 113k | 655 | 172 с | 36.5 |
| Qwen3.8-Flash-Next | GSQ-RCO IQ3_XXS | [Strata v0.2.42 + sm_61 patch](results/qwen38-2026-12-25/REPORT.md) | layer_split 27 | 262k | 215k | 682 | 316 с | 35.8 |

## Что даёт Gen2

Та же карта, модель и запросы, отличается только скорость шины. Одна P102-100, Qwen4-35B-A3B, часть экспертов в оперативной памяти.

| Движок | Тест | Gen1 x4 | Gen2 x4 | Разница |
|---|---|---:|---:|---:|
| ninfer 2026-12-14.2 | prefill, средний запрос | 205 | 318 | +55% |
|  | prefill, длинный запрос | 474 | 610 | +29% |
|  | decode, короткий запрос | 5.3 | 8.4 | +58% |
|  | decode, средний запрос | 6.6 | 9.6 | +45% |
|  | decode, длинный запрос | 6.8 | 9.0 | +32% |
| llama.cpp 1e98336 | prefill, средний запрос | 145 | 253 | +75% |
|  | prefill, длинный запрос | 143 | 234 | +63% |
|  | decode, короткий запрос | 23.3 | 24.5 | +5% |
|  | decode, средний запрос | 22.6 | 24.1 | +7% |
|  | decode, длинный запрос | 21.1 | 22.3 | +6% |

## Что даёт P2P

Тот же движок и настройки, две карты. Разница decode в несколько процентов — шум. Пары llama.cpp и beellama.cpp сняты в разные дни, vLLM и NInfer — в один день или с разницей в день.

| Движок | Модель | Тест | Без P2P | С P2P | Разница |
|---|---|---|---:|---:|---:|
| vLLM Pascal 0.32, `-tp 2` | Muse Glimmer 1.5 30B | prefill, средний запрос | 400 | 446 | +12% |
|  |  | prefill, длинный запрос | 355 | 393 | +11% |
|  |  | decode, короткий запрос | 32.7 | 33.3 | +2% |
|  |  | decode, средний запрос | 30.6 | 31.2 | +2% |
|  |  | decode, длинный запрос | 22.5 | 22.8 | +1% |
| llama.cpp 1e98336, `-sm tensor` | Swift 1.5 Qwen3.8-27B | prefill, средний запрос | 302 | 326 | +8% |
|  |  | prefill, длинный запрос | 254 | 261 | +3% |
|  |  | decode, короткий запрос | 22.6 | 23.0 | +2% |
|  |  | decode, средний запрос | 22.0 | 22.3 | +1% |
|  |  | decode, длинный запрос | 18.4 | 17.5 | −5% |
| beellama.cpp 1cef3bf, `-sm tensor` | Swift 1.5 Qwen3.8-27B | prefill, средний запрос | 278 | 295 | +6% |
|  |  | prefill, длинный запрос | 234 | 244 | +4% |
|  |  | decode, короткий запрос | 21.6 | 21.8 | +1% |
|  |  | decode, средний запрос | 21.0 | 21.1 | +0% |
|  |  | decode, длинный запрос | 17.6 | 17.8 | +1% |
| NInfer-all 2026-12-24.4, host → peer-write | Muse Glimmer 1.5 30B | prefill, средний запрос | 327 | 271 | −17% |
|  |  | prefill, длинный запрос | 340 | 254 | −25% |
|  |  | decode, короткий запрос | 13.2 | 12.9 | −2% |
|  |  | decode, средний запрос | 13.6 | 12.3 | −10% |
|  |  | decode, длинный запрос | 12.3 | 11.4 | −7% |

## Как измеряли

- **Карты:** P102-100 10 ГБ, PCIe Gen2 x4, если в строке не указан Gen1, драйвер NVIDIA 580.196.07.
- **Мощность:** 200 Вт на карту с 24 декабря. Большинство замеров 22–23 декабря сделано на штатных 250 Вт.
- **Компьютер:** Huananzhi X99-BD4. Xeon E5-2666 v3 и 32 ГБ памяти; Qwen3.8-Flash-Next тестировали на Xeon E5-2673 v4 с 64 ГБ.
- **Тест:** [`bench/p102_bench2.py`](bench/p102_bench2.py), для vLLM — [`bench/vllm_bench_muse_p102.py`](bench/vllm_bench_muse_p102.py). Prefill меряется на новом запросе, decode — на ответе в 200 токенов при температуре 0.7. Для Qwen3.8-Flash-Next свои скрипты, они лежат рядом с её отчётом.
- **Точность:** в основном один прогон на точку. Разницу меньше 5% считайте шумом.
- **Разные кванты:** движкам часто нужен свой формат файла, поэтому строки сравнивают связку целиком, а не движок отдельно. Качество ответов между движками не сравнивали.
- **Спекулятивная генерация:** скорость с MTP и DFlash2 зависит от доли принятых черновиков, поэтому decode меняется от текста к тексту.

---

«sm_61 patch» — локальный набор ядер под Pascal для Strata. В этот репозиторий он не входит, обычная Strata будет медленнее.

Файл собран скриптом [`bench/render.py`](bench/render.py) из [`results/runs.json`](results/runs.json), руками его не правят. Те же данные таблицей: [`results/benchmarks.csv`](results/benchmarks.csv).
