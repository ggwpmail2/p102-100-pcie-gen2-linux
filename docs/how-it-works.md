# How it works

[Русский](how-it-works.ru.md) · [README](../README.md)

There are three independent tricks: Gen2 doubles the bus speed, P2P lets two cards talk directly, and the optional P0 lock keeps the memory clock up.

## Gen2: a faster link to the card

### Why it matters

When a model does not fit in VRAM, part of it stays in system RAM and crosses PCIe while the model runs. The stock P102-100 has only four lanes at Gen1 speed, so that path becomes the bottleneck. Gen2 doubles the speed of the same four lanes: 0.78 → 1.62 GB/s to the card, 0.85 → 1.67 GB/s back.

If everything already fits in VRAM, the gain is small, because little data crosses the bus.

### What blocks it

1. The card starts with Gen2 disabled in its registers.
2. Even after those registers are changed, the NVIDIA driver pushes the link back to Gen1 whenever a program starts CUDA.

### What we do

```mermaid
flowchart TD
    A[Boot: p102gen2.service] --> B[Patched nvidia.ko loads<br/>it no longer accepts the Gen1 command]
    B --> C[p102gen2kr module hooks the driver's probe]
    C --> D[Cards are unbound and bound again]
    D --> E[Module enables Gen2 in the card's registers]
    E --> F[Card and slot retrain the link at 5 GT/s]
    F --> G[Second unbind and bind<br/>the driver now sees Gen2 from the start]
```

**The driver patch** ([`scripts/patch_nvidia_ko.py`](../scripts/patch_nvidia_ko.py)) changes two bytes in `nvidia.ko`. The function that sets link speed accepts modes 1, 2 and 3. After the patch it accepts only 2 and 3, so the request for Gen1 is ignored. The script looks for one exact byte pattern, keeps a backup and refuses to touch a driver it does not recognise.

**The kernel module** ([`src/p102gen2kr.c`](../src/p102gen2kr.c)) writes these registers through BAR0 as soon as the driver has initialised the card:

| Register | Mask | Value | Purpose |
|---|---|---|---|
| `0x8872C` | `0xF` | `6` | trigger link training |
| `0x2241C` | `0x81` | `0x81` | live capability gates |
| `0x8841C` | `0x6000` | `0` | clear the Gen2 disable bits |
| `0x8C2C0` | `0x4` | `0` | clear another Gen2 disable bit |
| `0x8C300` | `0x10` | `0` | companion control bit |
| `0x8C040` | `0xC0000` | `0x40000` | select 5 GT/s |
| `0x8C1C0` | `0xF0000` | `0x20000` | link rate: Gen2 |
| `0x88610` | `0x1001` | `1` | capability block setting from the original recipe |

It then sets the target speed to 5 GT/s on both the card and the slot and asks the slot to retrain. A guard loop checks every 200 ms and repeats the training if the link drops.

**The second unbind and bind** is there for reporting. Without it `nvidia-smi` could show Gen1 for a card that was already running at Gen2.

The registers are volatile: they return to stock at power-off, which is why the service runs at every boot. The link stays x4, because that is how the card is wired.

### Limits of the module

- Before writing `0x8C040` the module checks that bit 29 is 1, bit 31 is 0 and bit 0 is 0. Other combinations drop the card off the bus.
- Never write these registers from user space through `mmap` or `/dev/mem` while the link is active. That caused a fatal PCIe error and Xid 79, and only a reboot helped.

## P2P: cards exchanging data directly

### Why it matters

With tensor parallelism both cards compute a part of every layer and swap results all the time. Without P2P each swap goes through system RAM. With P2P one card reads and writes the other card's memory directly.

```mermaid
flowchart LR
    subgraph S1["Without P2P"]
        A1[Card 0] --> R[System RAM] --> B1[Card 1]
    end
    subgraph S2["With P2P"]
        A2[Card 0] <--> B2[Card 1]
    end
```

P2P does not make the bus faster. It uses the same Gen2 x4 link, at 1.43 GB/s each way, and removes the stop in system RAM.

### How it is enabled

The driver marks P2P as unsupported on this card (`CNS` in `nvidia-smi topo -p2p r`). Module options override that, with no additional binary patch. The installer writes them to `/etc/modprobe.d/99-p102-gen2.conf`:

```
options nvidia NVreg_RegistryDwords="RmForceEnableGen2=1;RMPcieLinkSpeed=1;ForceP2P=0x111;CLForceP2P=0x111;RMDisableFeatureDisablement=1"
options nvidia NVreg_DmaRemapPeerMmio=0
```

- `ForceP2P=0x111` turns on peer reads and writes.
- `CLForceP2P` and `RMDisableFeatureDisablement` come from recipes for other mining cards. We found no trace of `CLForceP2P` in driver 580.196.07, so it probably does nothing there.
- `NVreg_DmaRemapPeerMmio=0` tells the driver not to remap the other card's addresses for DMA. We tested with `intel_iommu=off`.
- `RmForceEnableGen2` and `RMPcieLinkSpeed` belong to the Gen2 part.

> [!CAUTION]
> Do not add `RMPcieP2PType=1`, `RMForceStaticBar1=1`, `PeerMappingOverride=1` or `RMForceP2PType=1`. They appear in recipes for newer cards. On the P102-100 `nvidia-smi` still says `OK`, but the cards read stale memory and copies arrive as zeros. Run [`tests/p2p_check.cu`](../tests/p2p_check.cu) after any change to these options.

### Making engines use it

Engines built on NCCL need `NCCL_P2P_DISABLE=0 NCCL_P2P_LEVEL=PHB`. Their log should then say `via P2P`. For vLLM keep `--disable-custom-all-reduce`.

| Setup | Effect of P2P |
|---|---|
| vLLM, tensor parallel | prefill +11–12%, decode +1–2% |
| llama.cpp, `-sm tensor` | prefill +3–8%, decode within noise |
| beellama.cpp, `-sm tensor` | prefill +4–6%, decode within noise |
| vLLM, pipeline parallel | no change |
| Strata, layer split | not used by the engine |
| NInfer-all, peer transports | prefill 17–41% slower, keep `--tensor-parallel-transport host` |

Full numbers are in [BENCHMARKS.md](../BENCHMARKS.md#what-p2p-changes).

## P0 lock: no more 405 MHz

After idling, the card's memory clock can stay at 405 MHz instead of 5508 MHz even under load. Generation then drops to about 3 tokens per second. `install.sh --lock-p0` adds PowerMizer options that keep the card in its fastest state.

The cost is idle power: 51–83 W per card. Without the lock you can warm the cards up with a load and check `clocks.mem` before you start working.

## Gen3: not achieved

Gen3 would double the speed again. We did not get it, for two reasons:

- **The card.** After the Gen2 unlock it advertises only 2.5 and 5 GT/s. The register that reflects the factory fuses says Gen3 is disabled. On the related P104-100, [skbskhud](https://github.com/skbskhud/p104-unlock-v3) found that writes asking for Gen3 are silently reduced to Gen2.
- **Our slots.** Both slots we used top out at 5 GT/s.

There is one lead. [Cyridd/cmpunlocker](https://github.com/Cyridd/cmpunlocker) reached Gen3 on the newer CMP 40HX by overriding the shadow copies of the fuses before the driver loads. That method depends on Turing hardware. On our P102-100 the matching control registers were unreadable (`0xbadf5040`), and nobody has ported the method. It remains an open question.
