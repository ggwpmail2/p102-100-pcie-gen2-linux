# P2P в vLLM Pascal и NInfer-all: Muse Glimmer 1.5 30B на 2×P102-100 (2026-12-25)

Оборудование и состояние: 2×P102-100 (GP102, sm_61, 10 ГБ), Gen2 x4, лимит
200 Вт, драйвер 580.196.07, P2P включён (`nvidia-smi topo -p2p r/w = OK`),
lock-p0 (обе карты 5508 МГц), `gpu-fan.service` (кривая до 100% при 70 °C),
CT100. Модель Muse Glimmer 1.5 30B в двух вариантах: vLLM Pascal INT4
(`/root/models-muse-glimmer`) и NInfer-all IQ3_XXS
(`/root/models-muse-glimmer-ninfer`).

## vLLM Pascal TP2 (Muse Glimmer, INT4) — P2P даёт +11% prefill

Один и тот же скрипт `/root/serve-pascal-muse-tp.sh` (`-tp 2
--disable-custom-all-reduce`, `--max-model-len 601600`, int4 KV, seqs 1);
последовательно в одной сессии с `gpu-fan.service`:

- без P2P: `NCCL_P2P_DISABLE=1` — в логе NCCL `via SHM/direct/direct`;
- с P2P: `NCCL_P2P_DISABLE=0 NCCL_P2P_LEVEL=PHB` — в логе
  `Channel 00/0 : 0[0] -> 1[1] via P2P/CUMEM` и обратная сторона
  (оба канала).

| Сценарий                  | без P2P (2026-12-25) | P2P (2026-12-25) |          Δ | прошлый TP2 без P2P (2026-12-24) |
| ------------------------- | -------------------: | ---------------: | ---------: | -------------------------------: |
| prefill 4k (2406 tok)     |            399.6 t/s |    **446.0 t/s** | **+11.6%** |                            406.8 |
| prefill 15,4k (15408 tok) |            355.1 t/s |    **393.3 t/s** | **+10.8%** |                            364.1 |
| decode short              |            32.71 t/s |    **33.30 t/s** |      +1.8% |                             32.8 |
| decode 4k                 |            30.62 t/s |    **31.18 t/s** |      +1.8% |                             30.8 |
| decode 15,4k              |            22.46 t/s |    **22.78 t/s** |      +1.4% |                             22.5 |

Температуры в обоих прогонах: GPU0 68 → 82–83 °C, GPU1 45–46 → 58 °C,
троттлинга нет (`clocks_throttle_reasons.active=0`). Плечо «без P2P»
совпадает с прошлым замером; P2P-прогон — с ранним P2P-прогоном до lock-p0
(446–454 / 393–402 prefill, 33.3–33.4 decode short). Вывод: для vLLM TP2
P2P заметно ускоряет prefill (~11%) и чуть-чуть decode (~1.5–2%).

JSON:

- [`vllm_muse_tp2_nop2p2_2026-12-25.json`](raw/vllm_muse_tp2_nop2p2_2026-12-25.json)
- [`vllm_muse_tp2_p2p_2026-12-25.json`](raw/vllm_muse_tp2_p2p_2026-12-25.json)
- лог NCCL: `/root/vllm-vllm_muse_tp2_p2p_2026-12-25.log` в CT100
  (`via P2P/CUMEM`).

## NInfer-all TP (Muse Glimmer, IQ3_XXS) — P2P-транспорты медленнее host

Конфиг как в `2026-12-24-muse-glimmer-ninfer-vs-vllm-p102.md`:
`--devices 0,1 --tensor-parallel --tensor-split 45,55 --embedding-residency
host --kv-dtype int8 --max-context 65536 --spec dflash2 --draft-tokens 3`.
Менялся только `--tensor-parallel-transport`:
`host` (по умолчанию и лучший), `peer-read`, `peer-write`, `auto`.
В логе NInfer при P2P: `peer access: every pair of devices reads peer memory`,
`tensor parallel over 2 devices (peer-read/peer-write/auto exchange)`.

| Transport                  | prefill 4k | prefill 15,4k | decode short | decode 4k | decode 15,4k |
| -------------------------- | ---------: | ------------: | -----------: | --------: | -----------: |
| **host** (clean, P2P on)   |  **325.5** |     **339.0** |         12.1 |      12.8 |         9.2* |
| host (прошлый, 2026-12-24) |      326.9 |         339.5 |         13.2 |      13.6 |         12.3 |
| peer-write (clean)         |      271.4 |         253.8 |         12.9 |      12.3 |         11.4 |
| peer-read**                |      204.0 |         198.9 |         11.8 |      12.9 |         11.5 |
| auto**                     |      274.5 |         246.7 |         10.9 |      12.6 |         11.9 |

\* decode 32k у host_clean — 9.2 t/s при низком acceptance черновика
(34/219); при обычном acceptance (~98/290) прошлый host даёт 12.3 t/s,
peer-write 11.4 t/s (98/301), peer-read 11.5 (99/283). Декод NInfer сильно
зависит от случайного acceptance DFlash2, поэтому сравнивать надёжно можно
prefill (он стабилен и совпадает с прошлым замером).
\** peer-read и auto сняты в первом проходе (до включения `gpu-fan.service`,
карты были горячее); даже с поправкой на это они не лучше peer-write.

Итог по NInfer: с включённым драйверным P2P лучший транспорт остаётся
**host** (`--tensor-parallel-transport host`): prefill 325.5/339.0 t/s.
`peer-write` теряет ~17%/25% prefill, `peer-read` — ~37%/41%; `auto`
заметно медленнее host (по цифрам близок к peer-write). P2P-транспорт NInfer (обмен частичными
суммами через peer-память) на P102 не окупается; host-обмен через pinned
память быстрее.

JSON:

- [`p102_bench2_ninfer_muse_host_p2p_2026-12-25.json`](raw/p102_bench2_ninfer_muse_host_p2p_2026-12-25.json)
- [`p102_bench2_ninfer_muse_peerwrite_p2p_2026-12-25.json`](raw/p102_bench2_ninfer_muse_peerwrite_p2p_2026-12-25.json)
- [`p102_bench2_ninfer_muse_peerread_p2p_2026-12-25.json`](raw/p102_bench2_ninfer_muse_peerread_p2p_2026-12-25.json)
- [`p102_bench2_ninfer_muse_auto_p2p_2026-12-25.json`](raw/p102_bench2_ninfer_muse_auto_p2p_2026-12-25.json)

## Вывод

- **vLLM Pascal TP2** — единственный из проверенных движков, где P2P дал
  заметный выигрыш: prefill +11%, decode +1.5–2% (NCCL `via P2P/CUMEM`).
- **llama.cpp `-sm tensor`** — P2P работает (NCCL `via P2P/direct pointer`),
  но выигрыш мал: prefill 4k +8%, 32k +3%, decode в пределах шума.
- **NInfer-all TP** — P2P-транспорты медленнее host; оставлять `host`.

Скрипты в CT100: `/root/serve-pascal-muse-tp-p2p.sh`,
`/root/serve-ninfer-muse-p2p.sh` (параметризован `TRANSPORT`),
`/root/ninfer_run.sh`.
