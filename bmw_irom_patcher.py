"""BMW iROM unlock/OBD patch logic (from BMW IROM PATCHER v2.2 by Jtootie).

Patches full iROM flash images so DME protection/OBD blocks are bypassed in the
binary before flashing. This is not a live UDS 0x27 seed/key algorithm.

USE AT YOUR OWN RISK. Incorrect patching or flashing can permanently damage
your ECU. Always keep a backup of the original BIN.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Tuple

GEN1_IROM = "Gen1 iRom"
GEN2_IROM = "Gen2 iRom"


@dataclass(frozen=True)
class IromPatchInfo:
    name: str
    unlock_offset: int
    unlock_patch: bytes
    unlock_check: bytes
    unlock_applied: bytes
    obd_find: bytes
    obd_patch: bytes


PATCH_PROFILES = {
    GEN1_IROM: IromPatchInfo(
        name=GEN1_IROM,
        unlock_offset=0x40260,
        unlock_patch=b"\x39\x7E\xB6\x88",
        unlock_check=b"\x00\x00\x00\x00",
        unlock_applied=b"\x39\x7E\xB6\x88",
        obd_find=b"\x80\x2A\x03\xE2\x07",
        obd_patch=b"\x80\x48\x03\x44\x00",
    ),
    GEN2_IROM: IromPatchInfo(
        name=GEN2_IROM,
        unlock_offset=0x5F7DC,
        unlock_patch=b"\x38\xD1\xBF\xDC",
        unlock_check=b"\x00\x00\x00\x00",
        unlock_applied=b"\x38\xD1\xBF\xDC",
        obd_find=b"\x91\x10\x00\x26\xF6\x27",
        obd_patch=b"\x91\x10\x00\x26\x82\x02",
    ),
}


def detect_irom(data: bytes) -> Optional[str]:
    """Return Gen1/Gen2 iROM profile name if the image matches a known signature."""
    if b"\x80\x2A\x03\xE2\x07" in data or b"\x80\x48\x03\x44\x00" in data:
        return GEN1_IROM
    if b"\x91\x10\x00\x26\xF6\x27" in data or b"\x91\x10\x00\x26\x82\x02" in data:
        return GEN2_IROM
    return None


def describe_irom(data: bytes) -> dict:
    """Extract metadata from a detected iROM image."""
    info = {"generation": detect_irom(data)}
    if len(data) >= 0x164 + 10:
        info["firmware_version"] = data[0x164 : 0x164 + 10].decode("utf-8", errors="replace").strip("\x00")
    if len(data) >= 0x80145 + 7:
        info["prg"] = " ".join(f"{b:02X}" for b in data[0x80145 : 0x80145 + 7])

    generation = info.get("generation")
    if generation == GEN1_IROM:
        if len(data) >= 0x7BFE58 + 3:
            info["engine"] = data[0x7BFE58 : 0x7BFE58 + 3].decode("utf-8", errors="replace")
        if len(data) >= 0x7BFE68 + 3:
            info["chassis"] = data[0x7BFE68 : 0x7BFE68 + 3].decode("utf-8", errors="replace")
    elif generation == GEN2_IROM:
        if len(data) >= 0x7FFE59 + 3:
            candidate = data[0x7FFE59 : 0x7FFE59 + 3].decode("utf-8", errors="replace")
            if candidate in ("B46", "B48"):
                info["engine"] = candidate
                if len(data) >= 0x7FFE62 + 3:
                    info["chassis"] = data[0x7FFE62 : 0x7FFE62 + 3].decode("utf-8", errors="replace")
            elif len(data) >= 0x7FFE5B + 3:
                candidate = data[0x7FFE5B : 0x7FFE5B + 3].decode("utf-8", errors="replace")
                if candidate in ("B58", "S58"):
                    info["engine"] = candidate
                    if len(data) >= 0x7FFE64 + 3:
                        info["chassis"] = data[0x7FFE64 : 0x7FFE64 + 3].decode("utf-8", errors="replace")
                elif candidate == "S63" and len(data) >= 0x7FFE61 + 4:
                    info["chassis"] = data[0x7FFE61 : 0x7FFE61 + 4].decode("utf-8", errors="replace")
    return info


def patch_irom(data: bytes) -> Tuple[bytes, List[str]]:
    """Apply unlock + OBD patches to an iROM image. Returns (patched_data, log_lines)."""
    generation = detect_irom(data)
    if not generation:
        return data, ["No supported iROM signature found — file left unchanged"]

    profile = PATCH_PROFILES[generation]
    patched = bytearray(data)
    logs: List[str] = [f"Detected {generation}"]

    offset = profile.unlock_offset
    current = bytes(patched[offset : offset + 4])
    if current == profile.unlock_patch:
        logs.append(f"Unlock patch already applied at 0x{offset:X}")
    elif current != profile.unlock_check:
        logs.append(f"Unexpected bytes at unlock offset 0x{offset:X}: {current.hex()}")
        return data, logs + ["Unlock patch skipped"]
    else:
        patched[offset : offset + 4] = profile.unlock_patch
        logs.append(f"Applied unlock patch at 0x{offset:X}")

    obd_offset = patched.find(profile.obd_find)
    if obd_offset == -1:
        if patched.find(profile.obd_patch) != -1:
            logs.append("OBD patch already applied")
        else:
            logs.append("OBD patch sequence not found")
    else:
        end = obd_offset + len(profile.obd_patch)
        patched[obd_offset:end] = profile.obd_patch
        logs.append(f"Applied OBD patch at 0x{obd_offset:X}")

    meta = describe_irom(patched)
    if meta.get("firmware_version"):
        logs.append(f"Firmware: {meta['firmware_version']}")
    if meta.get("engine"):
        logs.append(f"Engine: {meta['engine']}")
    if meta.get("chassis"):
        logs.append(f"Chassis: {meta['chassis']}")

    return bytes(patched), logs


def patch_irom_file(input_path: str, output_path: str) -> Tuple[bool, List[str]]:
    """Read a BIN, apply iROM patches, and write the result. Returns (changed, log_lines)."""
    with open(input_path, "rb") as f:
        data = f.read()
    if not data:
        return False, ["Input file is empty"]

    patched, logs = patch_irom(data)
    with open(output_path, "wb") as f:
        f.write(patched)
    return patched != data, logs
