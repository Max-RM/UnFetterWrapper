"""Build a local ARM32 package from the original Lep's World 3 1.1.0.0 XAP.

Reads the original archive and VC110 runtime files without modifying them.
Generated game files belong outside version control.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import zipfile


ROOT = Path(__file__).resolve().parents[2]
XAP_SHA256 = "69617229c94183ac736185a41574ff26080b51ed6ab0e49444780c19b925e59c"
GAME_DLLS = (
    "LepsWorld3Component.dll", "libcocos2d.dll", "CocosDenshion.dll",
    "libEGL_phone.dll", "libGLESv2_phone.dll", "libcurl.dll",
    "libeay32.dll", "libwebsockets.dll", "ssleay32.dll",
)
VC110 = ("msvcr110.dll", "msvcp110.dll", "vccorlib110.dll")
HOST_FILES = ("UnFetterWrapper.LepsWorld3.exe", "UnFetterWrapper.DLL", "PhoneAppModelHost.dll")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def check_armnt(name, data):
    if len(data) < 0x40 or data[:2] != b"MZ":
        raise ValueError(f"{name}: missing DOS/PE header")
    pe = struct.unpack_from("<I", data, 0x3c)[0]
    if pe + 26 > len(data) or data[pe:pe + 4] != b"PE\0\0":
        raise ValueError(f"{name}: invalid PE header")
    machine = struct.unpack_from("<H", data, pe + 4)[0]
    if machine != 0x1c4:
        raise ValueError(f"{name}: expected ARMNT, got machine 0x{machine:04x}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--xap", required=True, type=Path, help="Original 1.1.0.0 XAP")
    parser.add_argument("--runtime-dir", required=True, type=Path,
                        help="Directory containing the three ARM32 VC110 DLLs")
    parser.add_argument("--host-dir", type=Path, default=ROOT / "dist-leps")
    parser.add_argument("--output", type=Path, default=ROOT / "dist-leps-package" / "LepsWorld3_1.1.0.0_ARM32_UnFetterWrapper")
    parser.add_argument("--windows-only", action="store_true", help="Omit Wine and Android helpers")
    args = parser.parse_args()

    xap = args.xap.read_bytes()
    if digest(xap) != XAP_SHA256:
        parser.error("XAP SHA256 does not match the supported Lep's World 3 1.1.0.0 package")
    output = args.output.resolve()
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        parser.error(f"Output must be a new or empty directory: {output}")

    binaries = {}
    for directory, names in ((args.host_dir, HOST_FILES), (args.runtime_dir, VC110)):
        for name in names:
            data = (directory / name).read_bytes()
            check_armnt(name, data)
            binaries[name] = data

    with zipfile.ZipFile(args.xap) as archive:
        for name in GAME_DLLS:
            data = archive.read(name)
            check_armnt(name, data)
            binaries[name] = data
        assets = []
        for info in archive.infolist():
            parts = info.filename.split("/")
            if parts[0] != "Assets" or info.is_dir():
                continue
            if any(part in ("", ".", "..") or "\\" in part or ":" in part for part in parts):
                raise ValueError(f"Invalid asset path: {info.filename}")
            assets.append(info)
        if not assets:
            raise ValueError("Assets/ is missing or empty in the XAP")

        output.mkdir(parents=True, exist_ok=True)
        hashes = {}
        for name, data in binaries.items():
            (output / name).write_bytes(data)
            hashes[name] = digest(data)
        for info in assets:
            data = archive.read(info)
            target = output.joinpath(*info.filename.split("/"))
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            hashes[info.filename] = digest(data)

    marker = b"Lep's World 3\n"
    (output / ".UnFetterWrapper").write_bytes(marker)
    hashes[".UnFetterWrapper"] = digest(marker)
    source_dir = Path(__file__).parent
    for source, target in (
        ("run_leps_world3.sh", "leps-world3.sh"),
        ("start_android_audio.sh", "start-unfetterwrapper-audio.sh"),
        ("leps-world3.desktop", "leps-world3.desktop"),
        ("leps-world3-gpu.desktop", "leps-world3-gpu.desktop"),
        ("README.md", "README.md"),
    ):
        if args.windows_only:
            continue
        data = (source_dir / source).read_bytes().replace(b"\r\n", b"\n")
        (output / target).write_bytes(data)
        hashes[target] = digest(data)
    manifest = {
        "game": "Lep's World 3", "version": "1.1.0.0", "architecture": "ARMNT",
        "source_xap_sha256": XAP_SHA256,
        "asset_files": len(assets), "sha256": dict(sorted(hashes.items())),
    }
    (output / "package-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Created {output}: {len(binaries)} binaries, {len(assets)} assets")


if __name__ == "__main__":
    main()
