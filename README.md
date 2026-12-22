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
   a safety net.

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
of the GPU (this triggers `nv_pci_probe` → kretprobe → push), then starts
`nvidia-persistenced` again.

## Install

Requirements: kernel headers for the running kernel, `gcc`, `make`, `python3`,
proprietary NVIDIA driver installed and working (`nvidia-smi` OK).

```bash
sudo bash scripts/install.sh
sudo reboot
```

Verify:

```bash
cat /sys/bus/pci/devices/0000:03:00.0/current_link_speed   # 5.0 GT/s PCIe
cat /sys/bus/pci/devices/0000:03:00.0/current_link_width   # 4
lspci -s 0000:03:00.0 -vv | grep -E 'LnkSta:|LnkCtl2:'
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

## PCIe Gen3 (8.0 GT/s) — not possible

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

So Gen2 x4 is the practical ceiling; the only theoretical Gen3 path is
physical fuse/OTP tampering (not software).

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

License: GPL-2.0 (see `LICENSE`).
