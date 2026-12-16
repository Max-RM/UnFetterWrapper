#!/usr/bin/env python3
"""Create the Win32-hosted Minecraft 1.1.5 ARM32 executable.

Same loader shape as tools/1.2.8-arm32-patcher.py, for the stock
Minecraft 1.1.5.0 ARM32 image (UWP, machine 0x01C4, SizeOfImage 0x0134A000):

  * DllCharacteristics 0x9140 -> 0x8140 (clear APPCONTAINER)
  * the four *_APP.dll runtime imports are renamed to the desktop CRT
  * a new .d3imp section (RVA 0x0134A000) holds the rebuilt import directory
    plus win32craft.dll!Win32Bootstrap
  * the `bl` inside __scrt_common_main_seh that calls invoke_main
    (RVA 0x009927DA -> 0x009931B0) is redirected to a 16-byte trampoline
    in the zero padding at the end of .text
  * SizeOfImage becomes 0x0134B000, which is how win32craft.dll identifies
    this build

--fmod-dll / --fmod-out renames VCRUNTIME140_APP.dll and clears APPCONTAINER
on fmod_WSA82_ARM.dll so the loader can map it in a desktop process.
"""

from __future__ import annotations

import argparse
import hashlib
import struct
from dataclasses import dataclass
from pathlib import Path


EXPECTED_SHA256 = "56de862734e1b021da04859c0729e2c34ef5a3f593462c36ce71471a1a748977"
EXPECTED_SIZE = 19_596_800
EXPECTED_FMOD_SHA256 = "6f485add1488c028edb658afb8e418ce91f47f8a8f65e2e718f14367f553845c"
EXPECTED_FMOD_SIZE = 1_129_472

IMAGE_FILE_MACHINE_ARMNT = 0x01C4
EXPECTED_DESCRIPTORS = 43
EXPECTED_IMPORT_DIRECTORY = (0x0101B778, 0x370)

DLL_CHARACTERISTICS_ORIGINAL = 0x9140
DLL_CHARACTERISTICS_PATCHED = 0x8140
FMOD_DLL_CHARACTERISTICS_ORIGINAL = 0x1140
FMOD_DLL_CHARACTERISTICS_PATCHED = 0x0140

NEW_SECTION_NAME = b".d3imp\0\0"
NEW_SECTION_RVA = 0x0134A000
NEW_SECTION_RAW_OFFSET = 0x012B0600
NEW_SECTION_FLAGS = 0xC0000040
IMAGE_SIZE_115_ARM_PATCHED = 0x0134B000

# __scrt_common_main_seh (sub_992734): `bl invoke_main` (sub_9931b0).
# r0-r3 are set up for that call and are not read by Win32Bootstrap.
# The trampoline tail-jumps with `bx ip`, so LR stays the call site + 4.
CALL_SITE_RVA = 0x009927DA
CALL_SITE_FILE_OFFSET = 0x00991BDA
CALL_SITE_ORIGINAL = bytes.fromhex("00f0e9fc")
INVOKE_MAIN_RVA = 0x009931B0

TRAMPOLINE_RVA = 0x00A65A80
TRAMPOLINE_FILE_OFFSET = 0x00A64E80
TEXT_SECTION_OLD_VIRTUAL_SIZE = 0x00A64A80
TEXT_SECTION_NEW_VIRTUAL_SIZE = 0x00A64A90
TRAMPOLINE_CODE = bytes.fromhex(
    "dff808c0"   # ldr.w ip, [pc, #8]
    "fc44"       # add   ip, pc
    "dcf800c0"   # ldr.w ip, [ip]
    "6047"       # bx    ip
)
TRAMPOLINE_PC_BIAS = 8

DLL_RENAMES = (
    (b"vccorlib140_app.DLL", b"vccorlib140.DLL", "desktop vccorlib"),
    (b"MSVCP140_APP.dll", b"MSVCP140.dll", "desktop MSVCP"),
    (b"CONCRT140_APP.dll", b"CONCRT140.dll", "desktop CONCRT"),
    (b"VCRUNTIME140_APP.dll", b"VCRUNTIME140.dll", "desktop VCRUNTIME"),
)

WIN32CRAFT_REQUIRED_REDIRECTS = {
    b"xinputuap.dll",
}
# Intersection of the 1.2.8 ARM redirect set and this image's imports.
# com-l1-1-0 and winrt-error-l1-1-0 are not imported by 1.1.5.
WIN32CRAFT_OPTIONAL_API_SETS = {
    b"api-ms-win-core-winrt-error-l1-1-1.dll",
    b"api-ms-win-core-winrt-l1-1-0.dll",
    b"api-ms-win-core-winrt-string-l1-1-0.dll",
    b"api-ms-win-eventing-provider-l1-1-0.dll",
}

DEFAULT_EXE = Path(r"C:\Users\Max\Documents\!TMP\Minecraft_1.1.5.0_ARM32\Minecraft.Windows.exe")
DEFAULT_FMOD = Path(r"C:\Users\Max\Documents\!TMP\Minecraft_1.1.5.0_ARM32\fmod_WSA82_ARM.dll")


def align(value: int, boundary: int) -> int:
    return (value + boundary - 1) & ~(boundary - 1)


def checked_write(image: bytearray, offset: int, expected: bytes,
                  replacement: bytes, label: str) -> None:
    actual = bytes(image[offset:offset + len(expected)])
    if actual != expected:
        raise ValueError(
            f"{label}: file+0x{offset:x} contains {actual.hex()}, "
            f"expected {expected.hex()}"
        )
    if len(expected) != len(replacement):
        raise ValueError(f"{label}: replacement length mismatch")
    image[offset:offset + len(replacement)] = replacement
    print(f"{label}: file+0x{offset:x}")


def replace_all(image: bytearray, old: bytes, new: bytes,
                expected_count: int, label: str) -> None:
    positions: list[int] = []
    start = 0
    while True:
        position = image.find(old, start)
        if position < 0:
            break
        positions.append(position)
        start = position + len(old)
    if len(positions) != expected_count:
        raise ValueError(
            f"{label}: expected {expected_count} occurrences, "
            f"found {len(positions)}"
        )
    if len(new) > len(old):
        raise ValueError(f"{label}: replacement is too long")
    for position in positions:
        image[position:position + len(old)] = new.ljust(len(old), b"\0")
        print(f"{label}: file+0x{position:x}")


def encode_thumb2_bl(site_rva: int, target_rva: int) -> bytes:
    displacement = target_rva - (site_rva + 4)
    if displacement & 1 or not -(1 << 24) <= displacement < (1 << 24):
        raise ValueError(f"BL displacement {displacement} is odd or outside +-16 MiB")
    value = displacement & 0x1FFFFFF
    sign = (value >> 24) & 1
    i1 = (value >> 23) & 1
    i2 = (value >> 22) & 1
    imm10 = (value >> 12) & 0x3FF
    imm11 = (value >> 1) & 0x7FF
    j1 = (~(i1 ^ sign)) & 1
    j2 = (~(i2 ^ sign)) & 1
    first = 0xF000 | (sign << 10) | imm10
    second = 0xD000 | (j1 << 13) | (j2 << 11) | imm11
    return struct.pack("<2H", first, second)


def decode_thumb2_bl(code: bytes, site_rva: int) -> int:
    first, second = struct.unpack("<2H", code[:4])
    if first & 0xF800 != 0xF000 or second & 0xD000 != 0xD000:
        raise ValueError(f"not a Thumb-2 BL: {code[:4].hex()}")
    sign = (first >> 10) & 1
    j1 = (second >> 13) & 1
    j2 = (second >> 11) & 1
    i1 = (~(j1 ^ sign)) & 1
    i2 = (~(j2 ^ sign)) & 1
    value = (sign << 24) | (i1 << 23) | (i2 << 22) | \
        ((first & 0x3FF) << 12) | ((second & 0x7FF) << 1)
    if sign:
        value -= 1 << 25
    return site_rva + 4 + value


def build_trampoline(trampoline_rva: int, cell_rva: int) -> bytes:
    literal = (cell_rva - (trampoline_rva + TRAMPOLINE_PC_BIAS)) & 0xFFFFFFFF
    return TRAMPOLINE_CODE + struct.pack("<I", literal)


@dataclass
class Section:
    name: bytes
    virtual_address: int
    virtual_size: int
    raw_offset: int
    raw_size: int


class Pe32:
    def __init__(self, image: bytearray) -> None:
        self.image = image
        self.pe_offset = struct.unpack_from("<I", image, 0x3C)[0]
        if image[self.pe_offset:self.pe_offset + 4] != b"PE\0\0":
            raise ValueError("invalid PE signature")
        self.file_header = self.pe_offset + 4
        self.optional = self.file_header + 20
        if struct.unpack_from("<H", image, self.optional)[0] != 0x10B:
            raise ValueError("expected PE32")
        self.machine = struct.unpack_from("<H", image, self.file_header)[0]
        self.section_count = struct.unpack_from("<H", image, self.file_header + 2)[0]
        self.optional_size = struct.unpack_from("<H", image, self.file_header + 16)[0]
        self.section_table = self.optional + self.optional_size
        self.file_alignment = struct.unpack_from("<I", image, self.optional + 0x24)[0]
        self.section_alignment = struct.unpack_from("<I", image, self.optional + 0x20)[0]
        self.size_of_image = struct.unpack_from("<I", image, self.optional + 0x38)[0]
        self.size_of_headers = struct.unpack_from("<I", image, self.optional + 0x3C)[0]
        self.sections: list[Section] = []
        self.section_header_offsets: list[int] = []
        for index in range(self.section_count):
            header = self.section_table + index * 40
            name = bytes(image[header:header + 8])
            virtual_size, virtual_address, raw_size, raw_offset = \
                struct.unpack_from("<4I", image, header + 8)
            self.sections.append(Section(name, virtual_address, virtual_size, raw_offset, raw_size))
            self.section_header_offsets.append(header)

    def section_named(self, name: bytes) -> tuple[Section, int]:
        for section, header in zip(self.sections, self.section_header_offsets):
            if section.name.rstrip(b"\0") == name:
                return section, header
        raise ValueError(f"section {name!r} not found")

    def rva_to_offset(self, rva: int) -> int:
        for section in self.sections:
            extent = max(section.virtual_size, section.raw_size)
            if section.virtual_address <= rva < section.virtual_address + extent:
                return section.raw_offset + rva - section.virtual_address
        if rva < self.size_of_headers:
            return rva
        raise ValueError(f"RVA 0x{rva:x} is outside the image")

    def c_string_at_rva(self, rva: int) -> bytes:
        offset = self.rva_to_offset(rva)
        end = self.image.index(0, offset)
        return bytes(self.image[offset:end])


def read_import_descriptors(pe: Pe32, rva: int) -> list[tuple[bytes, bytes]]:
    cursor = pe.rva_to_offset(rva)
    descriptors: list[tuple[bytes, bytes]] = []
    while True:
        descriptor = bytes(pe.image[cursor:cursor + 20])
        values = struct.unpack("<5I", descriptor)
        if not any(values):
            return descriptors
        descriptors.append((pe.c_string_at_rva(values[3]).lower(), descriptor))
        cursor += 20


def refuse_same_file(source: Path, output: Path) -> None:
    if output.exists() and source.resolve() == output.resolve():
        raise ValueError("output must not overwrite the input file")


def patch(source: Path, output: Path, redirect_api_sets: bool) -> None:
    refuse_same_file(source, output)
    original = source.read_bytes()
    pe_probe = Pe32(bytearray(original))
    names = [section.name.rstrip(b"\0") for section in pe_probe.sections]
    if NEW_SECTION_NAME.rstrip(b"\0") in names or pe_probe.size_of_image == IMAGE_SIZE_115_ARM_PATCHED:
        raise ValueError("input is already patched; use the original Minecraft.Windows.exe")
    digest = hashlib.sha256(original).hexdigest()
    if digest != EXPECTED_SHA256 or len(original) != EXPECTED_SIZE:
        raise ValueError(
            f"unsupported input SHA-256 {digest} ({len(original)} bytes); "
            f"expected {EXPECTED_SHA256} ({EXPECTED_SIZE} bytes)"
        )
    image = bytearray(original)
    pe = Pe32(image)
    if pe.machine != IMAGE_FILE_MACHINE_ARMNT:
        raise ValueError(f"machine 0x{pe.machine:x}, expected ARMNT 0x1c4")
    if (pe.file_alignment, pe.section_alignment) != (0x200, 0x1000):
        raise ValueError("unexpected file/section alignment")
    if struct.unpack_from("<H", image, pe.file_header + 18)[0] != 0x0122:
        raise ValueError("unexpected Characteristics (expected 0x0122)")
    if struct.unpack_from("<2H", image, pe.optional + 0x28) != (6, 2):
        raise ValueError("unexpected OS version (expected 6.2)")
    if struct.unpack_from("<2H", image, pe.optional + 0x30) != (6, 2):
        raise ValueError("unexpected subsystem version (expected 6.2)")
    checked_write(
        image, pe.optional + 0x46, struct.pack("<H", DLL_CHARACTERISTICS_ORIGINAL),
        struct.pack("<H", DLL_CHARACTERISTICS_PATCHED),
        "desktop DLL characteristics",
    )
    for old, new, label in DLL_RENAMES:
        replace_all(image, old, new, 1, label)

    import_rva, import_size = struct.unpack_from("<2I", image, pe.optional + 0x68)
    if (import_rva, import_size) != EXPECTED_IMPORT_DIRECTORY:
        raise ValueError(f"unexpected import directory 0x{import_rva:x}/0x{import_size:x}")
    descriptors = read_import_descriptors(pe, import_rva)
    if len(descriptors) != EXPECTED_DESCRIPTORS:
        raise ValueError(f"unexpected import table: {len(descriptors)} descriptors")
    present = {name for name, _ in descriptors}
    for name in WIN32CRAFT_REQUIRED_REDIRECTS:
        if name not in present:
            raise ValueError(f"required import {name!r} not found")
    redirects = set(WIN32CRAFT_REQUIRED_REDIRECTS)
    if redirect_api_sets:
        missing = WIN32CRAFT_OPTIONAL_API_SETS - present
        if missing:
            raise ValueError(f"api sets not imported: {sorted(missing)}")
        redirects |= WIN32CRAFT_OPTIONAL_API_SETS

    last = pe.sections[-1]
    new_raw_offset = align(len(image), pe.file_alignment)
    new_rva = align(last.virtual_address + max(last.virtual_size, last.raw_size), pe.section_alignment)
    if new_raw_offset != NEW_SECTION_RAW_OFFSET or new_rva != NEW_SECTION_RVA:
        raise ValueError(
            f"new section would be at RVA 0x{new_rva:x} / file 0x{new_raw_offset:x}; "
            f"expected 0x{NEW_SECTION_RVA:x} / 0x{NEW_SECTION_RAW_OFFSET:x}"
        )
    new_descriptor_count = len(descriptors) + 2
    section = bytearray(new_descriptor_count * 20)

    def append(data: bytes, alignment: int = 1) -> int:
        section.extend(b"\0" * ((-len(section)) % alignment))
        offset = len(section)
        section.extend(data)
        return offset

    dll_name_offset = append(b"win32craft.dll\0")
    hint_offset = append(b"\0\0Win32Bootstrap\0", 2)
    ilt_offset = append(struct.pack("<2I", new_rva + hint_offset, 0), 4)
    bootstrap_iat_offset = append(struct.pack("<2I", new_rva + hint_offset, 0), 4)

    relocated: list[bytes] = []
    for dll_name, descriptor in descriptors:
        values = list(struct.unpack("<5I", descriptor))
        if dll_name in redirects:
            values[3] = new_rva + dll_name_offset
            print(f"redirect {dll_name.decode('ascii')} -> win32craft.dll")
        relocated.append(struct.pack("<5I", *values))
    relocated.append(struct.pack(
        "<5I", new_rva + ilt_offset, 0, 0,
        new_rva + dll_name_offset, new_rva + bootstrap_iat_offset,
    ))
    relocated.append(b"\0" * 20)
    section[:new_descriptor_count * 20] = b"".join(relocated)

    virtual_size = len(section)
    raw_size = align(virtual_size, pe.file_alignment)
    section.extend(b"\0" * (raw_size - virtual_size))
    image.extend(b"\0" * (new_raw_offset - len(image)))
    image.extend(section)

    new_header = pe.section_table + pe.section_count * 40
    if new_header + 40 > pe.size_of_headers:
        raise ValueError("no room for an additional section header")
    checked_write(
        image, new_header, b"\0" * 40,
        struct.pack(
            "<8s6I2HI", NEW_SECTION_NAME, virtual_size, new_rva, raw_size,
            new_raw_offset, 0, 0, 0, 0, NEW_SECTION_FLAGS,
        ),
        "new .d3imp section header",
    )
    checked_write(
        image, pe.file_header + 2, struct.pack("<H", pe.section_count),
        struct.pack("<H", pe.section_count + 1), "section count",
    )
    old_initialized = struct.unpack_from("<I", image, pe.optional + 8)[0]
    checked_write(
        image, pe.optional + 8, struct.pack("<I", old_initialized),
        struct.pack("<I", old_initialized + raw_size), "initialized data size",
    )
    new_image_size = align(new_rva + virtual_size, pe.section_alignment)
    if new_image_size != IMAGE_SIZE_115_ARM_PATCHED:
        raise ValueError(
            f"SizeOfImage would be 0x{new_image_size:x}, the host expects "
            f"0x{IMAGE_SIZE_115_ARM_PATCHED:x}"
        )
    checked_write(
        image, pe.optional + 0x38, struct.pack("<I", pe.size_of_image),
        struct.pack("<I", new_image_size), "image size",
    )
    checked_write(
        image, pe.optional + 0x68, struct.pack("<2I", import_rva, import_size),
        struct.pack("<2I", new_rva, new_descriptor_count * 20),
        "relocated import directory",
    )

    bootstrap_cell_rva = new_rva + bootstrap_iat_offset
    text, text_header = pe.section_named(b".text")
    if text.virtual_size != TEXT_SECTION_OLD_VIRTUAL_SIZE:
        raise ValueError(f".text VirtualSize 0x{text.virtual_size:x} unexpected")
    if pe.rva_to_offset(TRAMPOLINE_RVA) != TRAMPOLINE_FILE_OFFSET or \
            pe.rva_to_offset(CALL_SITE_RVA) != CALL_SITE_FILE_OFFSET:
        raise ValueError("call site / trampoline RVA -> file offset mismatch")
    if decode_thumb2_bl(CALL_SITE_ORIGINAL, CALL_SITE_RVA) != INVOKE_MAIN_RVA:
        raise ValueError("original call site does not target invoke_main")
    trampoline = build_trampoline(TRAMPOLINE_RVA, bootstrap_cell_rva)
    call_site_new = encode_thumb2_bl(CALL_SITE_RVA, TRAMPOLINE_RVA)
    checked_write(
        image, TRAMPOLINE_FILE_OFFSET, b"\0" * len(trampoline), trampoline,
        "Win32Bootstrap trampoline",
    )
    checked_write(
        image, CALL_SITE_FILE_OFFSET, CALL_SITE_ORIGINAL, call_site_new,
        "invoke_main bootstrap call",
    )
    # Keyboard-hide lambda: a null TextBox at object+0x2C is still dereferenced.
    # Extend each CBZ so the put_Text / Focus sequence is skipped.
    for rva, old, new in (
        (0x005169F8, 0x73, 0xE3), (0x00516A3A, 0x73, 0xF3), (0x00516A80, 0x73, 0xC3),
        (0x0007A9BE, 0x6B, 0xF3), (0x0007AC78, 0x6B, 0xF3),
        (0x0007ACE4, 0x6B, 0xEB), (0x0007AD4C, 0x6B, 0xF3),
    ):
        checked_write(image, rva - 0xC00, bytes((old, 0xB1)), bytes((new, 0xB1)),
                      f"null XAML receiver skip at {rva:#x}")
    checked_write(
        image, text_header + 8, struct.pack("<I", text.virtual_size),
        struct.pack("<I", TEXT_SECTION_NEW_VIRTUAL_SIZE),
        ".text virtual size",
    )
    verify_patched_exe(image, redirect_api_sets, bootstrap_cell_rva)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(image)
    print(f"wrote {output} ({len(image)} bytes)")
    print(f"SHA-256 {hashlib.sha256(image).hexdigest()}")


def verify_patched_exe(image: bytearray, redirect_api_sets: bool, cell_rva: int) -> None:
    pe = Pe32(image)
    if struct.unpack_from("<H", image, pe.optional + 0x46)[0] != DLL_CHARACTERISTICS_PATCHED:
        raise ValueError("verify: DllCharacteristics")
    if pe.size_of_image != IMAGE_SIZE_115_ARM_PATCHED:
        raise ValueError("verify: SizeOfImage")
    import_rva, import_size = struct.unpack_from("<2I", image, pe.optional + 0x68)
    descriptors = read_import_descriptors(pe, import_rva)
    if len(descriptors) != EXPECTED_DESCRIPTORS + 1 or import_size != (EXPECTED_DESCRIPTORS + 2) * 20:
        raise ValueError("verify: import directory size")
    names = [name for name, _ in descriptors]
    expected_win32craft = 1 + len(WIN32CRAFT_REQUIRED_REDIRECTS) + (
        len(WIN32CRAFT_OPTIONAL_API_SETS) if redirect_api_sets else 0
    )
    if names[-1] != b"win32craft.dll" or names.count(b"win32craft.dll") != expected_win32craft:
        raise ValueError(f"verify: win32craft.dll count {names.count(b'win32craft.dll')} != {expected_win32craft}")
    ilt, _, _, _, iat = struct.unpack("<5I", descriptors[-1][1])
    if iat != cell_rva:
        raise ValueError("verify: bootstrap IAT")
    hint_rva = struct.unpack_from("<I", image, pe.rva_to_offset(ilt))[0]
    if pe.c_string_at_rva(hint_rva + 2) != b"Win32Bootstrap":
        raise ValueError("verify: Win32Bootstrap name")
    target = decode_thumb2_bl(bytes(image[CALL_SITE_FILE_OFFSET:CALL_SITE_FILE_OFFSET + 4]), CALL_SITE_RVA)
    if target != TRAMPOLINE_RVA:
        raise ValueError("verify: call site target")
    text, _ = pe.section_named(b".text")
    if not (text.virtual_address <= TRAMPOLINE_RVA < text.virtual_address + text.virtual_size):
        raise ValueError("verify: trampoline outside .text")
    print("self-check: import table, trampoline and call site are consistent")


def patch_fmod(source: Path, output: Path) -> None:
    refuse_same_file(source, output)
    original = source.read_bytes()
    digest = hashlib.sha256(original).hexdigest()
    if digest != EXPECTED_FMOD_SHA256 or len(original) != EXPECTED_FMOD_SIZE:
        raise ValueError(
            f"unsupported fmod input SHA-256 {digest} ({len(original)} bytes); "
            f"expected {EXPECTED_FMOD_SHA256} ({EXPECTED_FMOD_SIZE} bytes)"
        )
    image = bytearray(original)
    pe = Pe32(image)
    if pe.machine != IMAGE_FILE_MACHINE_ARMNT:
        raise ValueError(f"machine 0x{pe.machine:x}, expected ARMNT 0x1c4")
    checked_write(
        image, pe.optional + 0x46, struct.pack("<H", FMOD_DLL_CHARACTERISTICS_ORIGINAL),
        struct.pack("<H", FMOD_DLL_CHARACTERISTICS_PATCHED),
        "fmod desktop DLL characteristics",
    )
    replace_all(image, b"VCRUNTIME140_APP.dll", b"VCRUNTIME140.dll", 1, "fmod desktop VCRUNTIME")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(image)
    print(f"wrote {output} ({len(image)} bytes)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_EXE)
    parser.add_argument("--output", type=Path, default=Path(
        r"C:\Users\Max\Documents\!TMP\Minecraft_1.1.5.0_ARM32_Win32Craft\Win32Craft.1.1.5-arm32.exe"
    ))
    parser.add_argument("--no-api-set-redirect", action="store_true")
    parser.add_argument("--fmod-dll", type=Path, default=None)
    parser.add_argument("--fmod-out", type=Path, default=None)
    args = parser.parse_args()
    if args.fmod_dll or args.fmod_out:
        if not args.fmod_dll or not args.fmod_out:
            parser.error("--fmod-dll and --fmod-out are both required")
        patch_fmod(args.fmod_dll, args.fmod_out)
        return
    patch(args.source, args.output, redirect_api_sets=not args.no_api_set_redirect)


if __name__ == "__main__":
    main()
