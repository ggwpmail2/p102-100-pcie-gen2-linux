#!/bin/bash
# Generic beellama bench with P102 mem-clock warm-up attempts.
# Usage: run_beellama_any.sh LABEL MODEL [extra server args...]
set -u
LABEL="$1"; MODEL="$2"; shift 2
BIN=/root/dev/llama/beellama/build-p102/bin/llama-server
M0=/root/models-swift/Swift-1.5-Qwen3.8-27B-GSQ-RCO-IQ3_S.gguf
PORT=8088
LOG=/root/llama-beellama-$LABEL.log

waitp() { for i in $(seq 1 120); do curl -sf http://127.0.0.1:$PORT/health >/dev/null 2>&1 && return 0; sleep 1; done; return 1; }
lowclk() { nvidia-smi --query-gpu=clocks.mem --format=csv,noheader,nounits | sort -n | head -1; }
memclk() { nvidia-smi --query-gpu=clocks.mem --format=csv,noheader,nounits | tr '\n' ' '; }
freegpu() { for i in $(seq 1 60); do [ -z "$(nvidia-smi --query-compute-apps=pid --format=csv,noheader 2>/dev/null)" ] && return 0; sleep 1; done; return 1; }

for attempt in 1 2 3 4 5; do
  pkill -9 -f "beellama/build-p102/bin/llama-server" 2>/dev/null
  freegpu
  echo "=== attempt $attempt: warm load (plain) ==="
  nohup $BIN -m $M0 --alias swift --host 127.0.0.1 --port $PORT -ngl 99 -c 32768 --jinja -fa on -t 10 > /root/beellama-warm.log 2>&1 &
  P0=$!
  waitp || { echo warm load fail; kill -9 $P0 2>/dev/null; continue; }
  echo "warm health clocks=$(memclk)"
  curl -s -m 120 http://127.0.0.1:$PORT/v1/chat/completions -H "Content-Type: application/json" \
    -d '{"model":"swift","messages":[{"role":"user","content":"Привет"}],"max_tokens":32,"temperature":0.7}' >/dev/null
  echo "warm after request clocks=$(memclk)"
  kill $P0 2>/dev/null; sleep 1; kill -9 $P0 2>/dev/null
  freegpu
  echo "=== attempt $attempt: target $LABEL ==="
  nohup $BIN -m "$MODEL" --alias swift --host 127.0.0.1 --port $PORT -ngl 99 -c 32768 --jinja -fa on -t 10 "$@" > $LOG 2>&1 &
  PID=$!
  waitp || { echo target health fail; tail -10 $LOG; kill -9 $PID 2>/dev/null; continue; }
  echo "target health clocks=$(memclk)"
  if [ "$(lowclk)" -ge 5000 ]; then
    echo "CLOCKS WARM on attempt $attempt, running bench"
    M=swift python3 /root/p102_bench2.py "$LABEL" $PORT 3450 27500
    echo "== nvidia-smi =="; nvidia-smi --query-gpu=index,memory.used,memory.total,utilization.gpu,clocks.mem,power.draw --format=csv,noheader
    grep -E "draft acceptance" $LOG | tail -6
    kill $PID 2>/dev/null; sleep 2; kill -9 $PID 2>/dev/null
    echo DONE $LABEL
    exit 0
  fi
  echo "still cold, retrying"
  kill -9 $PID 2>/dev/null; sleep 2
done
echo "FAILED to warm clocks for $LABEL"
exit 2
