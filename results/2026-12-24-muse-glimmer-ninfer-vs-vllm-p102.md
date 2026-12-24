# Muse Glimmer 1.5 30B на 2×P102: NInfer-all против vLLM Pascal (2026-12-24)

Оборудование: 2× P102-100 (GP102, sm_61, 10 ГБ), обе PCIe Gen2 x4 (5.0 GT/s), лимит мощности 200 Вт, драйвер 580.196.07, CUDA 12.9/12.4, CT100.
Промпты: тот же набор, что в `p102_bench2.py`: W4=2050 слов (~2,4k токенов), W32=14000 слов (~15,4k токенов), `decode_*` — 200 новых токенов при temp 0.7.

## Итог

**vLLM Pascal быстрее NInfer на sm_61:**

- лучший decode — **TP2: 32,8 / 30,8 / 22,5 ток/с** (short / 4k / 15,4k) против **13,2–13,6 / 12,3** у NInfer (2,4×);
- лучший prefill — **PP2: 641 / 638 ток/с** против **381–400** у NInfer (+60%). У TP2 prefill 407 / 364 ток/с.

Выбор:

- **TP2 (`-tp 2 --disable-custom-all-reduce`)** — для чата/агента: важнее decode, префикс диалога переиспользуется;
- **PP2 (`-pp 2`)** — если часто длинные холодные промпты (15k: TTFT 24 с против 42 с).
- Сервер на момент отчёта поднят в TP2 на порту 8093 (`/root/serve-pascal-muse-tp.sh`).

## Важно: часы памяти P102

vLLM на холодных картах (mem clock 405 МГц) даёт **3,4–6 ток/с** decode и prefill 2,8× медленнее. Часы не поднимаются сами даже под 100% SM-нагрузкой. Прогрев: перед стартом vLLM прогнать короткую нагрузку (llama-server на Swift или уже прогретая карта) — после этого оба GPU держат **5508 МГц** и vLLM показывает штатные 22–33 ток/с. NInfer сам прогревал часы при старте/нагрузке. Во всех таблицах ниже vLLM — с прогретыми часами (5508), если не указано иное.

## NInfer-all 2026-12-24.4 + `WaveCut/Muse-Glimmer-1.5-30B-GSQ-RCO-IQ3_XXS-NInfer-all`

Пак: 15,13 ГиБ (`Muse-Glimmer-1.5-30B-GSQ-RCO-IQ3_XXS-ninferall-v4.ninfer`, `/root/models-muse-glimmer-ninfer/`), бинарь `/root/dev/ninfer-all/ext/ninfer-linux-x64-cuda12.9-sm60-61-70-75-80-86-89-a6d1d222c949/`. Первый старт ~3 мин калибровал маршруты под `nvidia-p102-100-sm61` (кэш в `/root/.cache/ninfer/device-profiles.json`).

Запуск: `--devices 0,1 --tensor-parallel --tensor-parallel-transport host --embedding-residency host --kv-dtype int8 --max-context 65536 --max-concurrency 1`, без `--vision`, контекст 64k (KV int8 597 МиБ).

### Авто-сплит кривой

Без `--tensor-split` движок отдал GPU0 только **MLP rows 0–1023 (5%)**, GPU1 — **1024–19967 (95%)** (attention пополам: по KV-голове; на GPU0 ещё голова и DFlash2-драфтер). GPU1 — 100% SM, 176–200 Вт; GPU0 — 70–95% SM, ~90–125 Вт. Ссылки у обеих карт одинаковые (5 GT/s x4), так что это дело авто-подбора долей.

### Сплит и флаги (TS=45,55 — лучший)

| Конфиг NInfer | MLP rows GPU0/1 | prefill 4k | prefill 15,4k | decode short/4k/15,4k         |
| ------------- | --------------- | ---------- | ------------- | ----------------------------- |
| auto          | 1024 / 18944    | 231        | 236           | 7,9 / 7,5 / 7,9               |
| TS=1,1        | 9728 / 10240    | 332,6      | 344,5         | 12,5 / 11,4 / 12,9            |
| **TS=45,55**  | 9216 / 10752    | 326,9      | 339,5         | **13,2 / 13,6 / 12,3**        |
| TS=40,60      | 8192 / 11776    | 314,0      | —             | 9,8 (4k, draft accept 36/219) |

Плюс `--tensor-parallel-prompt-partials int8` (обмен частичными суммами промпта через host; влияет только на prefill): prefill_4k **381–400 ток/с** (+18–22% к 327; на кэшированном продолжении 215→278). Качество: по докам NInfer PPL 5.943→5.945.

Перебор DFlash2-драфтов (decode_4k, 200 токенов, temp 0.7):

| `--draft-tokens` | none | 1    | 2    | **3**         | 4    | 5    | 7    |
| ---------------- | ---- | ---- | ---- | ------------- | ---- | ---- | ---- |
| decode, ток/с    | 11,3 | 12,6 | 12,0 | **13,2–13,6** | 10,6 | 10,6 | 10,2 |

Дефолтные 3 драфта — оптимум; больше только добавляет стоимость верификации на медленных ядрах. `--lookup-ngram`/`--ngram-draft-tokens` для Muse недоступны (лог NInfer).

**Лучший NInfer:** `TS=45,55`, `--tensor-parallel-prompt-partials int8`, `--spec dflash2 --draft-tokens 3` → prefill ~381–400 (4k), decode ~13,6 (4k) / 12,3 (15,4k).
JSON: `p102_bench2_ninfer_muse_ts11.json`, `p102_bench2_ninfer_muse_ts4555.json`. Скрипт: `scripts/serve-ninfer-muse-p102.sh`.

## vLLM Pascal (`/root/serve-pascal-muse.sh` / `/root/serve-pascal-muse-tp.sh`)

Модель `/root/models-muse-glimmer` (INT4 safetensors, `--language-model-only`, `--kv-cache-dtype int4_per_token_head --kv-cache-dtype-skip-layers sliding_window`, `--max-model-len 601600`, `--compilation-config {"mode":0,"cudagraph_mode":"FULL_DECODE_ONLY"}`, `--gpu-memory-utilization 0.92 --max-num-seqs 1`, `--reasoning-parser/--tool-call-parser muse_glimmer --enable-auto-tool-choice`). На sm_61 vLLM выбирает `PascalDP4AW4A8LinearKernel` (affine W4, DP4A, `pascal_w4a8_gemm.cu`).

| Конфиг (часы 5508)                                       | prefill 4k | prefill 15,4k | decode short | decode 4k | decode 15,4k |
| -------------------------------------------------------- | ---------- | ------------- | ------------ | --------- | ------------ |
| **PP2** (`-pp 2`, 512 ток.)                              | **641,3**  | **638,0**     | 22,0         | 20,8      | 16,5         |
| **TP2** (`-tp 2 --disable-custom-all-reduce`)            | 406,8      | 364,1         | **32,8**     | **30,8**  | **22,5**     |
| TP2 + `--max-num-batched-tokens 1024`                    | 406,6      | 365,5         | 32,8         | 30,7      | 22,4         |
| TP2 + `PASCAL_DP4A_BACKEND=cuda PASCAL_DP4A_NUM_WARPS=8` | 406,9      | 363,5         | 32,8         | 30,8      | 22,5         |
| TP2 + `PASCAL_TP_HOST_REDUCE=1` (BATCH=256)              | 349,0      | 307,1         | 32,4         | 30,5      | 22,3         |

Выводы:

- PP2 и TP2 меряются на прогретых часах; без прогрева (405 МГц) vLLM даёт ~3,4 ток/с decode.
- `PASCAL_DP4A_*` env не влияют: Muse INT4 идёт через `affine_w4/pascal_w4a8_gemm.cu`, а не `scaled_mm/pascal_dp4a.py`.
- `PASCAL_TP_HOST_REDUCE=1` требует убрать `--disable-custom-all-reduce` (тогда vLLM выбирает `['PASCAL_HOST']`, CustomAllreduce не создаётся). С BATCH=512 падает OOM на profile_run (просит 20 МБ при свободных 8 МБ); с BATCH=256 стартует, но выигрыша нет — только хуже prefill.
- `--max-num-batched-tokens 1024` без эффекта.
- Шаблон Muse использует `reasoning_effort` (low/medium/high/xhigh, дефолт xhigh), а не `enable_thinking`; vLLM-бенч шёл с дефолтным xhigh (в 200 токенов упирались reasoning-токены), NInfer-бенч — с `enable_thinking:false` (в логе NInfer «thinking off»). Скорости токенов сравнимы, но для продакшна на vLLM задавать `reasoning_effort`.
- Для честного сравнения prefill на vLLM TTFT≈prompt/streaming; `decode_15k` падает из-за стоимости attention на длинном контексте (int4 KV).

JSON: `vllm_muse_p102_pp2_warm.json`, `vllm_muse_p102_tp2.json`, `vllm_muse_p102_tp2_b1024.json`, `vllm_muse_p102_tp2_cuda_w8.json`, `vllm_muse_p102_tp2_hostreduce.json`. Скрипты: `scripts/vllm_bench_muse_p102.py`, `scripts/serve-pascal-muse-tp.sh` (PP2-скрипт остался `/root/serve-pascal-muse.sh`).
