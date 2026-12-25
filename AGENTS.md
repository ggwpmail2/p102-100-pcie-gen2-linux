# Instructions for AI agents

This file is for coding agents that install this project on a user's machine, diagnose it, or change the repository. People should start with [README.md](README.md).

## Safety rules

1. Get the user's explicit approval before you run `install.sh` or `uninstall.sh`, reboot, unbind a card, or restart `p102gen2.service`. These interrupt every GPU workload, and a failure can require physical access.
2. Never write BAR0 from user space (`/dev/mem`, `mmap` of `resource0`). It drops the card with Xid 79 until a full reboot.
3. Never add `RMPcieP2PType`, `RMForceStaticBar1`, `PeerMappingOverride` or `RMForceP2PType` to the module options. They corrupt peer transfers silently while `nvidia-smi` reports `OK`.
4. Never force the patch if `patch_nvidia_ko.py check` returns `UNKNOWN`. Report the driver version and stop.
5. Do not change power limits, clocks or fan settings unless the user asked.
6. In vLLM keep `--disable-custom-all-reduce`.

## Install

### 1. Inspect (read-only)

```bash
lspci -Dnn | grep -i '10de:1b07'
uname -r; ls -d /lib/modules/$(uname -r)/build
nvidia-smi --query-gpu=index,name,driver_version,pcie.link.gen.current,pcie.link.width.current,power.limit,clocks.mem --format=csv
modinfo -n nvidia
command -v gcc make python3 zstd
cat /proc/cmdline
ls /etc/modprobe.d/ && grep -rn NVreg_ /etc/modprobe.d/
sudo python3 scripts/patch_nvidia_ko.py check
for b in $(lspci -Dn | awk '/10de:1b07/ {print $1}'); do
  up=$(basename "$(dirname "$(readlink -f /sys/bus/pci/devices/$b)")")
  echo "$b slot $up max $(cat /sys/bus/pci/devices/$up/max_link_speed)"
done
```

Stop and report if:

- there is no `10de:1b07` device;
- the kernel headers are missing;
- the patch status is `UNKNOWN`;
- the slot maximum is 2.5 GT/s;
- another file already sets `NVreg_RegistryDwords`. The options would conflict, so ask the user how to merge them.

Secure Boot must be off, or the user must sign both modules. Check with `mokutil --sb-state`.

### 2. Install (after approval)

```bash
sudo bash scripts/install.sh            # add --lock-p0 only if the user accepts 51-83 W idle per card
```

What changes on the system:

| Path | Change |
|---|---|
| `nvidia.ko` (path from `modinfo -n nvidia`) | 2 bytes; backup in `/var/lib/p104-gen2-x16/backup/<kernel>/` |
| `/lib/modules/<kernel>/extra/p102gen2kr.ko` | new module |
| `/etc/modprobe.d/99-p102-gen2.conf` | overwritten |
| `/etc/systemd/system/p102gen2.service` | installed and enabled |

If the `nvidia` module is part of the initramfs, rebuild the initramfs before the reboot. Otherwise the old module and options are loaded.

### 3. Verify after the reboot

Every check must pass:

| Check | Expected |
|---|---|
| `cat /sys/bus/pci/devices/<BDF>/current_link_speed` | `5.0 GT/s PCIe` |
| `cat /sys/bus/pci/devices/<BDF>/current_link_width` | `4` |
| `systemctl is-active p102gen2` | `active` |
| `dmesg \| grep p102gen2kr` | `SUCCESS Gen2` for each card |
| `dmesg \| grep -i xid` | nothing new |
| `nvidia-smi topo -p2p r` and `-p2p w` (two or more cards) | `OK` |
| `tests/p2p_check.cu` (tests the first two cards) | `P2P_BIDIRECTIONAL_DATA_INTEGRITY_PASS` |

Check the link speed again while a CUDA program is running. `nvidia-smi topo` alone does not prove that P2P works.

Build the test with a CUDA toolkit that supports `sm_61`:

```bash
nvcc -gencode arch=compute_61,code=sm_61 -o /tmp/p2p_check tests/p2p_check.cu && /tmp/p2p_check
```

## Diagnose

| Finding | Cause | Action |
|---|---|---|
| Link is 2.5 GT/s, patch status `UNPATCHED` | kernel or driver was updated | run `install.sh` again, reboot |
| `recipe failed` or `refuse` in dmesg | registers are not in the expected state | full power-off, then boot |
| `non-zero usage count` in dmesg | a process holds `/dev/nvidia*` | `fuser -v /dev/nvidia*`, let the user close it |
| Xid 79 | card fell off the bus | full reboot; suggest `pci=noaer` if it repeats |
| Decode is 2-6 t/s, `clocks.mem` is 405 | memory clock is stuck | warm up under load, or `--lock-p0` |
| P2P shows `CNS` | module options were not loaded | compare `/proc/driver/nvidia/params` with the conf file |
| Power limit is back at 250 W | cards were rebound | apply the user's limit again |
| GPU container does not start | `/dev/nvidia*` were missing at start | make it start after `p102gen2.service` |

## Run LLM engines on these cards

- The architecture is Pascal, `sm_61`: no tensor cores and no BF16. Build with `-DCMAKE_CUDA_ARCHITECTURES=61` and CUDA 12.x.
- Prebuilt packages often leave out `sm_61`. For PyTorch we used `cu126` builds; `cu130` builds do not contain it.
- Check that `clocks.mem` is about 5508 before you trust any measurement.
- To use P2P with NCCL, set `NCCL_P2P_DISABLE=0 NCCL_P2P_LEVEL=PHB` and look for `via P2P` in the log. The launch script in `bench/serve-pascal-muse-tp.sh` turns P2P off by default.
- For the fastest measured setup per model, read [`results/benchmarks.csv`](results/benchmarks.csv).

## Change the repository

| To change | Edit |
|---|---|
| benchmark tables, CSV or chart | `results/runs.json`, then run `python3 bench/render.py` |
| wording in the benchmark pages | the `T` dictionary in `bench/render.py` |
| README or how-it-works | both the English and the `.ru.md` file |

Never edit `BENCHMARKS.md`, `BENCHMARKS.ru.md`, `results/benchmarks.csv` or `docs/img/*.svg` by hand.

### Add a benchmark

1. Run `python3 bench/p102_bench2.py LABEL PORT 3450 27500` against an OpenAI-compatible server that returns `timings`. Set `M` to the model name and `KEY` to the API key if there is one. For vLLM use `bench/vllm_bench_muse_p102.py`.
2. Put the JSON file in `results/raw/`. Do not edit the numbers.
3. Write a short report, `results/YYYY-MM-DD-topic.md`: hardware, engine version, flags, conclusions.
4. Add an entry to `runs` in `results/runs.json` with the `raw` and `report` file names. Set `p2p` to `true` only if the engine really used P2P. Add `chart` with a short label to show the entry in the chart.
5. Run `python3 bench/render.py`, then `python3 bench/render.py --check`.
6. Add the report to `results/README.md`.

Do not publish private IP addresses, host names, keys or tokens in reports.
