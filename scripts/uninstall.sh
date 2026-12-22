#!/bin/bash
# Remove P102-100 PCIe Gen2 unlock (revert nvidia.ko patch, module, service, modprobe conf).
set -euo pipefail

[[ ${EUID} -eq 0 ]] || { echo "run as root"; exit 1; }
HERE="$(cd "$(dirname "$0")/.." && pwd)"
KVER="$(uname -r)"

systemctl disable --now p102gen2.service 2>/dev/null || true
rm -f /etc/systemd/system/p102gen2.service
systemctl daemon-reload
rm -f /etc/modprobe.d/99-p102-gen2.conf
rm -f "/lib/modules/${KVER}/extra/p102gen2kr.ko"
depmod -a "${KVER}"
python3 "${HERE}/scripts/patch_nvidia_ko.py" revert || true

echo "Removed. Reboot to restore stock behavior."
