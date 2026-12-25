# NVIDIA P102-100 — PCIe Gen1 → Gen2 unlock on Linux

Unlocks the PCIe link of the NVIDIA **P102-100** mining card (GP102, `10de:1b07`) from
**Gen1 (2.5 GT/s) to Gen2 (5.0 GT/s)** on Linux, and keeps it there across CUDA
contexts and reboots. Physical width stays **x4** (that is what the card wires).

Tested on:

- P102-100 **10 GB**, Huananzhi X99-BD4 v1.2, Xeon E5-2666 v3
- Proxmox VE 9.2.2 / kernel `7.0.14-25-pve`
- NVIDIA proprietary driver **580.196.07** (patched with
  [dartraiden/NVIDIA-patcher](https://github.com/dartraiden/NVIDIA-patcher) P1xx pattern)
- CUDA 13.0

Result:

|                         | Gen1 x4 (stock)      | Gen2 x4 (unlocked)        |
| ----------------------- | -------------------- | ------------------------- |
| `LnkSta`                | 2.5 GT/s x4 (0x1041) | **5.0 GT/s x4 (0x1042)**  |
| Pinned H2D / D2H        | ~0.78 / 0.85 GB/s    | **1.62 / 1.67 GB/s**      |
| CUDA `cuInit` / compute | works                | works, link does not drop |

Before this project there was a Windows tool for P102-100
([KODAMA-TECHNOLOGY/P102-PCIE2.0ULOCKER](https://github.com/KODAMA-TECHNOLOGY/P102-PCIE2.0ULOCKER))
and Linux tools for P104-100, but no published Linux implementation for P102-100.

## How it works

Two pieces, both required:

1. **2-byte `nvidia.ko` patch** (`scripts/patch_nvidia_ko.py`, from
   [bzbk/p104-100-linux-gen2-x16](https://github.com/bzbk/p104-100-linux-gen2-x16)).
   Translates the `set_link_speed(mode)` entry check so `mode=1` (Gen1) bails out
   early. The NVIDIA driver otherwise re-clamps the link to Gen1 on every `cuInit`.
2. **`p102gen2kr.ko`** — kernel module that hooks `nv_pci_probe` with a kretprobe
   and, at probe return, applies the P102 register recipe from KODAMA's P102 tool
   through kernel `ioremap`/`writel`, sets `LNKCTL2` target speed to 5 GT/s on
   endpoint and root port, and triggers a retrain. A 200 ms guard loop is kept as
   a safety net. The module handles **all `10de:1b07` devices** (up to 8) with
   per-card guard state; each probe return pushes every currently bound card.

Register recipe (P102, via BAR0, volatile only — nothing is written to VBIOS/fuses):

```
0x8872C  mask 0xF      -> 6
0x2241C  mask 0x81     -> 0x81
0x8841C  mask 0x6000   -> 0
0x8C2C0  mask 0x4      -> 0
0x8C300  mask 0x10     -> 0
0x8C040  mask 0xC0000  -> 0x40000   (Pascal SPEED=1 = 5 GT/s, bit29=1, bit31=0)
0x8C1C0  mask 0xF0000  -> 0x20000
0x88610  mask 0x1001   -> 1
```

Then endpoint + upstream root port `LNKCTL2.TLS = 2`, root port `LNKCTL.RL` retrain.

`systemd/p102gen2.service` runs at boot before `pve-guests.service` / `lxc.service`:
it temporarily stops `nvidia-persistenced`, loads the module, does `unbind`/`bind`
of every P102-100 GPU found (this triggers `nv_pci_probe` → kretprobe → push),
then repeats `unbind`/`bind` once more so the NVIDIA driver/NVML probes the cards
after the links are already at Gen2 (otherwise `nvidia-smi` may report Gen1 for a
card whose link is actually `5GT/s`), then starts `nvidia-persistenced` again.
Verify every card's link speed after boot; the unit logs a warning for any card
not at `5.0 GT/s`.

## Install

Requirements: kernel headers for the running kernel, `gcc`, `make`, `python3`,
proprietary NVIDIA driver installed and working (`nvidia-smi` OK).

```bash
sudo bash scripts/install.sh
sudo reboot
```

Verify:

```bash
for b in $(lspci -Dn | awk '/10de:1b07/ {print $1}'); do
  echo -n "$b "
  cat /sys/bus/pci/devices/$b/current_link_speed    # expect 5.0 GT/s PCIe
  cat /sys/bus/pci/devices/$b/current_link_width    # expect 4
  lspci -s $b -vv | grep -E 'LnkSta:|LnkCtl2:'
done
dmesg | grep p102gen2kr
```

Uninstall:

```bash
sudo bash scripts/uninstall.sh
sudo reboot
```

## Pitfalls (learned the hard way — all cause "GPU fallen off the bus", Xid 79, reboot required)

- **Never write BAR0 via userspace `mmap`/`/dev/mem` while the link is active.**
  It drops the card (`AER Fatal`, Xid 79) and survives until a full reboot.
  Always use the kernel module path (`ioremap` + `writel`).
- **Stop `nvidia-persistenced` (and any GPU user) before `unbind`/`bind`.**
  Otherwise `nv_pci_remove` loops in `os_delay` with
  "Attempting to remove device with non-zero usage count".
- **`pci=noaer`** is recommended in `GRUB_CMDLINE_LINUX_DEFAULT` while
  testing; without it a Surprise Down event during speed change makes the
  kernel root port driver reset the link.
- **Unlock is volatile** — a reboot runs the service again; registers reset to
  stock after power-off.
- The `0x8C040` write must keep **bit29=1, bit31=0** and must never set
  bit0 (COMMIT). Both-bit-zero or both-bit-one drops the card.
- Repeated failed driver reloads can leave the endpoint stuck in a
  "declared Gen1" state; a full host reboot restores it.

## Measurements

Qwen4-35B-A3B UD-Q4_K_M (ninfer, 10 GB P102, 14 GiB experts in host RAM,
context 4k and 32k): Gen1 x4 → Gen2 x4 gives **prefill 205 → 318 t/s (4k)** and
**474 → 610 t/s (32k)**, **decode 5.3 → 8.4 t/s (short)**, **6.6 → 9.6 t/s (4k)**,
**6.8 → 9.0 t/s (32k)**. Full table, setup and raw JSON:
[`results/2026-12-22-qwen4-q4-gen1-vs-gen2.md`](results/2026-12-22-qwen4-q4-gen1-vs-gen2.md).

llama.cpp (`1e98336`, sm_61, Qwen4 GSQ-RCO IQ3_XXS, `-ncmoe 24`):
Gen1 → Gen2 prefill 4k **145 → 253 t/s**, 32k **143 → 234 t/s**; decode
**23–25 t/s** (Gen1/Gen2 difference only ~5–7% because experts are computed
locally, not streamed over PCIe):
[`results/2026-12-22-llama-cpp-gen1-vs-gen2.md`](results/2026-12-22-llama-cpp-gen1-vs-gen2.md).

Strata (`0.1.79`, sm_61, Qwen4-35B-A3B Compact 11.49 GB + PLE-Q4, Gen2 x4):
prefill 4k **43.6 t/s**, 32k **47.3 t/s**; decode **3.8–5.3 t/s**. On 10 GB
~28% experts live in host RAM and the CUDA CPU-expert path is single-threaded
(RDNA23 pool is HIP-only):
[`results/2026-12-22-strata-compact-gen2.md`](results/2026-12-22-strata-compact-gen2.md).

**Dual P102-100 (2 × 10 GB, both Gen2 x4):** 2-card benchmarks on the same
prompts (Qwen4, 4k/32k):
llama.cpp all experts on GPU (`-ngl 99`, no `-ncmoe`, layer split over both
cards) — prefill 4k **1,199.9 t/s**, 32k **958.8 t/s**; decode
**50.1 / 48.2 / 41.4 t/s** (short / 4k / 32k); ninfer `--devices 0,1` 2 stages
with 8 GB host experts + 13.9 GiB GPU expert cache — prefill 4k **439.9 t/s**,
32k **786.7 t/s**; decode **14.5 / 19.7 / 21.1 t/s**; Strata main engine sm_61
(q4_lite geometry, `--layer-split auto`, 100% experts resident on GPU) —
prefill **293.7 / 485.2 t/s**; decode **49.4 / 49.5 / 49.1 t/s**. At
**128k context** (`--max-context 131072`, 127,214-token prompt): prefill
**314.9 t/s**, decode **44.1 t/s** (MTP 79/121), VRAM 8.3/7.5 GiB, 100%
experts resident; with `--prefill 8192` at the same 128k context and 200 W
cap: prefill **370.0 t/s**, decode **47.8 t/s** (MTP 86/113), VRAM 7.2/7.7 GiB. Setup, multi-GPU unlock notes and raw JSON:
[`results/2026-12-23-dual-p102-2gpu.md`](results/2026-12-23-dual-p102-2gpu.md),
[`results/2026-12-23-strata-compact-2gpu.md`](results/2026-12-23-strata-compact-2gpu.md),
[`results/2026-12-23-strata-compact-2gpu-128k.md`](results/2026-12-23-strata-compact-2gpu-128k.md).

**Strata sm_61 turbo + Q4S prefill DP4A (2026-12-24):** separate
`/root/dev/Strata-sm61-turbo` build (forked sm_61 DP4A dense/GDN/QSA patch +
new Q4S expert prefill DP4A): prefill 4k **460.6 t/s**, 32k **799.4 t/s**
(clean baseline 285.7 / 474.4; +61% / +69%); 128k `--prefill 8192`
**809.0 t/s** (baseline 370.0, +119%); decode ~50 / 47 t/s (unchanged).
Q4S DP4A prefill is opt-in (`STRATA_Q4S_PREFILL_DP4A=1`) and not bit-exact
(int8 activations per 64). Details and raw JSON:
[`results/2026-12-24-strata-sm61-turbo-q4sdp4a.md`](results/2026-12-24-strata-sm61-turbo-q4sdp4a.md).

**Strata v0.2.42 on sm_61 (2026-12-25):** upstream `Niko1221/Strata` updated to
**v0.2.42 / engine 0.1.94** in `/root/dev/Strata-v0242`; the sm_61 turbo +
Q4S DP4A patch (prefill DP4A, hc_q8 MMQ, GDN/QSA SIMT) was ported to the new
tree (3-way merge with upstream RTX30 i8, FP8-prequant and HIP paths) and both
q4_lite (`strata`, Qwen4 Compact) and flash_next (`strata-glimmer`, Muse
Glimmer) targets rebuilt for `sm_61`. Same-session A/B against the old binaries:
Qwen4-35B-A3B Compact decode **46.4/49.0/45.5 → 59.1/61.3/62.5 t/s**
(short/4k/32k, +25–37%), prefill 428.1→436.5 / 751.2→754.9 t/s (unchanged);
Muse-Glimmer 1.5 30B IQ3_XXS decode 12.6/11.9/11.3 → 12.6/12.0/11.3 t/s,
prefill 113.0→113.7 / 102.6→103.1 t/s (unchanged). Reports and raw JSON:
[`results/2026-12-25-strata-v0242-sm61.md`](results/2026-12-25-strata-v0242-sm61.md),
[`results/2026-12-25-strata-v0242-bench.md`](results/2026-12-25-strata-v0242-bench.md).

**Qwen3.8-Flash-Next on Strata, 2×P102-100 (2026-12-25/26):** GSQ-RCO Q2_0 and
IQ3_XXS, layer split, int8 KV, MTP, 200 W limit. Cold prompts, mostly one run
per point (about 5% spread).

| Quant | Context | Prompt | Prefill t/s | First token | Decode t/s |
|---|---|---|---|---|---|
| Q2_0 | 131k | 116k | 756 | 154 s | 47 |
| IQ3_XXS | 32k | 26.7k | 523 | 51 s | 52 |
| IQ3_XXS | 131k | 113k | 741 | 152 s | 44 |
| IQ3_XXS | 262k | 215k | 682 | 316 s | 36 |

Details, configs and raw output (in Russian):
[`results/qwen38-2026-12-25/REPORT.md`](results/qwen38-2026-12-25/REPORT.md).

**vLLM for Pascal (2026-12-24, 2×P102):** `MattImmesoete/pascal-compatible-vllm`
v0.32 (`pascal_gguf`, CUDA 12.4 build, PP=2). Qwen4-35B-A3B:
`UD-Q4_K_XL` — 31/35 experts/layer, prefill 1.62k **68 t/s**, decode
**2.7 t/s**; max context 884,512 (slots 51/52). `UD-IQ3_XXS` — 191/171
experts/layer, explicit KV 1 GiB/card, prefill **180 t/s**, decode **13 t/s**
(ctx 8k config). All 256 experts do not fit on 2×10 GB. Muse Glimmer 1.5 30B
INT4 (dense, all weights in VRAM) — max context 601,600, prefill **636 t/s**,
decode **21 t/s**. Details:
[`results/2026-12-24-vllm-pascal-qwen4-muse.md`](results/2026-12-24-vllm-pascal-qwen4-muse.md).

**Swift 1.5 Qwen3.8-27B (dense, GSQ-RCO IQ3_S, llama.cpp sm_61):** default
layer split — prefill 4k **375.8 t/s**, 32k **338.5 t/s**; decode
**15.0 / 14.6 / 12.5 t/s** (short / 4k / 32k); `-sm tensor` — prefill
**301.7 / 254.4 t/s**, decode **22.6 / 22.0 / 18.4 t/s** (decode ~1.5× faster,
prefill 20–25% slower over PCIe Gen2 x4 with no P2P). The `-mtp` file gives no
gain (llama.cpp ignores the MTP head). Note: after idle the P102 memory clock
can sit at 405 MHz (decode ~3 t/s) until sustained load ramps both cards to
5508 MHz; all numbers above are warm. See
[`results/2026-12-24-swift15-27b-llamacpp.md`](results/2026-12-24-swift15-27b-llamacpp.md).

**Strata Muse Glimmer / CPU pool (2026-12-24):** on Qwen4 Compact turbo all
10,240 experts fit VRAM, so the 9 CPU pool workers sleep and only `strata-host`
spins (~1 core); forcing misses with `--vram-reserve-mib 4000/5000` engages all
workers (543–912% CPU) but decode drops 48.8 → 46.4 / 40.6 t/s. On Glimmer
IQ3_XXS with `GLIMMER_DISABLE_IQ_REPACK=1` (best), `--cpu-ffn` 1/2/4/16 lowers
decode 13.1 → 8.9 / 8.1 / 7.7 / 2.8 t/s; prefill stays ~121 t/s and drops with
CPU FFN. `GLIMMER_PREFILL_CHUNK=4096/8192`, `GLIMMER_FAST_EXP2=1` and the
DFlash-2 draft (1.5–2.4 t/s) gave no gain. Details and raw JSON:
[`results/2026-12-24-strata-cpu-and-glimmer-tuning.md`](results/2026-12-24-strata-cpu-and-glimmer-tuning.md),
[`results/p102_glimmer_tune_sweep_2026-12-24.json`](results/p102_glimmer_tune_sweep_2026-12-24.json).

**Muse Glimmer 1.5 30B — NInfer-all vs vLLM Pascal (2026-12-24):** NInfer-all
2026-12-24.4 with `WaveCut/Muse-Glimmer-1.5-30B-GSQ-RCO-IQ3_XXS-NInfer-all`
(15.13 GiB): the automatic tensor split gave GPU0 only 5% of MLP rows
(1024/19968), so an explicit `--tensor-split 45,55` is required; with
`--tensor-parallel-prompt-partials int8` and 3 DFlash2 drafts (best) it reaches
prefill **381–400 t/s** (4k), decode **13.2–13.6 t/s** (4k) / **12.3 t/s**
(15.4k). vLLM Pascal is faster: **PP2** — prefill **641 / 638 t/s**
(4k / 15.4k), decode **22.0 / 20.8 / 16.5 t/s**; **TP2**
(`-tp 2 --disable-custom-all-reduce`) — prefill 407 / 364 t/s, decode
**32.8 / 30.8 / 22.5 t/s** (best for chat/agents; PP2 for long cold prompts).
P102 memory clocks can stick at 405 MHz under vLLM (decode 3.4 t/s) until
warmed to 5508 MHz; `PASCAL_DP4A_*`, `--max-num-batched-tokens 1024` and
`PASCAL_TP_HOST_REDUCE=1` gave no gain. Details and raw JSON:
[`results/2026-12-24-muse-glimmer-ninfer-vs-vllm-p102.md`](results/2026-12-24-muse-glimmer-ninfer-vs-vllm-p102.md),
[`results/p102_bench2_ninfer_muse_ts4555.json`](results/p102_bench2_ninfer_muse_ts4555.json),
[`results/vllm_muse_p102_tp2.json`](results/vllm_muse_p102_tp2.json),
[`results/vllm_muse_p102_pp2_warm.json`](results/vllm_muse_p102_pp2_warm.json).

**P2P between two P102-100 (2026-12-25, driver 580.196.07):** enabled without a
driver binary patch via `NVreg_RegistryDwords` only: `ForceP2P=0x111;
CLForceP2P=0x111; RMDisableFeatureDisablement=1` plus `NVreg_DmaRemapPeerMmio=0`
(keep `RmForceEnableGen2=1;RMPcieLinkSpeed=1`). Do not add
`RMPcieP2PType=1;RMForceStaticBar1=1;PeerMappingOverride=1;RMForceP2PType=1`: on
Pascal those give wrong/stale peer mappings (peer writes lost, `cudaMemcpyPeer`
zeros) even though `nvidia-smi topo -p2p` reports OK. With the working config
`nvidia-smi topo -p2p r/w` is OK both ways, CUDA `canAccessPeer` is 1/1,
`verify/p2p_correctness.cu` passes remote READ/WRITE/DMA COPY both directions at
**1.43 GB/s per direction** (Gen2 x4; buffers up to 1 GiB verified), and NCCL
allreduce passes at 4 B–64 MiB with `via P2P/CUMEM`. vLLM Muse Glimmer TP2 with
`NCCL_P2P_DISABLE=0` decodes 33.4 / 31.3 / 22.9 t/s (short/4k/15k; prior
32.8/30.8/22.5, ~2% within noise). Details and config:
[`results/2026-12-25-p2p-enable.md`](results/2026-12-25-p2p-enable.md). llama.cpp `-sm tensor` on Swift 1.5 IQ3_S with NCCL P2P (`via P2P/direct pointer`): prefill 4k 326.2 vs 301.7 t/s (+8%), 32k 261.4 vs 254.4 (+3%), decode 23.0/22.3/17.5 vs 22.6/22.0/18.4 (within noise); layer still faster on prefill (375.8/338.5) and tensor ~1.5× faster on decode — [`results/2026-12-25-llamacpp-swift-tensor-p2p.md`](results/2026-12-25-llamacpp-swift-tensor-p2p.md). Muse Glimmer 1.5 30B: vLLM Pascal TP2 (`--disable-custom-all-reduce`) with NCCL P2P (`via P2P/CUMEM`) prefill 446.0/393.3 vs 399.6/355.1 t/s without P2P (+11%/+11%), decode 33.3/31.2/22.8 vs 32.7/30.6/22.5 (+1.5–2%). NInfer-all TP P2P transports (`peer-read`/`peer-write`/`auto`) are slower than host exchange: prefill 204–275 vs 325.5/339.0 t/s (17–41% worse) — keep `--tensor-parallel-transport host`. Details: [`results/2026-12-25-vllm-ninfer-p2p.md`](results/2026-12-25-vllm-ninfer-p2p.md). Qwen4-35B-A3B: Strata layer-split turbo does not use P2P (host exchange; 435–460 prefill 4k, 773–799 prefill 32k, ~48–51 decode — same as before); vLLM Pascal Qwen4 UD-IQ3_XXS supports only PP=2 (TP=2: `pascal_gguf streamed experts support tp=1, ep=1 only`), and PP=2 P2P (`via P2P/CUMEM`) equals SHM (decode 17.54 vs 17.49, prefill TTFT 3.44 vs 3.44 s). Details: [`results/2026-12-25-qwen4-strata-vllm-p2p.md`](results/2026-12-25-qwen4-strata-vllm-p2p.md). beellama.cpp `-sm tensor` on Swift 1.5 IQ3_S with NCCL P2P (`via P2P/direct pointer`): prefill 295.2/243.5 vs 278.1/233.8 t/s (+6.1%/+4.1%), decode 21.8/21.1/17.8 vs 21.6/21.0/17.6 (+~1%); still ~7–10% slower prefill than llama.cpp tensor with P2P. [`results/2026-12-25-beellama-swift-tensor-p2p.md`](results/2026-12-25-beellama-swift-tensor-p2p.md).

**Lock P0 / stuck 405 MHz (2026-12-25):** `scripts/install.sh --lock-p0` (or the
bzbk option) adds `NVreg_DynamicPowerManagement=0x00` and PowerMizer P0 keys
while keeping the Gen2+P2P RegistryDwords. After reboot both cards stay at
P0 / 5508 MHz even idle; P2P remains OK and the CUDA bidirectional
read/write/`cudaMemcpyPeer` test passes. Cost on P102: ~51–83 W per card idle.
Details: [`results/2026-12-25-lockp0-p2p-reboot.md`](results/2026-12-25-lockp0-p2p-reboot.md).
## PCIe Gen3 (8.0 GT/s) — not possible on P102-100 in this host

We investigated Gen3 support; it is **not achievable** on this card/host without
hardware-level fuse modification (not attempted, would risk the card):

- Current slot root port `00:03.0` advertises max **5 GT/s** (`LnkCap`), so the
  link physically cannot train at 8 GT/s in that slot.
- The card's own capability after Gen2 unlock: `LnkCap` low nibble = **2**
  (5 GT/s max), `LnkCap2 = 0x6` (Supported Link Speeds = 2.5 + 5 GT/s only,
  8 GT/s bit absent). The Gen2 `LnkCtl2` write is clamped by the endpoint.
- For the same Pascal GP10x family (P104-100) this was investigated in depth:
  `set LINKCTL2.TLS=3` is silently clamped back to 2 (1000 attempts, both config
  space and BAR0 mirror), and `FUSE_PCIE_GEN3_DIS=1` is an OTP fuse with no host
  write path — see
  [p104-unlock-v3 Gen3 section](https://github.com/skbskhud/p104-unlock-v3).
- Reading the P102 fuse window (`0x21580` etc.) returns `1`, consistent with
  Gen3 disabled at fuse level.
- **Correction / newer Turing research:** [Cyridd/cmpunlocker](https://github.com/Cyridd/cmpunlocker) achieved **volatile Gen3 x16 on
  CMP 40HX (TU106, 8.0 GT/s)** without programming fuses, by clearing the
  _fuse-shadow_ registers before the driver loads (`EN_SW_OVERRIDE=1`,
  `DEBUGCTRL` + `CMD_SENSE_CTRL` Row-0 re-sense, then zeroing
  `OPT_PCIE_BOOT_GEN3_DISABLE` `0x021580`, `OPT_PCIE_BOOT_GEN23_DISABLE`
  `0x02157c`, `OPT_DISABLE_GEN3_SPEED` `0x021250`, opening the PLM gates and
  applying the Gen3 XVE/XP3G policy). This is Turing-specific (SEC2/GSP,
  `EN_SW_OVERRIDE`/Row-0 shadow latches); GP10x/P104 tests did not find a host
  write path, and it has not been ported to P102/GP102. On our host the slot
  root port is also capped at 5 GT/s, so Gen3 would additionally require a
  Gen3-capable slot (`00:01.0` is 8 GT/s x4). Until someone ports the
  fuse-shadow sequence to GP102 and tests it in an 8 GT/s slot, Gen2 x4 is the
  ceiling. Consider this an open research item, not a proven impossibility.

## Credits

- [KODAMA-TECHNOLOGY/P102-PCIE2.0ULOCKER](https://github.com/KODAMA-TECHNOLOGY/P102-PCIE2.0ULOCKER)
  — Windows P102-100 register recipe.
- [bzbk/p104-100-linux-gen2-x16](https://github.com/bzbk/p104-100-linux-gen2-x16)
  — 2-byte nvidia.ko Gen1-downgrade patch script and kernel module structure.
- [WJNKAC/nvidia-p104-unlock-gen2-for-linux](https://github.com/WJNKAC/nvidia-p104-unlock-gen2-for-linux)
  — kretprobe-at-`nv_pci_probe` timing, guard logic, safety notes.
- [skbskhud/p104-unlock-v3](https://github.com/skbskhud/p104-unlock-v3) — Gen3 fuse findings.
- [dartraiden/NVIDIA-patcher](https://github.com/dartraiden/NVIDIA-patcher)
  — driver patch for the P1xx mining cards.
- [Cyridd/cmpunlocker](https://github.com/Cyridd/cmpunlocker) — Turing
  (CMP 40HX) volatile Gen3 fuse-shadow override discovery (see Gen3 section).

License: GPL-2.0 (see `LICENSE`).
