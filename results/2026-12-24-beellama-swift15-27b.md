# Swift 1.5 Qwen3.8-27B (IQ3_S) на 2×P102-100: beellama.cpp против llama.cpp (2026-12-24)

Продолжение отчёта `2026-12-24-swift15-27b-llamacpp.md` (те же модель, стенд и
харнесс). Цель: те же замеры на `Anbeeld/beellama.cpp` (`1cef3bf`, 0.4.9-dev,
сборка sm_61 `/root/dev/llama/beellama/build-p102/bin/llama-server`, в
`/root/dev/llama/beellama`).

## Стенд и модель

- Хост 131, LXC 100, 2 × P102-100 10 ГБ (обе PCIe Gen2 x4), лимит 200 Вт,
  CUDA 13.0 / драйвер 580.196.07.
- Модель `ukisai/Swift-1.5-Qwen3.8-27B-GSQ-RCO-GGUF` (перекачана в
  `/root/models-swift` в CT100):
  - `Swift-1.5-Qwen3.8-27B-GSQ-RCO-IQ3_S.gguf` — 11 771 546 912 Б,
    SHA256 `1333c6ea70ef348d4ac6d62732772e8ad6571ac5b3754c14ed54f1a0d904a786`
  - `Swift-1.5-Qwen3.8-27B-GSQ-RCO-IQ3_S-mtp.gguf` — 12 120 016 896 Б,
    SHA256 `9aecf1cd41b2cb2f32a74e0d889e33855ebef43b26f43b43f5720239e677e5`
- Флаги: `-ngl 99 -c 32768 --jinja -fa on -t 10`; layer split по умолчанию,
  tensor — `-sm tensor`; MTP — `--spec-type draft-mtp --spec-draft-n-max 1`
  (файл `-mtp`).
- Бенч: `p102_bench2.py <label> 8088 3450 27500` (те же промпты 3 958 и
  31 243 ток., decode 200 ток. temp 0.7, `M=swift`).
- **Часы памяти P102.** Как и раньше, карта после idle сидит на 405 МГц и
  decode падает до ~2–3 t/s. Здесь выяснилось: в MTP-режиме (и на части
  запусков) 405 МГц не поднимаются сами ни от запросов, ни от 90-секундной
  копирующей нагрузки. Рабочий приём — загрузить/прогнать обычный (не-MTP)
  сервер, погасить его и сразу поднять целевой; перед бенчем проверять
  `clocks.mem = 5508` на обеих. Все числа ниже сняты при 5508 МГц на обеих;
  скрипт с попытками — `scripts/beellama_swift_bench.sh` (итерация до 5 раз).
- В tensor-режиме beellama пишет `failed to fit params ... SPLIT_MODE_TENSOR,
abort`, но грузится (7293/7293 МиБ) и работает.

## Результаты (t/s)

| Сценарий                | llama.cpp layer | beellama layer (2 прогона) | llama.cpp tensor | beellama tensor (чистый прогон) | beellama MTP n1, layer |
| ----------------------- | --------------: | -------------------------: | ---------------: | ------------------------------: | ---------------------: |
| prefill 4k (3 958)      |           375.8 |              314.8 / 312.1 |            301.7 |                           278.1 |                  229.1 |
| prefill 32k (31 243)    |           338.5 |              262.6 / 261.2 |            254.4 |                           233.8 |                  165.6 |
| decode short            |            15.0 |                14.2 / 14.1 |             22.6 |                            21.6 |               **20.2** |
| decode 4k               |            14.6 |                13.8 / 13.7 |             22.0 |                            21.0 |               **19.6** |
| decode 32k (на глубине) |            12.5 |                11.9 / 11.9 |             18.4 |                            17.6 |               **16.3** |
| VRAM GPU0/1, МиБ        |    ≈6.8/7.7 ГиБ |                  6965/7871 |                — |                       7293/7293 |              7441/8547 |

- **MTP в beellama работает**; upstream llama.cpp в прошлом тесте этот
  заголовок игнорировал (`draft None/None`). Приём: decode_short 84/115 (73%),
  decode_4k 85/114 (75%), decode_32k 88/110 (80%), средняя длина ~1.7–1.8.
  Против beellama layer без MTP: decode +37–43%; против llama.cpp layer:
  +34–35%. Но prefill в MTP-режиме beellama ниже (229.1 / 165.6 против
  312.1 / 261.2 у layer без MTP) — причина не выяснялась (не часы: обе
  карты 5508 и до, и после).
- **beellama layer без MTP** ≈ llama.cpp минус ~5% decode и ~17–23% prefill
  (воспроизводимо: два прогона совпали).
- **beellama tensor**: decode +48–53% к layer (как и у llama.cpp), prefill
  −11%; против llama.cpp tensor — ~4–5% медленнее decode и ~8% медленнее
  prefill. Первый tensor-прогон (184.2/168.5, decode_4k 9.7) аномален
  (вероятно, часы/состояние), повторный (`tensor2`) стабилен и в таблице.

## Сырые JSON

- `p102_bench2_beellama_layer.json`, `p102_bench2_layer2.json` (повтор layer)
- `p102_bench2_tensor2.json` (чистый tensor); `p102_bench2_beellama_tensor.json` — аномальный первый
- `p102_bench2_beellama_mtp_n1.json`

Логи сервера на CT100: `/root/llama-beellama-{layer,layer2,tensor2,mtp_n1}.log`.
