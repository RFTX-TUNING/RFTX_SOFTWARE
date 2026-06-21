"""BMW MEVD17.2 Wave1 calibration-section patch logic for partial map flashing.

Patches the SWFK calibration region so a Wave1 DME accepts custom tune maps over OBD.
This is an offline binary patch applied before partial cal flash — not live UDS unlock.

USE AT YOUR OWN RISK. Incorrect patching or flashing can permanently damage your ECU.
Always keep a backup of the original calibration read.
"""

from __future__ import annotations

import binascii
import os
import struct
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

# MEVD17.2 flash layout (matches RFTX_FLASHER ECU_MEMORY_MAPS)
MEVD17_FLASH_START = 0x800000
MEVD17_CAL_START = 0x810000
MEVD17_CAL_SIZE = 0x80000

DEADBEEF_MARKER = 0xDEADBEEF

# MG Flasher Gen1 SPC low-security BTLD versions (Wave1 OBD path)
GEN1_WAVE1_BTLD_VERSIONS = frozenset(
    {
        "000.001.030",
        "000.001.032",
    }
)
GEN1_WAVE2_BTLD_VERSIONS = frozenset(
    {
        "000.010.034",
    }
)

# Boot control thresholds for Wave3 (Gen1 SPC)
GEN1_WAVE3_BOOT_CONTROL_MIN = (3, 0, 81)  # 03.00.81


@dataclass(frozen=True)
class SignaturePatch:
    """Find/replace patch rule within cal data."""

    find: bytes
    replace: bytes
    description: str = ""


@dataclass(frozen=True)
class EcuProfile:
    """Known ECU profile keyed by SVK identifiers."""

    name: str
    swfk_id: str
    swfk_version: str
    swfl_id: str = ""
    swfl_version: str = ""
    btld_version: str = ""
    wave: str = "Wave1"
    cal_size: int = MEVD17_CAL_SIZE


@dataclass
class CalPatchProfile:
    """Patch profile for a specific SWFK calibration container."""

    ecu: EcuProfile
    signature_patches: List[SignaturePatch] = field(default_factory=list)
    fixed_patches: Dict[int, bytes] = field(default_factory=dict)
    checksum_block_marker: int = DEADBEEF_MARKER
    preserve_cvn: bool = True


# Pre-registered profile from user ECU (SWFK 0000437F-030.005.011)
SWFK_437F_PROFILE = EcuProfile(
    name="MEVD17.2 Gen1 SPC N55 (SWFK 437F)",
    swfk_id="0000437F",
    swfk_version="030.005.011",
    swfl_id="00003076",
    swfl_version="030.005.009",
    btld_version="000.001.030",
    wave="Wave1",
)

# Patch rules are populated from cal_refs/ diff or manual entry.
# Placeholder: empty signature list until stock vs patched reference is available.
CAL_PATCH_PROFILES: List[CalPatchProfile] = [
    CalPatchProfile(
        ecu=SWFK_437F_PROFILE,
        signature_patches=[],
    ),
]


def normalize_svk_token(value: Optional[str]) -> str:
    """Normalize SVK token like '0000437F-030.005.011' to comparable parts."""
    if not value:
        return ""
    return value.strip().upper().replace(" ", "")


def split_svk_token(value: str) -> Tuple[str, str]:
    """Split '0000437F-030.005.011' into (id, version)."""
    normalized = normalize_svk_token(value)
    if "-" in normalized:
        ident, version = normalized.split("-", 1)
        return ident, version
    return normalized, ""


def classify_mevd_security(
    svk_info: Optional[Dict[str, str]] = None,
    boot_control: Optional[str] = None,
    manufacturing_date: Optional[str] = None,
) -> str:
    """Classify MEVD17 security wave from SVK and boot metadata.

    Returns 'Wave1', 'Wave2', or 'Wave3'.
    """
    svk_info = svk_info or {}
    btld = normalize_svk_token(svk_info.get("bootloader", ""))
    _, btld_version = split_svk_token(btld) if btld else ("", "")

    if btld_version in GEN1_WAVE1_BTLD_VERSIONS:
        wave = "Wave1"
    elif btld_version in GEN1_WAVE2_BTLD_VERSIONS:
        wave = "Wave2"
    else:
        wave = "Wave2"

    if boot_control:
        parts = tuple(int(p) for p in boot_control.strip().split(".") if p.isdigit())
        if len(parts) >= 3 and parts >= GEN1_WAVE3_BOOT_CONTROL_MIN:
            return "Wave3"

    if manufacturing_date:
        lowered = manufacturing_date.lower()
        for year in ("2020", "2021", "2022", "2023", "2024", "2025", "2026"):
            if year in lowered:
                month_names_after_july = (
                    "august",
                    "september",
                    "october",
                    "november",
                    "december",
                )
                if any(m in lowered for m in month_names_after_july) or year > "2020":
                    return "Wave3"

    return wave


def _profile_matches_svk(profile: CalPatchProfile, svk_info: Dict[str, str]) -> int:
    """Return match score (0-100) for profile vs SVK info."""
    score = 0
    swfk = normalize_svk_token(svk_info.get("swfk_version") or svk_info.get("swfk", ""))
    swfl = normalize_svk_token(svk_info.get("swfl_version") or svk_info.get("swfl", ""))
    btld = normalize_svk_token(svk_info.get("bootloader", ""))

    swfk_id, swfk_ver = split_svk_token(swfk) if swfk else ("", "")
    swfl_id, swfl_ver = split_svk_token(swfl) if swfl else ("", "")
    _, btld_ver = split_svk_token(btld) if btld else ("", "")

    if swfk_id and swfk_id == profile.ecu.swfk_id:
        score += 50
        if swfk_ver == profile.ecu.swfk_version:
            score += 40
    if profile.ecu.swfl_id and swfl_id == profile.ecu.swfl_id:
        score += 5
        if swfl_ver == profile.ecu.swfl_version:
            score += 3
    if profile.ecu.btld_version and btld_ver == profile.ecu.btld_version:
        score += 2
    return score


def detect_mevd_cal(
    data: bytes,
    svk_info: Optional[Dict[str, str]] = None,
) -> Optional[CalPatchProfile]:
    """Return the best matching CalPatchProfile for cal data and optional SVK info."""
    svk_info = svk_info or {}
    best: Optional[CalPatchProfile] = None
    best_score = 0
    for profile in CAL_PATCH_PROFILES:
        score = _profile_matches_svk(profile, svk_info)
        if score > best_score:
            best_score = score
            best = profile

    if best and best_score >= 50:
        return best

    # Size-based fallback when a cal binary is provided but SVK is incomplete.
    if data and len(data) in (MEVD17_CAL_SIZE, MEVD17_CAL_SIZE + 0x1000):
        for profile in CAL_PATCH_PROFILES:
            if not profile.signature_patches and not profile.fixed_patches:
                continue
            if profile.ecu.swfk_id == SWFK_437F_PROFILE.swfk_id:
                return profile

    return best if best_score >= 40 else None


def extract_cal_from_full_flash(data: bytes) -> bytes:
    """Extract cal sector from a full flash image (base 0x800000)."""
    offset = MEVD17_CAL_START - MEVD17_FLASH_START
    if len(data) >= offset + MEVD17_CAL_SIZE:
        return data[offset : offset + MEVD17_CAL_SIZE]
    if len(data) == MEVD17_CAL_SIZE:
        return data
    raise ValueError(
        f"Expected full flash (>={offset + MEVD17_CAL_SIZE} bytes) or "
        f"cal-only ({MEVD17_CAL_SIZE} bytes), got {len(data)}"
    )


def embed_cal_in_full_flash(full_data: bytes, cal_data: bytes) -> bytes:
    """Replace cal sector in a full flash image."""
    offset = MEVD17_CAL_START - MEVD17_FLASH_START
    patched = bytearray(full_data)
    if len(patched) < offset + len(cal_data):
        raise ValueError("Full flash image too small for cal sector")
    patched[offset : offset + len(cal_data)] = cal_data
    return bytes(patched)


def apply_signature_patches(data: bytearray, patches: List[SignaturePatch]) -> List[str]:
    logs: List[str] = []
    for rule in patches:
        offset = data.find(rule.find)
        if offset == -1:
            if data.find(rule.replace) != -1:
                logs.append(f"Patch already applied: {rule.description or rule.find.hex()}")
            else:
                logs.append(f"Signature not found: {rule.description or rule.find.hex()}")
            continue
        end = offset + len(rule.replace)
        data[offset:end] = rule.replace
        logs.append(
            f"Applied patch at 0x{offset:X}: {rule.description or rule.find.hex() + ' -> ' + rule.replace.hex()}"
        )
    return logs


def apply_fixed_patches(data: bytearray, fixed: Dict[int, bytes]) -> List[str]:
    logs: List[str] = []
    for offset, patch_bytes in sorted(fixed.items()):
        if offset + len(patch_bytes) > len(data):
            logs.append(f"Fixed patch at 0x{offset:X} out of range — skipped")
            continue
        current = bytes(data[offset : offset + len(patch_bytes)])
        if current == patch_bytes:
            logs.append(f"Fixed patch already applied at 0x{offset:X}")
            continue
        data[offset : offset + len(patch_bytes)] = patch_bytes
        logs.append(f"Applied fixed patch at 0x{offset:X} ({len(patch_bytes)} bytes)")
    return logs


def _add8(data: bytes) -> int:
    return sum(data) & 0xFF


def _add16(data: bytes) -> int:
    total = 0
    for i in range(0, len(data) - 1, 2):
        total = (total + struct.unpack(">H", data[i : i + 2])[0]) & 0xFFFF
    if len(data) % 2:
        total = (total + data[-1]) & 0xFFFF
    return total


def _crc32(data: bytes) -> int:
    return binascii.crc32(data) & 0xFFFFFFFF


def _find_checksum_blocks(data: bytes, marker: int = DEADBEEF_MARKER) -> List[int]:
    """Find DEADBEEF-aligned Bosch checksum block headers in cal data."""
    marker_bytes = struct.pack(">I", marker)
    offsets: List[int] = []
    start = 0
    while True:
        idx = data.find(marker_bytes, start)
        if idx == -1:
            break
        offsets.append(idx)
        start = idx + 4
    return offsets


def update_checksums(data: bytes, profile: CalPatchProfile) -> Tuple[bytes, List[str]]:
    """Recalculate checksum fields for Bosch cal blocks marked with DEADBEEF.

    Block layout (typical MEVD17 cal container):
      +0x00: DEADBEEF marker
      +0x04: block length (u32 BE)
      +0x08: checksum type / flags
      +0x0C: checksum value (u32 BE) — updated here for CRC32 blocks
      +0x10: payload start
    """
    patched = bytearray(data)
    logs: List[str] = []
    blocks = _find_checksum_blocks(patched, profile.checksum_block_marker)

    if not blocks:
        logs.append("No DEADBEEF checksum blocks found — checksum pass skipped")
        return bytes(patched), logs

    for block_off in blocks:
        if block_off + 0x14 > len(patched):
            continue
        block_len = struct.unpack(">I", patched[block_off + 4 : block_off + 8])[0]
        if block_len < 0x10 or block_off + block_len > len(patched):
            logs.append(f"Invalid block length at 0x{block_off:X} — skipped")
            continue

        payload_start = block_off + 0x10
        payload_end = block_off + block_len
        payload = bytes(patched[payload_start:payload_end])

        chk_type = patched[block_off + 8]
        if chk_type in (0x01, 0x02, 0x03):
            if chk_type == 0x01:
                value = _add8(payload)
            elif chk_type == 0x02:
                value = _add16(payload)
            else:
                value = _crc32(payload)
            struct.pack_into(">I", patched, block_off + 0x0C, value)
            logs.append(
                f"Updated checksum at 0x{block_off + 0xC:X} "
                f"(type={chk_type}, value=0x{value:X})"
            )

    return bytes(patched), logs


def patch_cal(
    data: bytes,
    profile: CalPatchProfile,
    *,
    is_full_flash: bool = False,
) -> Tuple[bytes, List[str]]:
    """Apply cal unlock patches and refresh checksums. Returns (patched_data, log_lines)."""
    logs: List[str] = [f"Profile: {profile.ecu.name}"]

    if is_full_flash or len(data) > MEVD17_CAL_SIZE:
        cal_data = bytearray(extract_cal_from_full_flash(data))
        full_flash = True
    else:
        cal_data = bytearray(data)
        full_flash = False

    if not profile.signature_patches and not profile.fixed_patches:
        logs.append(
            "No patch rules configured for this SWFK — add cal_refs/stock.bin + "
            "cal_refs/patched.bin or update CAL_PATCH_PROFILES manually"
        )
        return data, logs

    logs.extend(apply_signature_patches(cal_data, profile.signature_patches))
    logs.extend(apply_fixed_patches(cal_data, profile.fixed_patches))

    cal_data, chk_logs = update_checksums(bytes(cal_data), profile)
    logs.extend(chk_logs)

    if full_flash:
        return embed_cal_in_full_flash(data, cal_data), logs
    return cal_data, logs


def derive_patch_from_diff(
    stock: bytes,
    patched: bytes,
    *,
    min_run: int = 4,
    max_rules: int = 32,
) -> List[SignaturePatch]:
    """Derive signature patch rules by diffing stock vs patched cal binaries."""
    stock_cal = extract_cal_from_full_flash(stock) if len(stock) > MEVD17_CAL_SIZE else stock
    patched_cal = (
        extract_cal_from_full_flash(patched) if len(patched) > MEVD17_CAL_SIZE else patched
    )
    if len(stock_cal) != len(patched_cal):
        raise ValueError("Stock and patched cal images must be the same size")

    rules: List[SignaturePatch] = []
    i = 0
    while i < len(stock_cal) and len(rules) < max_rules:
        if stock_cal[i] == patched_cal[i]:
            i += 1
            continue
        start = i
        while i < len(stock_cal) and stock_cal[i] != patched_cal[i]:
            i += 1
        end = i
        if end - start < min_run:
            continue
        rules.append(
            SignaturePatch(
                find=stock_cal[start:end],
                replace=patched_cal[start:end],
                description=f"diff@0x{start:X} len={end - start}",
            )
        )
    return rules


def load_patch_rules_from_refs(refs_dir: str, profile: CalPatchProfile) -> Tuple[CalPatchProfile, List[str]]:
    """Load stock + patched cal refs and derive patch rules into profile copy."""
    logs: List[str] = []
    stock_path = os.path.join(refs_dir, "stock.bin")
    patched_path = os.path.join(refs_dir, "patched.bin")
    if not os.path.isfile(stock_path) or not os.path.isfile(patched_path):
        logs.append(f"Missing {stock_path} or {patched_path}")
        return profile, logs

    with open(stock_path, "rb") as f:
        stock = f.read()
    with open(patched_path, "rb") as f:
        patched = f.read()

    rules = derive_patch_from_diff(stock, patched)
    logs.append(f"Derived {len(rules)} patch rule(s) from cal_refs diff")
    updated = CalPatchProfile(
        ecu=profile.ecu,
        signature_patches=rules,
        fixed_patches=dict(profile.fixed_patches),
        checksum_block_marker=profile.checksum_block_marker,
        preserve_cvn=profile.preserve_cvn,
    )
    return updated, logs


def try_load_cal_refs(base_dir: str) -> None:
    """Populate CAL_PATCH_PROFILES from cal_refs/ if stock+patched files exist."""
    refs_dir = os.path.join(base_dir, "cal_refs")
    if not os.path.isdir(refs_dir):
        return
    for idx, profile in enumerate(CAL_PATCH_PROFILES):
        updated, _ = load_patch_rules_from_refs(refs_dir, profile)
        if updated.signature_patches:
            CAL_PATCH_PROFILES[idx] = updated


def patch_cal_file(
    input_path: str,
    output_path: str,
    svk_info: Optional[Dict[str, str]] = None,
) -> Tuple[bool, List[str]]:
    """Read cal/full flash, patch, and write result."""
    with open(input_path, "rb") as f:
        data = f.read()
    if not data:
        return False, ["Input file is empty"]

    profile = detect_mevd_cal(data, svk_info)
    if not profile:
        return False, ["No matching MEVD17 cal profile for this file/SVK"]

    patched, logs = patch_cal(data, profile, is_full_flash=len(data) > MEVD17_CAL_SIZE)
    with open(output_path, "wb") as f:
        f.write(patched)
    return patched != data, logs


def mevd17_security_key(seed: int, access_level: int = 0x01) -> int:
    """Bosch MEVD17 TriCore UDS security-access key from seed."""
    key = seed & 0xFFFFFFFF
    for _ in range(35):
        if key & 0x80000000:
            key = ((key << 1) ^ 0x4C11DB7) & 0xFFFFFFFF
        else:
            key = (key << 1) & 0xFFFFFFFF

    level_xor = {
        0x01: 0xC541A8F5,
        0x03: 0xA8F5C541,
        0x05: 0xF5C541A8,
        0x11: 0x41A8F5C5,
    }
    key ^= level_xor.get(access_level, 0xC541A8F5)
    return key & 0xFFFFFFFF


# Auto-load patch rules from cal_refs/ when module is imported from project root.
try_load_cal_refs(os.path.dirname(os.path.abspath(__file__)))
