#!/bin/bash
# P102-100 PCIe Gen2 unlock installer (NVIDIA proprietary driver, Linux).
# Tested: NVIDIA 580.196.07, kernel 7.0.14-25-pve (Proxmox 9.2.2), P102-100 10GB.
# Supports one or more P102-100 cards (all 10de:1b07 devices on the host).
set -euo pipefail

LOCK_P0=0
for arg in "$@"; do
  case "$arg" in
    --lock-p0) LOCK_P0=1 ;;
    -h|--help)
      echo "Usage: sudo bash $0 [--lock-p0]"
      echo "  --lock-p0  keep PowerMizer P0 / GDDR5X off stuck 405 MHz (idle power rises)"
      exit 0 ;;
    *) echo "ERROR: unknown argument: $arg" >&2; exit 1 ;;
  esac
done

[[ ${EUID} -eq 0 ]] || { echo "run as root"; exit 1; }
HERE="$(cd "$(dirname "$0")/.." && pwd)"
KVER="$(uname -r)"
BDFS="$(lspci -Dn | awk '/10de:1b07/ {print $1}')"
[[ -n "${BDFS}" ]] || { echo "ERROR: NVIDIA P102-100 (10de:1b07) not found"; exit 1; }
echo "[*] P102-100 at: $(echo ${BDFS}), kernel ${KVER}"

# 1) Patch nvidia.ko: block driver's Gen1 downgrade (mode=1 bail).
python3 "${HERE}/scripts/patch_nvidia_ko.py" check
python3 "${HERE}/scripts/patch_nvidia_ko.py" apply

# 2) Build and install the kernel module.
make -C "${HERE}/src" KVER="${KVER}"
install -d "/lib/modules/${KVER}/extra"
install -m 0644 "${HERE}/src/p102gen2kr.ko" "/lib/modules/${KVER}/extra/p102gen2kr.ko"
depmod -a "${KVER}"

# 3) Driver registry hints (Gen2 allow + verified P2P override).
# Do NOT add RMPcieP2PType=1 / RMForceStaticBar1=1 / PeerMappingOverride=1 /
# RMForceP2PType=1: on Pascal 580 they produce broken/stale peer mappings.
DWORDS="RmForceEnableGen2=1;RMPcieLinkSpeed=1;ForceP2P=0x111;CLForceP2P=0x111;RMDisableFeatureDisablement=1"
PM_OPT=""
if [[ ${LOCK_P0} -eq 1 ]]; then
  DWORDS="${DWORDS};OverrideMaxPerf=0x1;PowerMizerEnable=0x1;PerfLevelSrc=0x2222;PowerMizerDefault=0x1;PowerMizerDefaultAC=0x1"
  PM_OPT=" NVreg_DynamicPowerManagement=0x00"
fi
cat > /etc/modprobe.d/99-p102-gen2.conf <<EOF
# P102-100: keep driver from downgrading PCIe to Gen1 + P2P (verified 2026-12-25, driver 580.196.07)
# Working P2P override: ForceP2P+CLForceP2P+RMDisableFeatureDisablement, default PCIe P2P path.
# Do NOT add RMPcieP2PType=1 / RMForceStaticBar1=1 / PeerMappingOverride=1 / RMForceP2PType=1:
# on Pascal those produced wrong/stale peer mappings (peer writes lost, cudaMemcpyPeer zeros).
options nvidia NVreg_RegistryDwords="${DWORDS}"
options nvidia NVreg_DmaRemapPeerMmio=0${PM_OPT}
EOF

# 4) systemd unit (boot-time push before containers start).
install -m 0644 "${HERE}/systemd/p102gen2.service" /etc/systemd/system/p102gen2.service
systemctl daemon-reload
systemctl enable p102gen2.service

# 5) Bring-up hint: this kernel path relies on no AER fatal reset during retrain.
if ! grep -q 'pci=noaer' /proc/cmdline; then
  echo "[!] Kernel cmdline has no 'pci=noaer'. If bring-up wedges the link,"
  echo "    add pci=noaer to GRUB_CMDLINE_LINUX_DEFAULT and run update-grub."
fi

echo
echo "Installed. Reboot to load patched nvidia.ko and run p102gen2.service, then verify:"
for BDF in ${BDFS}; do
  echo "  cat /sys/bus/pci/devices/${BDF}/current_link_speed   # expect 5.0 GT/s"
  echo "  lspci -s ${BDF} -vv | grep LnkSta                    # expect Speed 5GT/s, Width x4"
done
echo "  dmesg | grep p102gen2kr"
