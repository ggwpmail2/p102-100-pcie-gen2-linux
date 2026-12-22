#!/usr/bin/env python3
"""
Portable 2-byte PCIe Gen1-downgrade blocker for NVIDIA Linux proprietary driver (nvidia.ko / nvidia.ko.zst).

Verified signature (32 bytes, unique hit on NVIDIA 580.178.04 / 580.196.11):
  8d 42 ff  ...  83 f8 02  0f 87   (allow modes {1, 2, 3})
Patched to:
  8d 42 fe  ...  83 f8 01  0f 87   (allow modes {2, 3}; mode=1 bails returning %r12d = 0)
"""
import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BACKUP_ROOT = Path("/var/lib/p104-gen2-x16/backup")

SIG_HEX = "8d42ff415641554989fd41544531e4534883ed404889751089550c83f8020f87"
SIG_ORIG = bytes.fromhex(SIG_HEX)

SIG_PATCHED = bytearray(SIG_ORIG)
SIG_PATCHED[2] = 0xFE
SIG_PATCHED[0x1D] = 0x01
SIG_PATCHED = bytes(SIG_PATCHED)

OFF_LEA = 2
OFF_CMP = 0x1D


def kernel_release() -> str:
    return subprocess.check_output(["uname", "-r"], text=True).strip()


def find_module(override: str | None) -> Path:
    if override:
        p = Path(override)
        if not p.exists():
            raise FileNotFoundError(f"Module not found: {p}")
        return p
    out = subprocess.check_output(["modinfo", "-n", "nvidia"], text=True).strip()
    p = Path(out)
    if not p.exists():
        raise FileNotFoundError(f"Module reported by modinfo not found: {p}")
    return p


def backup_path_for(mod_path: Path) -> Path:
    kver = kernel_release()
    return BACKUP_ROOT / kver / f"{mod_path.name}.orig"


def md5_file(p: Path) -> str:
    h = hashlib.md5()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def is_zstd(p: Path) -> bool:
    return p.name.endswith(".zst")


def read_uncompressed(mod_path: Path) -> bytes:
    if is_zstd(mod_path):
        return subprocess.check_output(["zstdcat", str(mod_path)])
    return mod_path.read_bytes()


def find_all(data: bytes, needle: bytes) -> list[int]:
    hits = []
    pos = 0
    while True:
        idx = data.find(needle, pos)
        if idx == -1:
            break
        hits.append(idx)
        pos = idx + 1
    return hits


def cmd_check(mod_path: Path) -> int:
    data = read_uncompressed(mod_path)
    orig_hits = find_all(data, SIG_ORIG)
    patched_hits = find_all(data, SIG_PATCHED)
    bkp = backup_path_for(mod_path)
    print(f"Target: {mod_path}")
    print(f"  compression     : {'zstd' if is_zstd(mod_path) else 'none'}")
    print(f"  file size       : {mod_path.stat().st_size}")
    print(f"  file md5        : {md5_file(mod_path)}")
    print(f"  uncompressed    : {len(data)}")
    print(f"  backup path     : {bkp} (exists={bkp.exists()})")
    if len(orig_hits) == 1 and len(patched_hits) == 0:
        print(f"  STATUS: UNPATCHED (unique orig hit at {hex(orig_hits[0])})")
        return 0
    if len(patched_hits) == 1 and len(orig_hits) == 0:
        print(f"  STATUS: PATCHED (unique patched hit at {hex(patched_hits[0])})")
        return 0
    print(
        f"  STATUS: UNKNOWN (orig_hits={list(map(hex, orig_hits))}, "
        f"patched_hits={list(map(hex, patched_hits))})"
    )
    return 2


def cmd_apply(mod_path: Path) -> int:
    if os.geteuid() != 0:
        print("ERROR: apply must be run as root (sudo).", file=sys.stderr)
        return 1

    data = bytearray(read_uncompressed(mod_path))
    orig_hits = find_all(data, SIG_ORIG)
    patched_hits = find_all(data, SIG_PATCHED)

    if len(patched_hits) == 1 and len(orig_hits) == 0:
        print(f"Already PATCHED at {hex(patched_hits[0])}. Nothing to do.")
        return 0
    if len(orig_hits) != 1:
        print(
            f"ERROR: expected 1 unique signature hit, found {len(orig_hits)}: "
            f"{list(map(hex, orig_hits))}",
            file=sys.stderr,
        )
        return 2

    bkp = backup_path_for(mod_path)
    bkp.parent.mkdir(parents=True, exist_ok=True)
    if not bkp.exists():
        shutil.copy2(mod_path, bkp)
        print(f"Backed up original to: {bkp} (md5={md5_file(bkp)})")

    pos = orig_hits[0]
    assert data[pos + OFF_LEA] == 0xFF
    assert data[pos + OFF_CMP] == 0x02
    data[pos + OFF_LEA] = 0xFE
    data[pos + OFF_CMP] = 0x01

    assert find_all(data, SIG_PATCHED) == [pos]
    assert find_all(data, SIG_ORIG) == []

    with tempfile.TemporaryDirectory(prefix="p104-patch-") as td:
        raw_ko = Path(td) / "nvidia.ko"
        raw_ko.write_bytes(data)
        if is_zstd(mod_path):
            out_file = Path(td) / "nvidia.ko.zst"
            subprocess.check_call(
                ["zstd", "-q", "-T0", "-19", "-o", str(out_file), str(raw_ko)]
            )
        else:
            out_file = raw_ko

        # Round-trip verify before replacing on disk
        verify_data = read_uncompressed(out_file)
        assert find_all(verify_data, SIG_PATCHED) == [pos]
        assert find_all(verify_data, SIG_ORIG) == []

        shutil.copymode(mod_path, out_file)
        tmp_dest = mod_path.with_name(f".{mod_path.name}.p104tmp")
        shutil.copy2(out_file, tmp_dest)
        os.replace(tmp_dest, mod_path)

    print(f"PATCHED {mod_path} at uncompressed offset {hex(pos)} (ff->fe, 02->01)")
    print(f"New file md5: {md5_file(mod_path)}")
    return 0


def cmd_revert(mod_path: Path) -> int:
    if os.geteuid() != 0:
        print("ERROR: revert must be run as root (sudo).", file=sys.stderr)
        return 1
    bkp = backup_path_for(mod_path)
    if not bkp.exists():
        print(f"ERROR: backup file missing: {bkp}", file=sys.stderr)
        return 1

    tmp_dest = mod_path.with_name(f".{mod_path.name}.p104tmp")
    shutil.copy2(bkp, tmp_dest)
    os.replace(tmp_dest, mod_path)
    print(f"Reverted {mod_path} from {bkp} (md5={md5_file(mod_path)})")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Patch/revert 2-byte Gen1-downgrade blocker in nvidia.ko(.zst)"
    )
    parser.add_argument("action", choices=["check", "apply", "revert"])
    parser.add_argument("--module", help="Explicit path to nvidia.ko or nvidia.ko.zst")
    args = parser.parse_args()

    mod_path = find_module(args.module)
    if args.action == "check":
        return cmd_check(mod_path)
    if args.action == "apply":
        return cmd_apply(mod_path)
    return cmd_revert(mod_path)


if __name__ == "__main__":
    raise SystemExit(main())
