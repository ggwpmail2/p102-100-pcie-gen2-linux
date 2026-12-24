# vLLM на Pascal (2×P102-100, sm_61): Qwen4 и Muse Glimmer (2026-12-24)

Стенд: Proxmox-хост 131, LXC 100 (`llm-test`): 2× NVIDIA P102-100 10 ГБ
(GP102, sm_61), обе PCIe Gen2 x4 (5.0 GT/s), лимит 200 Вт, драйвер
580.196.07, Xeon E5-2666 v3, 29 ГБ RAM в CT100, диск CT100 ~89 ГБ свободно
после тестов.

Движок: форк `MattImmesoete/pascal-compatible-vllm` (`pascal/v0.32.0`,
`v0.32.0+cu124`, `/root/dev/pascal-vllm`). Сборка: CUDA toolkit 12.4
(`/usr/local/cuda-12.4`, CUDA 12.9 не тронут), gcc-13 + compat-заголовок
`/usr/local/cuda-12.4/glibc_c23_math_compat.h` (glibc 2.41: `cospi`/`sinpi`
noexcept), torch 2.13.0+cu126, `triton-pascal` 3.7.1-pascal.2. Wheel triton
собран под glibc 2.43: в `.venv` пропатчен `.gnu.version_r` в
`triton/_C/libtriton.so` (`GLIBC_2.43` → `GLIBC_2.2.5`, бэкап
`libtriton.so.orig-glibc243`); `python -m vllm.utils.pascal_triton`
подтверждает патченный билд.

JIT-компиляция ядер при старте: холодный первый запуск Qwen4 ~663 с,
последующие ~6–40 с. Запуск с `CUDAHOSTCXX=/usr/bin/g++-13`,
`NVCC_PREPEND_FLAGS=-Xcompiler=-include,/usr/local/cuda-12.4/glibc_c23_math_compat.h`
(иначе `nvcc` берёт gcc-14 или падает на glibc).

## Итоговая таблица (2×P102-100, 200 Вт, PP=2)

| Модель / квант                                                     | Конфиг vLLM                                                                                                                         |                          Prefill |                          Decode | Контекст / KV                                 | Слоты экспертов / VRAM                            | Комментарий                                                |
| ------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------- | -------------------------------: | ------------------------------: | --------------------------------------------- | ------------------------------------------------- | ---------------------------------------------------------- |
| Qwen4-35B-A3B UD-Q4_K_XL (GGUF 24,72 + 11,52 ГБ)                   | `-pp 2`, int8 KV, ctx 8192, seqs 4, util 0.92, headroom 2048                                                                        | 1624 ток. / 23,91 с = **68 t/s** | 64 ток. / 23,95 с = **2,7 t/s** | 8192; KV 4,62 ГиБ (389 575 ток.)              | 31 / 35 из 256; ~9,45 / 9,42 ГиБ                  | медленно: эксперты вне VRAM читаются с диска/RAM           |
| Qwen4-35B-A3B UD-Q4_K_XL                                           | max ctx 884 512, seqs 1, util 0.92, headroom 2048                                                                                   |                         не мерил |      ~2,5 t/s (32→64 ток. 26 с) | **884 512**; KV 4,65 ГиБ (830 765 ток.)       | 51 / 52 из 256                                    | 1 048 576 не влезает: нужно 5,45 ГиБ KV при 4,62 доступных |
| Qwen4-35B-A3B UD-IQ3_XXS (GGUF 17,21 + 11,52 ГБ)                   | max speed: `PASCAL_F32_WEIGHT_CACHE=0`, явный KV 1 ГиБ/карту, headroom 1536, partial slots 256, ctx 8192, seqs 1                    | 1624 ток. / 9,01 с = **180 t/s** |   64 ток. / 4,92 с = **13 t/s** | 8192; KV 1 ГиБ/карту (83 740 ток.)            | 191 / 171 из 256; 9,19 / 9,19 ГиБ (9185/9187 МиБ) | ×2,6 prefill / ×5 decode к Q4_K_XL; все 256 не влезают     |
| Muse Glimmer 1.5 30B INT4 (safetensors, `fractional_q4`, 16,05 ГБ) | `-pp 2`, `--language-model-only`, int4 KV только global layers (`--kv-cache-dtype-skip-layers sliding_window`), ctx 601 600, seqs 1 | 1425 ток. / 2,24 с = **636 t/s** |   64 ток. / 3,07 с = **21 t/s** | **601 600**; KV 1,14 ГиБ/карту (601 719 ток.) | dense — все веса в VRAM (~6,9 ГиБ/карту)          | 1 000 000 не влезает: нужно 1,85 ГиБ KV при 1,14 доступных |

Дополнительные замеры (тот же движок/карты):

- Qwen4 IQ3_XXS: короткий тёплый запрос 26 prompt + 8 completion — 2,70 с;
  `17*23` → «391» (39 prompt + 16 completion — 6,94 с холодный, ответ верный).
- Muse Glimmer: 155 prompt + 8 completion — 0,46–0,80 с; `17*23` → «391»
  (164 prompt + 47 completion — 2,59 с); короткая тёплая генерация 64 ток. —
  3,07 с. Сэмплинг Meta: `temperature 1.0, top_p 0.95, top_k 64`,
  `reasoning_effort: low`. Без `--reasoning-parser muse_glimmer` спецтокены
  каналов (`self`/`commentary`/`user`) лезут в `content` (` to=self...`).

## Почему не все эксперты в VRAM

- **Qwen4 UD-Q4_K_XL:** эксперты 21,94 ГБ (20,44 ГиБ); на карту приходится
  20 слоёв (~10,22 ГиБ экспертов) при 9,91 ГиБ памяти карты — не влезают даже
  без dense и KV.
- **Qwen4 UD-IQ3_XXS:** эксперты 14,63 ГБ (13,63 ГиБ), все типы экспертов
  поддерживаются форком (`IQ3_XXS`, `IQ3_S`, `IQ4_XS`, `Q4_K`). Для всех 256
  слотов нужно 6,13 / 7,25 ГиБ на карту, а после загрузки dense свободно
  6,99 / 7,36 ГиБ: на второй карте остаётся 0,11 ГиБ под KV/рантайм — не
  помещается. Стабильный максимум: **191 / 171 слот**; попытка headroom 1024 +
  KV 0,75 ГиБ — OOM на загрузке. Меньшие кванты Unsloth: `UD-IQ2_M` содержит
  `IQ2_S` (форк не поддерживает), `UD-Q2_K_XL` (эксперты 13,72 ГБ, все типы
  поддерживаются) — не проверялся; `ISTA-DASLab GSQ-RCO IQ3_S/IQ3_XXS` содержат
  `IQ2_XXS`/`IQ2_XS`/`IQ2_S`/`IQ1_M` — форк на них падает
  (`unsupported expert format`).
- **Muse Glimmer** — dense, все веса уже в VRAM; «экспертов» нет. Потолок
  контекста упирается в KV: 1,14 ГиБ/карту → 601 719 токенов; 1M требует
  1,85 ГиБ KV.

## Контекст: максимумы на 2×10 ГБ

- Qwen4 UD-Q4_K_XL: **884 512** ток. (KV 4,65 ГиБ/карта, 830 765 ток.,
  `max-num-seqs 1`); при этом слоты 51/52. Модель сама заявляет 1 048 576, но
  vLLM оценил максимум 884 512 при доступном KV 4,62 ГиБ.
- Qwen4 UD-IQ3_XXS (max speed конфиг): KV 1 ГиБ/карта = 83 740 токенов (~83k
  контекст max); при увеличении KV контекст растёт, но слоты/скорость падают.
- Muse Glimmer 1.5 30B INT4: **601 600** ток. (модель до 1 000 000; vLLM оценил
  601 664 при KV 1,14 ГиБ).

## Сравнение с другими движками на тех же картах

Qwen4-35B-A3B, 2×P102 (2026-12-23/24):

- llama.cpp sm_61, все эксперты GPU: prefill 4k 1199,9 / 32k 958,8 t/s;
  decode 50,1 / 48,2 / 41,4 t/s.
- Strata sm_61 turbo + Q4S DP4A: prefill 4k 460,6 / 32k 799,4 / 128k p8192
  809,0 t/s; decode ~47–50 t/s.
- NInfer (UD-Q4_K_M, 2 стадии, host experts): prefill 439,9 / 786,7 t/s;
  decode 14,5 / 19,7 / 21,1 t/s.
- vLLM Pascal (IQ3_XXS): prefill 180 t/s (1,6k), decode 13 t/s. Медленнее
  llama.cpp/Strata, но вариант для плотных моделей вроде Muse.

Muse Glimmer 1.5 30B INT4 на Pascal пока первым запущен в vLLM; 636 / 21 t/s.

## Файлы и запуск (CT100)

- Модели: `/root/models-qwen4-iq3xxs/` (UD-IQ3_XXS, 28,74 ГБ);
  `/root/models-muse-glimmer/` (16,05 ГБ). Удалены 2026-12-24: старый
  ISTA `Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS` + ngram Q8 (~37 ГБ на pve-root,
  `/root/models-qwen4` пуст) и `UD-Q4_K_XL` (`/root/models-qwen4-unsloth`,
  36,2 ГБ), т.к. не подходили/не давали скорости.
- Скрипты: `/root/serve-pascal-qwen4-iq3xxs.sh` (сейчас стабильно работает на
  `:8092`), `/root/serve-pascal-muse.sh` (max context 601 600, `:8093`).
- Сборка vLLM: `/root/dev/pascal-vllm`, `.venv`; CUDA 12.4
  `/usr/local/cuda-12.4`; compat-заголовок
  `/usr/local/cuda-12.4/glibc_c23_math_compat.h`.
- Не трогалось: `/root/dev/Strata`, `/root/dev/Strata-sm61-turbo`,
  `/usr/local/cuda-12.9`, драйвер 580.196.07, лимит 200 Вт (после ребута
  `p102-power-limit.service` был inactive → `systemctl restart` вернул 200 Вт).
- Диск после тестов/чистки: CT100 `/` 89 ГБ свободно (69%); pve-root 47 ГБ
  свободно (48%).
