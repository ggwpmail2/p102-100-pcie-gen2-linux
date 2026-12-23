#!/bin/bash
# P102-100 PCIe Gen2 unlock installer (NVIDIA proprietary driver, Linux).
# Tested: NVIDIA 580.196.07, kernel 7.0.14-25-pve (Proxmox 9.2.2), P102-100 10GB.
# Supports one or more P102-100 cards (all 10de:1b07 devices on the host).
set -euo pipefail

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

# 3) Driver registry hints (Gen2 allow).
cat > /etc/modprobe.d/99-p102-gen2.conf <<'EOF'
options nvidia NVreg_RegistryDwords="RmForceEnableGen2=1;RMPcieLinkSpeed=1"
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
