# P102-100 on Linux: PCIe Gen2 and P2P

[Русский](README.ru.md) · [Benchmarks](BENCHMARKS.md) · [How it works](docs/how-it-works.md) · [For AI agents](AGENTS.md)

The NVIDIA P102-100 is a cheap mining card with 10 GB of memory. From the factory its PCIe link is held at Gen1 speed, and two cards cannot exchange data directly. This project lifts both limits on Linux, which makes the card more useful for running local LLMs.

| | Stock | With this project |
|---|---|---|
| PCIe link | Gen1 x4, 2.5 GT/s | **Gen2 x4, 5.0 GT/s** |
| Host → card copy | 0.78 GB/s | **1.62 GB/s** |
| Card → host copy | 0.85 GB/s | **1.67 GB/s** |
| Direct card-to-card access (P2P) | not available | **works, 1.43 GB/s each way** |

Nothing is written to the card's BIOS or fuses. The link settings disappear at power-off, and a service applies them again at every boot.

## What it gives in practice

- **Gen2** helps most when the model does not fit in VRAM and part of it stays in system RAM. On one card, Qwen4-35B-A3B reads prompts 29–75% faster. Text generation is 32–58% faster in ninfer and 5–7% faster in llama.cpp.
- **P2P** helps when two cards work on every layer together. In vLLM with tensor parallelism, prompt reading is 11–12% faster. Layer-split setups see no change.

Speeds on two cards, by model and engine:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/engines-dark.svg">
  <img alt="Bar chart: prefill and decode speed of each engine on two P102-100 cards" src="docs/img/engines-light.svg" width="860">
</picture>

Prefill is how fast the model reads your prompt, decode is how fast it writes the answer. Every model, engine and setting is in **[BENCHMARKS.md](BENCHMARKS.md)**.

## Before you install

You need:

- one or more P102-100 cards (PCI ID `10de:1b07`, up to 8);
- the proprietary NVIDIA driver, already working (`nvidia-smi` shows the cards);
- kernel headers for the running kernel, plus `gcc`, `make` and `python3` (and `zstd` if your modules end in `.ko.zst`);
- root access and the ability to power-cycle the machine.

Tested on one machine only: Huananzhi X99-BD4 v1.2, Proxmox VE 9.2.2, kernel `7.0.14-25-pve`, driver 580.196.07 patched with [NVIDIA-patcher](https://github.com/dartraiden/NVIDIA-patcher). Other drivers and boards may behave differently.

> [!WARNING]
> This patches the NVIDIA kernel module and changes undocumented card registers. A failed attempt can make the card vanish from the bus until a full reboot. Do not try it on a machine you cannot reach physically. Use at your own risk.

## Install

```bash
git clone https://github.com/ggwpmail2/p102-100-pcie-gen2-linux
cd p102-100-pcie-gen2-linux
sudo python3 scripts/patch_nvidia_ko.py check   # must say UNPATCHED or PATCHED
sudo bash scripts/install.sh
sudo reboot
```

If `check` says `UNKNOWN`, your driver version is not supported: stop there. The installer also stops by itself in that case, before changing anything.

Optional: `install.sh --lock-p0` keeps the memory clock at full speed all the time. It fixes cards that get stuck at 405 MHz and generate only about 3 tokens per second. The price is 51–83 W per card at idle.

## Check that it works

```bash
for b in $(lspci -Dn | awk '/10de:1b07/ {print $1}'); do
  echo "$b $(cat /sys/bus/pci/devices/$b/current_link_speed) x$(cat /sys/bus/pci/devices/$b/current_link_width)"
done
nvidia-smi topo -p2p r
```

Each card should report `5.0 GT/s PCIe x4`. With two cards, the P2P table should show `OK` between them.

`OK` in that table is not proof that the data arrives intact. To check the data itself, build the test with a CUDA toolkit that still supports Pascal (we used 12.9):

```bash
nvcc -gencode arch=compute_61,code=sm_61 -o p2p_check tests/p2p_check.cu && ./p2p_check
```

It should end with `P2P_BIDIRECTIONAL_DATA_INTEGRITY_PASS`.

## If something goes wrong

| Symptom | What to do |
|---|---|
| Still 2.5 GT/s after reboot | Run `systemctl status p102gen2` and `dmesg \| grep p102gen2kr`. Check that the slot supports 5 GT/s. |
| Stopped working after a kernel or driver update | Run `install.sh` again and reboot. The patch and the module belong to one kernel and one driver. |
| Card fell off the bus, Xid 79 | Do a full reboot. If it repeats, add `pci=noaer` to the kernel command line. |
| Service hangs on unbind | Something is using the card. Close `nvtop`, `btop` and CUDA programs, then reboot. |
| About 3 tokens per second | The memory clock is stuck at 405 MHz. Check with `nvidia-smi --query-gpu=clocks.mem --format=csv`, then use `--lock-p0`. |
| Power limit went back to 250 W | Restarting `p102gen2` resets it. Set your `nvidia-smi -pl` value again. |

To remove everything:

```bash
sudo bash scripts/uninstall.sh
sudo reboot
```

## What is in the repository

| Path | Contents |
|---|---|
| [`scripts/`](scripts) | installer, uninstaller, `nvidia.ko` patcher |
| [`src/`](src), [`systemd/`](systemd) | kernel module and the boot service |
| [`tests/`](tests) | P2P data integrity test |
| [`bench/`](bench) | benchmark and server launch scripts |
| [`results/`](results) | detailed reports and raw measurements |
| [`docs/how-it-works.md`](docs/how-it-works.md) | what each trick does, and why Gen3 is out of reach |
| [`AGENTS.md`](AGENTS.md) | instructions for AI coding agents |

## Credits

- [KODAMA-TECHNOLOGY/P102-PCIE2.0ULOCKER](https://github.com/KODAMA-TECHNOLOGY/P102-PCIE2.0ULOCKER): the P102-100 register recipe, for Windows
- [bzbk/p104-100-linux-gen2-x16](https://github.com/bzbk/p104-100-linux-gen2-x16): the 2-byte `nvidia.ko` patch, module structure, `--lock-p0`
- [WJNKAC/nvidia-p104-unlock-gen2-for-linux](https://github.com/WJNKAC/nvidia-p104-unlock-gen2-for-linux): hooking `nv_pci_probe`, guard logic, safety notes
- [dartraiden/NVIDIA-patcher](https://github.com/dartraiden/NVIDIA-patcher): driver patch for mining cards
- [skbskhud/p104-unlock-v3](https://github.com/skbskhud/p104-unlock-v3) and [Cyridd/cmpunlocker](https://github.com/Cyridd/cmpunlocker): Gen3 research

License: [GPL-2.0](LICENSE).
