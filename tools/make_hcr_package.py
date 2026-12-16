#!/usr/bin/env python3
"""Clean Hill Climb Racing 1.27.0.32 ARM32 package from the stock APPX.

Extracts the APPX, drops AppxSignature.p7x, applies the host bootstrap
(.d3imp import section, the CRT call at file 0x119690, the trampoline at
file 0x11A350), then adds UnFetterWrapper.DLL, the Open-Saves-Folder helper
and the .UnFetterWrapper marker.

The executable is named UnFetterWrapper.HillClimbRacing.exe. The stock
HillClimbRacing.WindowsPhone.exe is removed: .WindowsPhone is omitted and
the name is not shortened to HCR. The output folder uses the same full
name, HillClimbRacing_1.27.0.32_ARM32_UnFetterWrapper. AutoModificator
and the coin-pack switch are commented out below: the toggle worked
poorly and is not in the release.

arm32/bin ships the ARM32 files the package needs on a machine that has
no Visual Studio: vcruntime140.dll (the host CRT; Win11 ARM64 has no
ARM32 copy in SysArm32, and without it the exe exits 0xC000007B before
the host log is written) and the three VC120 Phone runtimes the game and
ANGLE import (msvcr120_app.dll, msvcp120_app.dll, vccorlib120_app.dll).
Those three are not inside the game APPX.
"""
from __future__ import annotations

import argparse
import shutil
import zipfile
from pathlib import Path

import hcr_coins  # coin switch and AutoModificator config; call sites are commented out
from mcbe_package import remove_p7x_files
from saves_folder import write_saves_helper

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BIN = ROOT / "arm32" / "bin"
DEFAULT_AM = BIN / "Auto_Modificator_llvm_ARM32.exe"
VCRUNTIME = BIN / "vcruntime140.dll"

STOCK_EXE = "HillClimbRacing.WindowsPhone.exe"
EXE_NAME = hcr_coins.EXE_NAME
OUT_NAME = "HillClimbRacing_1.27.0.32_ARM32_UnFetterWrapper"
MARKER_TEXT = "Hill Climb Racing"
VC120 = ("msvcr120_app.dll", "msvcp120_app.dll", "vccorlib120_app.dll")
DATA_SUBDIR = "Win32Craft\\HillClimbRacing"
GAME_TITLE = "Hill Climb Racing"

BOOTSTRAP_EDITS = (
    (0x10E, bytes.fromhex("07")),
    (0x129, bytes.fromhex("a4")),
    (0x159, bytes.fromhex("90")),
    (0x167, bytes.fromhex("81")),
    (0x188, bytes.fromhex("00801c")),
    (0x18C, bytes.fromhex("90")),
    (0x208, bytes.fromhex("60")),
    (0x2F0, bytes.fromhex("2e6433696d70")),
    (0x2F8, bytes.fromhex("d801")),
    (0x2FD, bytes.fromhex("801c")),
    (0x301, bytes.fromhex("02")),
    (0x305, bytes.fromhex("381c")),
    (0x314, bytes.fromhex("40")),
    (0x317, bytes.fromhex("c0")),
    (0x119690, bytes.fromhex("5ffe")),
    (0x11A350, bytes.fromhex("dff808c0fc44dcf800c0604764d20a00")),
)

BOOTSTRAP_TAIL = bytes.fromhex(
    "50e5170000000000000000007cef1700e8b0110024e5170000000000000000008aef1700bcb01100a8e4170000000000"
    "0000000076f0170040b0110068e4170000000000000000009af0170000b0110090e417000000000000000000baf01700"
    "28b01100b4e417000000000000000000dcf017004cb0110084e417000000000000000000fef017001cb0110084e51700"
    "00000000000000001c4d18001cb11100a8ee17000000000000000000c457180040ba110094ec17000000000000000000"
    "046018002cb8110034ed17000000000000000000c6661800ccb81100d8e417000000000000000000fe68180070b01100"
    "98e4170000000000000000001e69180030b01100cce4170000000000000000004869180064b0110000e5170000000000"
    "000000009c6a180098b01100e4e417000000000000000000c46a18007cb01100f0e417000000000000000000ec6a1800"
    "88b01100f8e417000000000000000000146b180090b01100b4811c00000000000000000090811c00bc811c0000000000"
    "0000000000000000000000000000000077696e333263726166742e646c6c0000000057696e3332426f6f747374726170"
    "00000000a0811c0000000000a0811c000000000000000000000000000000000000000000000000000000000000000000"
    "0000000000000000000000000000000000000000000000000000000000000000"
)


APPCONTAINER = 0x1000


def clear_appcontainer(path: Path) -> None:
    """Windows 10 ARM32 build 15035 refuses to map a PE that still has
    IMAGE_DLLCHARACTERISTICS_APPCONTAINER into a desktop process and reports
    0xc000a200 against the exe. Wine and Windows 11 ignore the bit."""
    data = bytearray(path.read_bytes())
    if len(data) < 0x40 or data[:2] != b"MZ":
        return
    e = int.from_bytes(data[0x3C:0x40], "little")
    if e + 0x60 > len(data) or data[e:e + 4] != b"PE\0\0":
        return
    magic = int.from_bytes(data[e + 24:e + 26], "little")
    if magic not in (0x10B, 0x20B):
        return
    off = e + 0x5E
    flags = int.from_bytes(data[off:off + 2], "little")
    if (flags & APPCONTAINER) == 0:
        return
    data[off:off + 2] = (flags & ~APPCONTAINER).to_bytes(2, "little")
    path.write_bytes(data)
    print("cleared APPCONTAINER on %s" % path.name)


def apply_bootstrap(exe: bytearray) -> None:
    for offset, data in BOOTSTRAP_EDITS:
        exe[offset:offset + len(data)] = data
    # Keep the ILT, IAT and bootstrap literal at their original RVAs.
    tail = bytearray(BOOTSTRAP_TAIL)
    tail[0x174:0x178] = (0x1C81C4).to_bytes(4, 'little')
    tail[0x190:0x1A0] = bytes(16)
    tail[0x1C4:0x1D8] = b'UnFetterWrapper.DLL\0'
    exe += tail


def build(appx: Path, out: Path, dll: Path, am: Path | None, runtime: Path | None, force: bool) -> None:
    if out.name.upper().startswith("HCR"):
        raise SystemExit("output folder must be named %s, not shortened to HCR (%s)" % (OUT_NAME, out.name))
    if out.exists():
        if not force:
            raise SystemExit("output already exists: %s (pass --force to replace it)" % out)
        shutil.rmtree(out)
    out.mkdir(parents=True)
    with zipfile.ZipFile(appx) as package:
        package.extractall(out)
    stock = out / STOCK_EXE
    if not stock.is_file():
        raise SystemExit("APPX has no %s" % STOCK_EXE)
    exe = bytearray(stock.read_bytes())
    stock.unlink()
    apply_bootstrap(exe)
    # AutoModificator and the coin-pack switch. Left out of the release: the
    # toggle worked poorly. Restore these lines to put that test tool back.
    # original = bytearray(exe)
    # state = hcr_coins.apply_coins(exe)
    # (out / (EXE_NAME + ".orig")).write_bytes(original)
    (out / EXE_NAME).write_bytes(exe)
    print("exe %s" % EXE_NAME)
    shutil.copy2(dll, out / "UnFetterWrapper.DLL")
    # if am is not None:
    #     shutil.copy2(am, out / "Auto_Modificator_llvm_ARM32.exe")
    # hcr_coins.write_config(out / "config.json")
    del am
    if not VCRUNTIME.is_file():
        raise SystemExit("missing ARM32 vcruntime140.dll: %s" % VCRUNTIME)
    shutil.copy2(VCRUNTIME, out / VCRUNTIME.name)
    print("runtime %s" % VCRUNTIME.name)
    for name in VC120:
        source = BIN / name
        if not source.is_file():
            raise SystemExit("missing ARM32 %s: %s" % (name, source))
        shutil.copy2(source, out / name)
        print("runtime %s" % name)
    if runtime is not None:
        for path in sorted(runtime.iterdir()):
            if path.is_file() and path.suffix.lower() == ".dll" and not (out / path.name).exists():
                shutil.copy2(path, out / path.name)
                print("runtime %s" % path.name)
    for path in remove_p7x_files(out):
        print("removed %s" % path.relative_to(out))
    (out / ".UnFetterWrapper").write_bytes((MARKER_TEXT + "\n").encode("ascii"))
    created = write_saves_helper(out, DATA_SUBDIR, GAME_TITLE)
    print("marker .UnFetterWrapper; helper %s" % ", ".join(created))
    bat = out / "run-fl91.bat"
    bat.write_bytes(
        b"@echo off\r\n"
        b"cd /d \"%~dp0\"\r\n"
        b"start \"\" UnFetterWrapper.HillClimbRacing.exe\r\n"
    )
    print("launch run-fl91.bat")
    for path in sorted(out.rglob("*")):
        if path.is_file() and path.suffix.lower() in (".exe", ".dll"):
            clear_appcontainer(path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--appx", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path(OUT_NAME),
                        help="output folder (default: %s, the full game name, not HCR)" % OUT_NAME)
    parser.add_argument("--dll", type=Path, required=True)
    parser.add_argument("--am", type=Path, default=DEFAULT_AM if DEFAULT_AM.is_file() else None)
    parser.add_argument("--runtime-dir", type=Path)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    if not args.appx.is_file():
        raise SystemExit("APPX not found: %s" % args.appx)
    if not args.dll.is_file():
        raise SystemExit("host DLL not found: %s" % args.dll)
    # if args.am is not None and not args.am.is_file():
    #     raise SystemExit("AutoModificator not found: %s" % args.am)
    build(args.appx, args.out, args.dll, args.am, args.runtime_dir, args.force)


if __name__ == "__main__":
    main()
