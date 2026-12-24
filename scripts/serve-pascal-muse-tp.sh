#!/bin/bash
set -euo pipefail
source /root/dev/pascal-vllm/.venv/bin/activate
cd /root
export PATH=/usr/local/cuda-12.4/bin:$PATH
export CUDA_HOME=/usr/local/cuda-12.4
export CUDAHOSTCXX=/usr/bin/g++-13
export CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13
export NVCC_PREPEND_FLAGS="-Xcompiler=-include,/usr/local/cuda-12.4/glibc_c23_math_compat.h"
export CUDA_DEVICE_ORDER=PCI_BUS_ID
export VLLM_USE_FLASHINFER_SAMPLER=0
export NCCL_P2P_DISABLE=1
export PASCAL_ATTN_FLASH_PREFILL=1
export HF_HOME=/root/.cache/huggingface
exec vllm serve /root/models-muse-glimmer \
  --served-model-name muse-glimmer \
  --language-model-only -tp 2 --disable-custom-all-reduce \
  --max-model-len 601600 \
  --max-num-batched-tokens "${BATCH:-512}" \
  --kv-cache-dtype int4_per_token_head --kv-cache-dtype-skip-layers sliding_window \
  --compilation-config '{"mode": 0, "cudagraph_mode": "FULL_DECODE_ONLY"}' \
  --gpu-memory-utilization "${GMU:-0.92}" --max-num-seqs 1 \
  --reasoning-parser muse_glimmer --tool-call-parser muse_glimmer --enable-auto-tool-choice \
  --host 0.0.0.0 --port 8093 "$@"
