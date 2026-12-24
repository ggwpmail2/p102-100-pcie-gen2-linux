#!/bin/bash
# Muse Glimmer 1.5 30B IQ3_XXS on 2x P102 (sm_61) via NInfer-all 2026-12-24.4
D=/root/dev/ninfer-all/ext/ninfer-linux-x64-cuda12.9-sm60-61-70-75-80-86-89-a6d1d222c949
M=/root/models-muse-glimmer-ninfer/Muse-Glimmer-1.5-30B-GSQ-RCO-IQ3_XXS-ninferall-v4.ninfer
# shellcheck disable=SC2086
exec env CUDA_DEVICE_ORDER=PCI_BUS_ID "$D/ninfer-serve" "$M" \
  --model-id muse-glimmer-1.5 --host 0.0.0.0 --port 8094 \
  --devices 0,1 --tensor-parallel --tensor-parallel-transport host \
  --tensor-split "${TS:-1,1}" \
  --embedding-residency host --kv-dtype int8 \
  --max-context "${CTX:-65536}" --max-concurrency 1 \
  ${SPEC:---spec dflash2 --draft-tokens 3} "$@"
