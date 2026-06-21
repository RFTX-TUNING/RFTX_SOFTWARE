"""RFTX BMW ECU Flasher — RFTX-TUNING (source code and original programming).

Credits:
  - ENET Mod by Chavezsd92
  - iROM unlock/OBD patch logic based on BMW IROM PATCHER by Jtootie

USE AT YOUR OWN RISK. ECU flashing and patching can permanently damage your vehicle.
"""

"""RFTX BMW ECU Flasher — RFTX-TUNING (source code and original programming).

Credits:
  - ENET Mod by Chavezsd92
  - iROM unlock/OBD patch logic based on BMW IROM PATCHER by Jtootie

USE AT YOUR OWN RISK. ECU flashing and patching can permanently damage your vehicle.
"""

import os
import sys
import time
import threading
import logging
import struct
import binascii
import re
import datetime
import hashlib
from typing import List, Dict, Optional, Tuple, Union, Callable
import json
from typing import List, Dict, Optional, Callable, Any
# For K+DCAN communication
import serial
import serial.tools.list_ports
import socket

# GUI imports
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                            QHBoxLayout, QPushButton, QLabel, QProgressBar, 
                            QComboBox, QMessageBox, QFileDialog, QFrame,
                            QSplashScreen, QListWidget, QListWidgetItem, 
                            QTextEdit, QGroupBox, QGridLayout, QSpacerItem,
                            QSizePolicy, QTabWidget, QCheckBox, QDialog)
from PyQt5.QtGui import QFont, QPixmap, QIcon, QColor, QPalette, QTextCursor
from PyQt5.QtCore import Qt, QTimer, pyqtSignal, QThread, QSize

# Import our tune matcher
from tune_matcher import TuneMatcher
from bmw_irom_patcher import detect_irom, describe_irom, patch_irom
from bmw_mevd_cal_patcher import (
    MEVD17_CAL_SIZE,
    MEVD17_CAL_START,
    GEN1_WAVE1_BTLD_VERSIONS,
    GEN1_WAVE2_BTLD_VERSIONS,
    classify_mevd_security,
    detect_mevd_cal,
    extract_cal_from_full_flash,
    patch_cal,
    mevd17_security_key,
    split_svk_token,
)
# Safe path for log file
log_file_path = os.path.join(
    os.path.dirname(sys.executable if getattr(sys, 'frozen', False) else __file__),
    'rftx_flasher.log'
)

# Set up logging
logging.basicConfig(level=logging.INFO, 
                    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
                    filename=log_file_path)

logger = logging.getLogger('RFTX')

# Add console handler for debugging
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.INFO)
formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
console_handler.setFormatter(formatter)
logger.addHandler(console_handler)

# BMW ECU communication constants
# CAN IDs
CAN_ID_REQUEST = 0x6F1  # Diagnostic request ID
CAN_ID_RESPONSE = 0x6F9  # Diagnostic response ID

# ENET / HSFZ (High-Speed-Fahrzeug-Zugang) constants
HSFZ_PORT = 6801          # TCP diagnostic port (ZGW/FEM gateway)
HSFZ_UDP_PORT = 6811      # UDP discovery / vehicle identification port
HSFZ_CONTROL_DIAGNOSTIC = 0x0001
HSFZ_CONTROL_ACK = 0x0002
HSFZ_CONTROL_IDENT = 0x0011  # Vehicle identification (discovery)
HSFZ_CONTROL_ALIVE_CHECK = 0x0012
HSFZ_SOURCE_TESTER = 0xF4
HSFZ_DEFAULT_HOST = "169.254.5.77"
HSFZ_LINK_LOCAL_PREFIX = "169.254"

# DoIP (Diagnostics over IP) constants
DOIP_UDP_PORT = 13400     # UDP discovery / vehicle identification
DOIP_TCP_PORT = 13400     # TCP diagnostic data (ISO 13400-2 standard)

# Common BMW ECU target addresses for HSFZ routing to CAN-bus ECUs
HSFZ_ECU_TARGETS = {
    "DME (Engine)": 0x12,
    "ZGW (Gateway)": 0x10,
    "FEM": 0x40,
    "ICM": 0x30,
    "EGS (Transmission)": 0x18,
    "DSC": 0x29,
}
FLASHABLE_HSFZ_TARGETS = {HSFZ_ECU_TARGETS["DME (Engine)"]}

# Protocol service IDs
# KWP2000 service IDs
KWP_START_DIAGNOSTIC_SESSION = 0x10
KWP_ECU_RESET = 0x11
KWP_CLEAR_DIAGNOSTIC_INFORMATION = 0x14
KWP_READ_DTC_BY_STATUS = 0x18
KWP_READ_ECU_IDENTIFICATION = 0x1A
KWP_READ_DATA_BY_LOCAL_ID = 0x21
KWP_READ_DATA_BY_COMMON_ID = 0x22
KWP_READ_MEMORY_BY_ADDRESS = 0x23
KWP_SECURITY_ACCESS = 0x27
KWP_WRITE_DATA_BY_LOCAL_ID = 0x3B
KWP_WRITE_MEMORY_BY_ADDRESS = 0x3D
KWP_TESTER_PRESENT = 0x3E
KWP_CONTROL_DTC_SETTING = 0x85
KWP_RESPONSE_ON_EVENT = 0x86

# UDS service IDs
UDS_DIAGNOSTIC_SESSION_CONTROL = 0x10
UDS_ECU_RESET = 0x11
UDS_CLEAR_DTC = 0x14
UDS_READ_DTC = 0x19
UDS_READ_ECU_IDENTIFICATION = 0x1A
UDS_READ_DATA_BY_IDENTIFIER = 0x22
UDS_READ_MEMORY_BY_ADDRESS = 0x23
UDS_SECURITY_ACCESS = 0x27
UDS_COMMUNICATION_CONTROL = 0x28
UDS_CONTROL_DTC_SETTING = 0x85
UDS_WRITE_DATA_BY_IDENTIFIER = 0x2E
UDS_ROUTINE_CONTROL = 0x31
UDS_REQUEST_DOWNLOAD = 0x34
UDS_REQUEST_UPLOAD = 0x35
UDS_TRANSFER_DATA = 0x36
UDS_REQUEST_TRANSFER_EXIT = 0x37
UDS_WRITE_MEMORY_BY_ADDRESS = 0x3D
UDS_TESTER_PRESENT = 0x3E

# Response codes
POSITIVE_RESPONSE = 0x40
NEGATIVE_RESPONSE = 0x7F

# Negative response codes
NRC_GENERAL_REJECT = 0x10
NRC_SERVICE_NOT_SUPPORTED = 0x11
NRC_SUB_FUNCTION_NOT_SUPPORTED = 0x12
NRC_INCORRECT_MESSAGE_LENGTH = 0x13
NRC_CONDITIONS_NOT_CORRECT = 0x22
NRC_REQUEST_SEQUENCE_ERROR = 0x24
NRC_REQUEST_OUT_OF_RANGE = 0x31
NRC_SECURITY_ACCESS_DENIED = 0x33
NRC_INVALID_KEY = 0x35
NRC_EXCEEDED_NUMBER_OF_ATTEMPTS = 0x36
NRC_REQUIRED_TIME_DELAY_NOT_EXPIRED = 0x37
NRC_UPLOAD_DOWNLOAD_NOT_ACCEPTED = 0x70
NRC_TRANSFER_DATA_SUSPENDED = 0x71
NRC_GENERAL_PROGRAMMING_FAILURE = 0x72
NRC_WRONG_BLOCK_SEQUENCE_COUNTER = 0x73
NRC_RESPONSE_PENDING = 0x78

NRC_DESCRIPTIONS = {
    NRC_GENERAL_REJECT: "general reject",
    NRC_SERVICE_NOT_SUPPORTED: "service not supported",
    NRC_SUB_FUNCTION_NOT_SUPPORTED: "sub-function not supported",
    NRC_INCORRECT_MESSAGE_LENGTH: "incorrect message length or invalid format",
    NRC_CONDITIONS_NOT_CORRECT: (
        "conditions not correct — ignition ON, engine OFF, vehicle stationary, battery 12V+"
    ),
    NRC_REQUEST_SEQUENCE_ERROR: "request sequence error (prerequisite step missing)",
    NRC_REQUEST_OUT_OF_RANGE: "request out of range",
    NRC_SECURITY_ACCESS_DENIED: "security access denied",
    NRC_INVALID_KEY: "invalid key",
    NRC_EXCEEDED_NUMBER_OF_ATTEMPTS: "exceeded number of security attempts",
    NRC_REQUIRED_TIME_DELAY_NOT_EXPIRED: "required time delay not expired",
    NRC_UPLOAD_DOWNLOAD_NOT_ACCEPTED: "upload/download not accepted",
    NRC_TRANSFER_DATA_SUSPENDED: "transfer data suspended",
    NRC_GENERAL_PROGRAMMING_FAILURE: "general programming failure (read/write refused by ECU)",
    NRC_WRONG_BLOCK_SEQUENCE_COUNTER: "wrong block sequence counter",
    NRC_RESPONSE_PENDING: "response pending",
    0x7F: "service not supported in active session",
}

# BMW/MEVD17 security-access levels to probe (request-seed sub-functions)
UDS_EXTENDED_SECURITY_LEVELS = [0x11, 0x05, 0x01]
UDS_PROGRAMMING_SECURITY_LEVELS = [0x03, 0x01, 0x11, 0x05]

# Bosch/BMW CheckProgrammingPreConditions (routine 0x0203) status bitfield
BMW_PRECONDITION_STATUS_BITS = {
    0x01: "vehicle speed not zero (or speed signal unavailable)",
    0x02: "engine running / engine speed not zero",
    0x04: "battery voltage too low",
    0x08: "transmission not in Park/Neutral (or voltage too high)",
    0x10: "ignition state incorrect",
    0x20: "brake pedal pressed or door/hood open",
    0x40: "ECU temperature out of range",
    0x80: "other vehicle precondition failed",
}

# Diagnostic session types
SESSION_DEFAULT = 0x01
SESSION_PROGRAMMING = 0x02
SESSION_EXTENDED = 0x03
SESSION_SAFETY_SYSTEM = 0x04

# Security access levels
SECURITY_LEVEL_PROGRAMMING = 0x01
SECURITY_LEVEL_EXTENDED = 0x05
SECURITY_LEVEL_SUPPLIER = 0x11

# BMW-specific routine IDs
ROUTINE_ERASE_MEMORY = 0xFF00
ROUTINE_CHECK_PROGRAMMING_DEPENDENCIES = 0xFF01
ROUTINE_CHECK_PROGRAMMING_PRECONDITIONS = 0x0203
ROUTINE_ERASE_MEMORY_SECTOR = 0xFF02
ROUTINE_CHECK_PROGRAMMING_INTEGRITY = 0xFF03
# BMW gateway/DME flash-mode activation (PSdZ "Goto FMA" sequence)
ROUTINE_SET_ENERGY_MODE = 0x0F0C
ROUTINE_SET_EXTENDED_MODE_FLASH = 0x1003
ROUTINE_SET_FLASH_MODE = 0x100E
BMW_DID_ENERGY_MODE = 0x100A
BMW_DID_EXTENDED_MODE = 0x100E
BMW_DID_CURRENT_SVK = 0xF101
BMW_DID_SUPPLIER_SVK = 0xF102

# BMW ECU types and their memory maps
ECU_MEMORY_MAPS = {
    "MSD80": {
        "flash_start": 0x800000,
        "flash_size": 0x100000,  # 1MB
        "block_size": 0x1000,    # 4KB
        "sectors": [
            {"name": "Bootloader", "start": 0x800000, "size": 0x10000, "protected": True},
            {"name": "Calibration", "start": 0x810000, "size": 0x40000, "protected": False},
            {"name": "Program", "start": 0x850000, "size": 0xB0000, "protected": True}
        ],
        "protocol": "KWP2000",
        "security_algorithm": "xor",
        "seed_key_length": 2,
        "transfer_size": 0x200,  # 512 bytes
        "erase_required": True
    },
    "MSD81": {
        "flash_start": 0x800000,
        "flash_size": 0x100000,  # 1MB
        "block_size": 0x1000,    # 4KB
        "sectors": [
            {"name": "Bootloader", "start": 0x800000, "size": 0x10000, "protected": True},
            {"name": "Calibration", "start": 0x810000, "size": 0x40000, "protected": False},
            {"name": "Program", "start": 0x850000, "size": 0xB0000, "protected": True}
        ],
        "protocol": "KWP2000",
        "security_algorithm": "xor",
        "seed_key_length": 2,
        "transfer_size": 0x200,  # 512 bytes
        "erase_required": True
    },
    "MEVD17.2": {
        "flash_start": 0x800000,
        "flash_size": 0x200000,  # 2MB
        "block_size": 0x1000,    # 4KB
        "sectors": [
            {"name": "Bootloader", "start": 0x800000, "size": 0x10000, "protected": True},
            {"name": "Calibration", "start": 0x810000, "size": 0x80000, "protected": False},
            {"name": "Program", "start": 0x890000, "size": 0x170000, "protected": True}
        ],
        "protocol": "UDS",
        "security_algorithm": "mevd17",
        "seed_key_length": 4,
        "transfer_size": 0x800,  # 2KB
        "erase_required": True,
        "cal_start": MEVD17_CAL_START,
        "cal_size": MEVD17_CAL_SIZE,
    },
    "MG1": {
        "flash_start": 0x800000,
        "flash_size": 0x100000,  # 1MB
        "block_size": 0x1000,    # 4KB
        "sectors": [
            {"name": "Bootloader", "start": 0x800000, "size": 0x10000, "protected": True},
            {"name": "Calibration", "start": 0x810000, "size": 0x30000, "protected": False},
            {"name": "Program", "start": 0x840000, "size": 0xC0000, "protected": True}
        ],
        "protocol": "UDS",
        "security_algorithm": "crc",
        "seed_key_length": 4,
        "transfer_size": 0x400,  # 1KB
        "erase_required": True
    },
    "MD1": {
        "flash_start": 0x800000,
        "flash_size": 0x100000,  # 1MB
        "block_size": 0x1000,    # 4KB
        "sectors": [
            {"name": "Bootloader", "start": 0x800000, "size": 0x10000, "protected": True},
            {"name": "Calibration", "start": 0x810000, "size": 0x30000, "protected": False},
            {"name": "Program", "start": 0x840000, "size": 0xC0000, "protected": True}
        ],
        "protocol": "UDS",
        "security_algorithm": "crc",
        "seed_key_length": 4,
        "transfer_size": 0x400,  # 1KB
        "erase_required": True
    }
}

# SVK token prefixes used to distinguish Gen1 MEVD17.2 vs Gen2 MG1/MD1
MEVD17_GEN1_BTLD_IDS = frozenset(
    {"00003072", "00003075", "0000306F", "00003080", "00003084", "00003087"}
)
MEVD17_GEN1_SW_IDS = frozenset(
    {"00003076", "00003074", "0000437F"}
)
MG1_GEN2_BTLD_IDS = frozenset(
    {"000048DC", "00004295", "00003E4B", "00006198", "00005D53", "000048D9", "000048DB"}
)

# BMW binary SVK (DID 0xF101/0xF102) process-class → parsed field name
SVK_PROCESS_CLASS_FIELDS = {
    0x01: "hwel",
    0x02: "hwap",
    0x05: "cafd_version",
    0x06: "bootloader",
    0x08: "swfl_version",
    0x09: "swff_version",
    0x0D: "swfk_version",
}
SVK_TOKEN_RE = re.compile(
    r"([0-9A-F]{8})-(\d{3})\.(\d{3})\.(\d{3})",
    re.IGNORECASE,
)

# Default memory map for unknown ECUs
DEFAULT_MEMORY_MAP = {
    "flash_start": 0x800000,
    "flash_size": 0x100000,  # 1MB
    "block_size": 0x1000,    # 4KB
    "sectors": [
        {"name": "Bootloader", "start": 0x800000, "size": 0x10000, "protected": True},
        {"name": "Calibration", "start": 0x810000, "size": 0x40000, "protected": False},
        {"name": "Program", "start": 0x850000, "size": 0xB0000, "protected": True}
    ],
    "protocol": "KWP2000",
    "security_algorithm": "xor",
    "seed_key_length": 2,
    "transfer_size": 0x200,  # 512 bytes
    "erase_required": True
}

class SerialCANTransport:
    """Raw CAN frame transport over a K+DCAN serial adapter."""

    def __init__(self, port: serial.Serial):
        self.port = port

    def send_can_frame(self, can_id: int, data: bytes) -> None:
        can_frame = struct.pack(">I", can_id) + bytes([len(data)]) + data
        self.port.write(can_frame)
        self.port.flush()

    def receive_can_frame(self, expected_id: int = None, timeout: float = None) -> Optional[bytes]:
        if timeout is None:
            timeout = self.port.timeout

        original_timeout = self.port.timeout
        self.port.timeout = timeout

        try:
            header = self.port.read(5)
            if len(header) != 5:
                logger.error("Timeout waiting for CAN frame header")
                return None

            can_id = struct.unpack(">I", header[:4])[0]
            dlc = header[4]

            if expected_id is not None and can_id != expected_id:
                logger.warning(f"Received unexpected CAN ID: 0x{can_id:X}, expected: 0x{expected_id:X}")
                return None

            data = self.port.read(dlc)
            if len(data) != dlc:
                logger.error(f"Timeout waiting for CAN data, expected {dlc} bytes")
                return None

            return data

        finally:
            self.port.timeout = original_timeout

    def close(self) -> None:
        if self.port.is_open:
            self.port.close()


class ENETCANTransport:
    """Raw CAN frame transport over TCP (ENET CAN bridge / tunnel devices)."""

    def __init__(self, host: str, port: int = 6802, timeout: float = 5.0):
        self.host = host
        self.port = port
        self.timeout = timeout
        self.socket: Optional[socket.socket] = None

    def connect(self) -> bool:
        try:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            self.socket.settimeout(self.timeout)
            self.socket.connect((self.host, self.port))
            logger.info(f"Connected to ENET CAN bridge at {self.host}:{self.port}")
            return True
        except OSError as e:
            logger.error(f"Failed to connect to ENET CAN bridge at {self.host}:{self.port}: {e}")
            self.close()
            return False

    def _recv_exact(self, size: int, timeout: float = None) -> Optional[bytes]:
        if not self.socket:
            return None
        if timeout is not None:
            self.socket.settimeout(timeout)
        data = bytearray()
        while len(data) < size:
            chunk = self.socket.recv(size - len(data))
            if not chunk:
                return None
            data.extend(chunk)
        return bytes(data)

    def send_can_frame(self, can_id: int, data: bytes) -> None:
        if not self.socket:
            raise ConnectionError("ENET CAN transport not connected")
        can_frame = struct.pack(">I", can_id) + bytes([len(data)]) + data
        self.socket.sendall(can_frame)

    def receive_can_frame(self, expected_id: int = None, timeout: float = None) -> Optional[bytes]:
        if not self.socket:
            return None

        header = self._recv_exact(5, timeout)
        if not header:
            logger.error("Timeout waiting for CAN frame header over ENET")
            return None

        can_id = struct.unpack(">I", header[:4])[0]
        dlc = header[4]

        if expected_id is not None and can_id != expected_id:
            logger.warning(f"Received unexpected CAN ID: 0x{can_id:X}, expected: 0x{expected_id:X}")
            return None

        data = self._recv_exact(dlc, timeout)
        if not data:
            logger.error(f"Timeout waiting for CAN data over ENET, expected {dlc} bytes")
            return None

        return data

    def close(self) -> None:
        if self.socket:
            try:
                self.socket.close()
            except OSError:
                pass
            self.socket = None


class HSFZHandler:
    """HSFZ diagnostic transport over BMW ENET cable (TCP port 6801).

    Routes UDS/KWP diagnostic messages to CAN-bus ECUs via the vehicle gateway.
    """

    def __init__(
        self,
        host: str,
        port: int = HSFZ_PORT,
        source: int = HSFZ_SOURCE_TESTER,
        target: int = HSFZ_ECU_TARGETS["DME (Engine)"],
        timeout: float = 5.0,
    ):
        self.host = host
        self.port = port
        self.source = source
        self.target = target
        self.timeout = timeout
        self.socket: Optional[socket.socket] = None
        self._recv_buffer = b""

    def connect(self) -> bool:
        try:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            self.socket.settimeout(self.timeout)
            self.socket.connect((self.host, self.port))
            logger.info(f"Connected to ENET gateway at {self.host}:{self.port}")
            return True
        except OSError as e:
            logger.error(f"Failed to connect to ENET gateway at {self.host}:{self.port}: {e}")
            self.close()
            return False

    def _build_packet(self, payload: bytes, control: int = HSFZ_CONTROL_DIAGNOSTIC) -> bytes:
        length = len(payload) + 2
        return (
            struct.pack(">I", length)
            + struct.pack(">H", control)
            + bytes([self.source, self.target])
            + payload
        )

    def _recv_exact(self, size: int, timeout: float = None) -> Optional[bytes]:
        if not self.socket:
            return None
        if timeout is not None:
            self.socket.settimeout(timeout)

        while len(self._recv_buffer) < size:
            try:
                chunk = self.socket.recv(max(4096, size - len(self._recv_buffer)))
            except socket.timeout:
                return None
            if not chunk:
                return None
            self._recv_buffer += chunk

        result = self._recv_buffer[:size]
        self._recv_buffer = self._recv_buffer[size:]
        return result

    def _receive_packet(self, timeout: float = None) -> Optional[Tuple[int, bytes]]:
        if timeout is None:
            timeout = self.timeout

        header = self._recv_exact(4, timeout)
        if not header:
            return None

        length = struct.unpack(">I", header)[0]
        remainder = self._recv_exact(length + 2, timeout)
        if not remainder:
            return None

        packet = header + remainder
        control = struct.unpack(">H", packet[4:6])[0]

        if control == HSFZ_CONTROL_DIAGNOSTIC and len(packet) >= 8:
            return control, packet[8:]

        if control == HSFZ_CONTROL_DIAGNOSTIC:
            return control, b""

        if control != HSFZ_CONTROL_ACK:
            logger.warning(f"Received HSFZ control word 0x{control:04X}, expected diagnostic response")
        return control, packet[6:]

    def receive(self) -> Optional[bytes]:
        """Receive a diagnostic response without sending."""
        deadline = time.time() + self.timeout
        while time.time() < deadline:
            result = self._receive_packet(timeout=max(0.1, deadline - time.time()))
            if not result:
                return None
            control, payload = result
            if control == HSFZ_CONTROL_DIAGNOSTIC:
                return payload
            if control == HSFZ_CONTROL_ACK:
                continue
        return None

    def send(self, data: bytes) -> Optional[bytes]:
        if not self.socket:
            logger.error("ENET/HSFZ transport not connected")
            return None

        try:
            self.socket.sendall(self._build_packet(data))

            deadline = time.time() + self.timeout
            while time.time() < deadline:
                result = self._receive_packet(timeout=max(0.1, deadline - time.time()))
                if not result:
                    logger.error("No HSFZ response received")
                    return None

                control, payload = result
                if control == HSFZ_CONTROL_DIAGNOSTIC:
                    return payload
                if control == HSFZ_CONTROL_ACK:
                    # Gateway ACK — keep waiting for the actual diagnostic response
                    continue
                logger.warning(f"Unexpected HSFZ control word 0x{control:04X} during send")

            logger.error("HSFZ response timed out")
            return None

        except OSError as e:
            logger.error(f"Error during ENET/HSFZ communication: {e}")
            self.close()
            raise

    def alive_check(self) -> bool:
        """Send HSFZ alive check to verify gateway connectivity."""
        if not self.socket:
            return False
        try:
            packet = (
                struct.pack(">I", 2)
                + struct.pack(">H", HSFZ_CONTROL_ALIVE_CHECK)
                + bytes([self.source, self.target])
            )
            self.socket.sendall(packet)
            result = self._receive_packet(timeout=2.0)
            return result is not None
        except OSError:
            return False

    def close(self) -> None:
        if self.socket:
            try:
                self.socket.close()
            except OSError:
                pass
            self.socket = None
        self._recv_buffer = b""


class DoIPHandler:
    """Handles DoIP (Diagnostics over IP) TCP connection and routing on port 50160."""

    def __init__(self, host: str, port: int = DOIP_TCP_PORT, source: int = 0x0E80, target: int = 0x1000, timeout: float = 5.0):
        self.host = host
        self.port = port
        self.source = source
        self.target = target
        self.timeout = timeout
        self.socket: Optional[socket.socket] = None

    def connect(self) -> bool:
        try:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            self.socket.settimeout(self.timeout)
            
            # Open TCP socket to the discovered IP on port 50160
            self.socket.connect((self.host, self.port))
            logger.info(f"Opened TCP socket to DoIP target at {self.host}:{self.port}")
            
            # Send DoIP Routing Activation Request
            # Required by standard DoIP before it will accept diagnostic messages
            activation_payload = self.source.to_bytes(2, 'big') + b'\x00\x00'
            length = len(activation_payload).to_bytes(4, 'big')
            req = b'\x02\xFD\x00\x05' + length + activation_payload
            self.socket.sendall(req)
            
            # Wait for Routing Activation Response (Payload Type 0x0006)
            resp = self._recv_exact(1024, timeout=2.0)
            if resp and len(resp) >= 8 and resp[2:4] == b'\x00\x06':
                logger.info("DoIP Routing Activation successful")
                
            return True
        except OSError as e:
            logger.error(f"Failed to connect to DoIP at {self.host}:{self.port}: {e}")
            self.close()
            return False

    def send(self, data: bytes) -> Optional[bytes]:
        if not self.socket:
            return None

        # Wrap payload in DoIP Diagnostic Message (Payload Type 0x8001)
        payload = self.source.to_bytes(2, 'big') + self.target.to_bytes(2, 'big') + data
        length = len(payload).to_bytes(4, 'big')
        req = b'\x02\xFD\x80\x01' + length + payload

        try:
            self.socket.sendall(req)

            while True:
                # Read DoIP Header
                header = self._recv_exact(8)
                if not header:
                    return None

                payload_type = header[2:4]
                msg_len = int.from_bytes(header[4:8], 'big')

                resp_data = self._recv_exact(msg_len)
                if not resp_data:
                    return None

                # Extract standard UDS/KWP payload from Diagnostic Message
                if payload_type == b'\x80\x01':
                    # Skip Source Addr (2) + Target Addr (2)
                    return resp_data[4:]
                # If it's a diagnostic ACK (0x8002), loop again for the actual response

        except OSError as e:
            logger.error(f"DoIP send/receive error: {e}")
            return None

    def _recv_exact(self, size: int, timeout: float = None) -> Optional[bytes]:
        if timeout:
            self.socket.settimeout(timeout)
        data = bytearray()
        while len(data) < size:
            try:
                # Use a larger buffer if reading the routing activation response, else strict sizing
                read_size = 4096 if size == 1024 else size - len(data)
                chunk = self.socket.recv(read_size)
                if not chunk:
                    return None
                data.extend(chunk)
                if size == 1024: break # Break early if it's a generic read
            except socket.timeout:
                return bytes(data) if data else None
        return bytes(data)

    def close(self) -> None:
        if self.socket:
            try:
                self.socket.close()
            except OSError:
                pass
            self.socket = None


def _get_local_ipv4s() -> List[str]:
    """Return all local (non-loopback) IPv4 addresses."""
    addresses = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            addresses.add(info[4][0])
    except OSError:
        pass

    # UDP probe to derive the outgoing link-local address (works even with no DNS)
    for probe_target in (HSFZ_DEFAULT_HOST, "169.254.255.255"):
        try:
            probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            probe.connect((probe_target, HSFZ_UDP_PORT))
            addresses.add(probe.getsockname()[0])
            probe.close()
        except OSError:
            pass

    return [a for a in addresses if not a.startswith("127.")]


def _get_link_local_ips() -> List[str]:
    """Return local IPv4 addresses on the 169.254 link-local range."""
    return [a for a in _get_local_ipv4s() if a.startswith(HSFZ_LINK_LOCAL_PREFIX + ".")]


def _broadcast_targets() -> List[str]:
    """Build a list of broadcast addresses to reach the vehicle on any interface."""
    targets = {"255.255.255.255", "169.254.255.255"}
    for ip in _get_local_ipv4s():
        octets = ip.split(".")
        if len(octets) == 4:
            targets.add(".".join(octets[:3]) + ".255")
    return sorted(targets)


def _parse_hsfz_vin(payload: bytes) -> str:
    """Extract a 17-character VIN from an HSFZ identification payload."""
    text = payload.decode("ascii", "ignore").strip()
    if "BMWVIN" in text:
        idx = text.index("BMWVIN") + len("BMWVIN")
        candidate = text[idx:idx + 17]
        if len(candidate) == 17:
            return candidate
    match = re.search(r'[A-HJ-NPR-Z0-9]{17}', text)
    return match.group(0) if match else text[:17].strip()


def discover_hsfz_hosts(timeout: float = 2.0) -> List[Dict[str, Any]]:
    """Discover BMW ENET (HSFZ) gateways via UDP broadcast on port 6811.

    Sends an HSFZ vehicle-identification request and listens for gateway
    replies. The responder's source IP is the gateway/ZGW IP address.
    """
    # HSFZ identification request: length=0, control=0x0011
    request = struct.pack(">I", 0) + struct.pack(">H", HSFZ_CONTROL_IDENT)
    results: Dict[str, Dict[str, Any]] = {}
    local_ips = set(_get_local_ipv4s())

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    sock.settimeout(timeout)

    try:
        try:
            sock.bind(("", HSFZ_UDP_PORT))
        except OSError:
            sock.bind(("", 0))

        for target in _broadcast_targets():
            try:
                sock.sendto(request, (target, HSFZ_UDP_PORT))
            except OSError:
                pass
        logger.info(f"Sent HSFZ discovery broadcast on UDP port {HSFZ_UDP_PORT}")

        end_time = time.time() + timeout
        while time.time() < end_time:
            try:
                data, addr = sock.recvfrom(2048)
            except socket.timeout:
                break

            ip = addr[0]
            if ip in local_ips:
                continue
            vin = ""
            if len(data) >= 6:
                control = struct.unpack(">H", data[4:6])[0]
                if control == HSFZ_CONTROL_IDENT and len(data) > 6:
                    vin = _parse_hsfz_vin(data[6:])
            results[ip] = {"ip": ip, "protocol": "enet", "port": HSFZ_PORT, "vin": vin}
            logger.info(f"HSFZ gateway responded from {ip} (VIN: {vin or 'unknown'})")
    except Exception as e:
        logger.error(f"Error during HSFZ discovery: {e}")
    finally:
        sock.close()

    return list(results.values())


def discover_doip_hosts(timeout: float = 2.0) -> List[Dict[str, Any]]:
    """Discover DoIP vehicles via UDP broadcast on port 13400 (all interfaces)."""
    # DoIP Vehicle Identification Request:
    # Protocol Version (0x02), Inverse (0xFD), Payload Type (0x0001), Length (0x00000000)
    request = bytes([0x02, 0xFD, 0x00, 0x01, 0x00, 0x00, 0x00, 0x00])
    results: Dict[str, Dict[str, Any]] = {}

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    sock.settimeout(timeout)

    try:
        try:
            sock.bind(("", DOIP_UDP_PORT))
        except OSError:
            sock.bind(("", 0))

        for target in _broadcast_targets():
            try:
                sock.sendto(request, (target, DOIP_UDP_PORT))
            except OSError:
                pass
        logger.info(f"Sent DoIP discovery broadcast on UDP port {DOIP_UDP_PORT}")

        end_time = time.time() + timeout
        while time.time() < end_time:
            try:
                data, addr = sock.recvfrom(2048)
            except socket.timeout:
                break

            # Vehicle announcement / identification response (Payload Type 0x0004)
            if len(data) >= 8 and data[2:4] == b'\x00\x04':
                vin = ""
                if len(data) >= 33:
                    vin = data[8:25].decode("ascii", "ignore").strip()
                results[addr[0]] = {
                    "ip": addr[0],
                    "protocol": "doip",
                    "port": DOIP_TCP_PORT,
                    "vin": vin,
                }
                logger.info(f"DoIP vehicle responded from {addr[0]} (VIN: {vin or 'unknown'})")
    except Exception as e:
        logger.error(f"Error during DoIP discovery: {e}")
    finally:
        sock.close()

    return list(results.values())


def discover_vehicles(timeout: float = 2.0) -> List[Dict[str, Any]]:
    """Discover BMW vehicles on the network via both DoIP and HSFZ.

    Returns a list of dicts: {"ip", "protocol", "port", "vin"}.
    DoIP (newer F/G-series) is preferred when a host answers on both.
    """
    vehicles: Dict[str, Dict[str, Any]] = {}

    for v in discover_doip_hosts(timeout):
        vehicles[v["ip"]] = v
    for v in discover_hsfz_hosts(timeout):
        vehicles.setdefault(v["ip"], v)

    result = list(vehicles.values())
    # Prefer vehicles that returned a VIN (real gateway, not local NIC echo)
    result.sort(key=lambda v: (not v.get("vin"), v.get("ip", "")))
    return result


def discover_enet_hosts(port: int = HSFZ_PORT, timeout: float = 2.0) -> List[str]:
    """Discover BMW ENET/DoIP gateway IPs on the network (returns IP strings)."""
    return [v["ip"] for v in discover_vehicles(timeout=timeout)]


def discover_doip_ip(timeout: float = 2.0) -> Optional[str]:
    """Discover the first DoIP vehicle IP, or None if none respond."""
    hosts = discover_doip_hosts(timeout)
    if hosts:
        return hosts[0]["ip"]
    logger.warning("DoIP discovery timeout. No vehicle responded.")
    return None


class ISOTPHandler:
    """Handles ISO-TP (ISO 15765-2) protocol for CAN communication."""

    def __init__(
        self,
        transport: Union[SerialCANTransport, ENETCANTransport],
        tx_id: int = CAN_ID_REQUEST,
        rx_id: int = CAN_ID_RESPONSE,
    ):
        self.transport = transport
        self.tx_id = tx_id
        self.rx_id = rx_id
        self.timeout = 5.0  # Default timeout in seconds
        self.fc_timeout = 1.0  # Flow control timeout
        self.st_min = 0  # Minimum separation time between consecutive frames
        self.block_size = 0  # Number of frames before flow control
        
    def send(self, data: bytes) -> Optional[bytes]:
        """Send data using ISO-TP protocol and return the response."""
        if len(data) <= 7:
            # Single frame
            return self._send_single_frame(data)
        else:
            # Multi-frame
            return self._send_multi_frame(data)
    
    def _send_single_frame(self, data: bytes) -> Optional[bytes]:
        """Send a single frame ISO-TP message."""
        # Single frame format: [0x0X, data] where X is the length
        frame = bytes([0x00 | len(data)]) + data
        
        # Pad to 8 bytes
        if len(frame) < 8:
            frame += b'\x00' * (8 - len(frame))
            
        # Send CAN frame
        self._send_can_frame(self.tx_id, frame)
        
        # Receive response
        return self._receive_isotp()
    
    def _send_multi_frame(self, data: bytes) -> Optional[bytes]:
        """Send a multi-frame ISO-TP message."""
        # First frame format: [0x1X, YY, data] where X is the high nibble of length, YY is the low byte
        data_length = len(data)
        first_frame = bytes([0x10 | ((data_length >> 8) & 0x0F), data_length & 0xFF]) + data[:6]
        
        # Send first frame
        self._send_can_frame(self.tx_id, first_frame)
        
        # Wait for flow control
        fc_frame = self._receive_can_frame(self.rx_id, timeout=self.fc_timeout)
        if not fc_frame or len(fc_frame) < 3 or fc_frame[0] != 0x30:
            logger.error("No valid flow control received")
            return None
            
        # Extract flow control parameters
        self.block_size = fc_frame[1]
        self.st_min = fc_frame[2]
        
        # Send consecutive frames
        sequence_number = 1
        data_index = 6
        
        while data_index < data_length:
            # Wait for minimum separation time
            if self.st_min <= 127:
                # milliseconds
                time.sleep(self.st_min / 1000.0)
            elif self.st_min >= 0xF1 and self.st_min <= 0xF9:
                # 100-900 microseconds (0xF1 = 100us, 0xF9 = 900us)
                time.sleep((self.st_min - 0xF0) * 100 / 1000000.0)
            
            # Prepare consecutive frame
            remaining = data[data_index:data_index+7]
            consecutive_frame = bytes([0x20 | (sequence_number & 0x0F)]) + remaining
            
            # Pad to 8 bytes
            if len(consecutive_frame) < 8:
                consecutive_frame += b'\x00' * (8 - len(consecutive_frame))
            
            # Send frame
            self._send_can_frame(self.tx_id, consecutive_frame)
            
            # Update counters
            sequence_number = (sequence_number + 1) & 0x0F
            data_index += 7
            
            # Check if we need to wait for another flow control frame
            if self.block_size != 0 and sequence_number % self.block_size == 0 and data_index < data_length:
                fc_frame = self._receive_can_frame(self.rx_id, timeout=self.fc_timeout)
                if not fc_frame or len(fc_frame) < 3 or fc_frame[0] != 0x30:
                    logger.error("No valid flow control received during consecutive frames")
                    return None
                    
                self.block_size = fc_frame[1]
                self.st_min = fc_frame[2]
        
        # Receive response
        return self._receive_isotp()
    
    def _receive_isotp(self) -> Optional[bytes]:
        """Receive an ISO-TP message."""
        # Receive first frame
        frame = self._receive_can_frame(self.rx_id, timeout=self.timeout)
        if not frame:
            logger.error("No response received")
            return None
            
        frame_type = frame[0] & 0xF0
        
        # Single frame
        if frame_type == 0x00:
            length = frame[0] & 0x0F
            return frame[1:1+length]
            
        # First frame of multi-frame response
        elif frame_type == 0x10:
            length = ((frame[0] & 0x0F) << 8) | frame[1]
            response_data = bytearray(frame[2:8])
            
            # Send flow control
            fc_frame = bytes([0x30, 0, 0])  # Flow control, block size 0, no delay
            fc_frame += b'\x00' * (8 - len(fc_frame))  # Pad to 8 bytes
            self._send_can_frame(self.tx_id, fc_frame)
            
            # Receive consecutive frames
            expected_sequence = 1
            
            while len(response_data) < length:
                cf_frame = self._receive_can_frame(self.rx_id, timeout=self.timeout)
                if not cf_frame:
                    logger.error("No consecutive frame received")
                    return None
                    
                if (cf_frame[0] & 0xF0) != 0x20:
                    logger.error(f"Invalid consecutive frame: {cf_frame.hex()}")
                    return None
                    
                sequence = cf_frame[0] & 0x0F
                if sequence != expected_sequence:
                    logger.error(f"Wrong sequence number: expected {expected_sequence}, got {sequence}")
                    return None
                    
                response_data.extend(cf_frame[1:8])
                expected_sequence = (expected_sequence + 1) & 0x0F
            
            return bytes(response_data[:length])
        
        # Unexpected frame type
        else:
            logger.error(f"Unexpected frame type: {frame_type:02X}")
            return None
    
    def _send_can_frame(self, can_id: int, data: bytes) -> None:
        """Send a CAN frame through the transport layer."""
        self.transport.send_can_frame(can_id, data)

    def _receive_can_frame(self, expected_id: int = None, timeout: float = None) -> Optional[bytes]:
        """Receive a CAN frame from the transport layer."""
        if timeout is None:
            timeout = self.timeout
        return self.transport.receive_can_frame(expected_id, timeout)


class BMWFlasher:
    """Main class for BMW ECU flashing operations."""

    INTERFACE_KDCAN = "k+dcan"
    INTERFACE_ENET = "enet"
    INTERFACE_ENET_CAN = "enet_can"
    INTERFACE_DOIP = "doip"

    def __init__(
        self,
        port_name: str = None,
        interface: str = INTERFACE_KDCAN,
        enet_host: str = None,
        enet_port: int = HSFZ_PORT,
        enet_can_port: int = 6802,
        enet_target: int = HSFZ_ECU_TARGETS["DME (Engine)"],
    ):
        self.port_name = port_name
        self.interface = interface
        self.enet_host = enet_host or HSFZ_DEFAULT_HOST
        self.enet_port = enet_port
        self.enet_can_port = enet_can_port
        self.enet_target = enet_target
        self.port = None
        self.can_transport = None
        self.hsfz = None
        self.diag_link = None
        self.connected = False
        self.protocol = None
        self.security_level = 0
        self.session_type = SESSION_DEFAULT
        self.vin = None
        self.ecu_id = None
        self.sw_version = None
        self.hw_version = None
        self.ecu_type = None
        self.ecu_memory_map = None
        self.svk_info: Dict[str, str] = {}
        self.security_wave: Optional[str] = None
        self.in_bootloader = False
        self.watchdog_timer = None
        self.last_activity = 0
        self.battery_voltage = 0.0
        
    def find_available_ports(self) -> List[str]:
        """Find available COM ports that might be K+DCAN adapters."""
        ports = []
        for port in serial.tools.list_ports.comports():
            # Common USB-to-Serial adapters used for K+DCAN
            if "USB" in port.description or "CH340" in port.description or "FTDI" in port.description:
                ports.append(port.device)
        return ports

    def find_enet_hosts(self) -> List[str]:
        """Discover BMW ENET/DoIP gateway IPs on the network."""
        return discover_enet_hosts(port=self.enet_port)

    def discover_vehicles(self, timeout: float = 2.0) -> List[Dict[str, Any]]:
        """Discover vehicles via DoIP and HSFZ, returning protocol details."""
        return discover_vehicles(timeout=timeout)

    def connect(
        self,
        port_name: str = None,
        interface: str = None,
        enet_host: str = None,
        enet_target: int = None,
    ) -> bool:
        """Connect to the ECU via K+DCAN serial, ENET cable, or DoIP."""
        if interface:
            self.interface = interface
        if enet_host:
            self.enet_host = enet_host
        if enet_target is not None:
            self.enet_target = enet_target

        if self.interface == self.INTERFACE_ENET:
            return self._connect_enet()
        if self.interface == self.INTERFACE_ENET_CAN:
            return self._connect_enet_can(port_name)
        if self.interface == self.INTERFACE_DOIP:
            return self._connect_doip(enet_host or port_name)
        return self._connect_kdcan(port_name)

    def _connect_kdcan(self, port_name: str = None) -> bool:
        """Connect via K+DCAN serial adapter using ISO-TP over CAN."""
        if port_name:
            self.port_name = port_name

        if not self.port_name:
            available_ports = self.find_available_ports()
            if not available_ports:
                logger.error("No suitable COM ports found")
                return False
            self.port_name = available_ports[0]

        try:
            self.port = serial.Serial(
                port=self.port_name,
                baudrate=500000,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                timeout=1.0,
            )

            self.can_transport = SerialCANTransport(self.port)
            self.diag_link = ISOTPHandler(self.can_transport)

            if not self._initialize_communication():
                self._cleanup_connection()
                return False

            self._start_watchdog()
            self.connected = True
            logger.info(f"Connected to ECU via K+DCAN on {self.port_name}")
            return True

        except Exception as e:
            logger.error(f"Error connecting to ECU via K+DCAN: {str(e)}")
            self._cleanup_connection()
            return False

    def _connect_enet(self) -> bool:
        """Connect via BMW ENET cable using HSFZ (routes diagnostics to CAN-bus ECUs)."""
        try:
            self.hsfz = HSFZHandler(
                host=self.enet_host,
                port=self.enet_port,
                target=self.enet_target,
            )
            if not self.hsfz.connect():
                self._cleanup_connection()
                return False

            self.diag_link = self.hsfz

            if not self._initialize_communication():
                self._cleanup_connection()
                return False

            self._start_watchdog()
            self.connected = True
            logger.info(
                f"Connected to ECU via ENET at {self.enet_host}:{self.enet_port} "
                f"(target 0x{self.enet_target:02X})"
            )
            return True

        except Exception as e:
            logger.error(f"Error connecting to ECU via ENET: {str(e)}")
            self._cleanup_connection()
            return False

    def _connect_enet_can(self, port_name: str = None) -> bool:
        """Connect via ENET CAN tunnel using ISO-TP over TCP (raw CAN framing)."""
        if port_name:
            self.enet_host = port_name

        try:
            self.can_transport = ENETCANTransport(
                host=self.enet_host,
                port=self.enet_can_port,
            )
            if not self.can_transport.connect():
                self._cleanup_connection()
                return False

            self.diag_link = ISOTPHandler(self.can_transport)

            if not self._initialize_communication():
                self._cleanup_connection()
                return False

            self._start_watchdog()
            self.connected = True
            logger.info(
                f"Connected to ECU via ENET CAN tunnel at {self.enet_host}:{self.enet_can_port}"
            )
            return True

        except Exception as e:
            logger.error(f"Error connecting to ECU via ENET CAN tunnel: {str(e)}")
            self._cleanup_connection()
            return False

    def _connect_doip(self, host: str = None) -> bool:
        """Connect via DoIP. Uses the given IP, or auto-discovers via UDP broadcast."""
        # Use a provided host (unless it's just the HSFZ default placeholder)
        discovered_ip = host if host and host != HSFZ_DEFAULT_HOST else None

        if not discovered_ip:
            logger.info(f"Starting DoIP UDP discovery on port {DOIP_UDP_PORT}...")
            discovered_ip = discover_doip_ip()

        if not discovered_ip:
            logger.error("Could not discover DoIP vehicle on the network.")
            return False

        # Open TCP socket to the vehicle on the standard DoIP port (13400)
        try:
            self.diag_link = DoIPHandler(host=discovered_ip, port=DOIP_TCP_PORT)
            if not self.diag_link.connect():
                self._cleanup_connection()
                return False

            if not self._initialize_communication():
                self._cleanup_connection()
                return False

            self._start_watchdog()
            self.connected = True
            logger.info(f"Connected to ECU via DoIP at {discovered_ip}:{DOIP_TCP_PORT}")
            return True

        except Exception as e:
            logger.error(f"Error connecting to ECU via DoIP: {str(e)}")
            self._cleanup_connection()
            return False

    def _cleanup_connection(self) -> None:
        if self.hsfz:
            self.hsfz.close()
        elif self.can_transport:
            self.can_transport.close()
        elif self.port and self.port.is_open:
            self.port.close()
        elif self.diag_link and hasattr(self.diag_link, 'close'):
            self.diag_link.close()

        self.port = None
        self.can_transport = None
        self.hsfz = None
        self.diag_link = None
        self.connected = False
    
    def _initialize_communication(self) -> bool:
        """Initialize communication with the ECU and determine protocol."""
        # Try UDS first
        logger.info("Trying UDS protocol...")
        if self._try_uds_communication():
            self.protocol = "UDS"
            logger.info("UDS protocol detected")
            return True
            
        # Try KWP2000
        logger.info("Trying KWP2000 protocol...")
        if self._try_kwp_communication():
            self.protocol = "KWP2000"
            logger.info("KWP2000 protocol detected")
            return True
            
        logger.error("Failed to establish communication with ECU")
        return False
    
    def _try_uds_communication(self) -> bool:
        """Try to communicate using UDS protocol."""
        # Send tester present
        response = self._send_uds_command(UDS_TESTER_PRESENT, [0x00])
        if response and response[0] == UDS_TESTER_PRESENT + POSITIVE_RESPONSE:
            return True
            
        # Try diagnostic session control
        response = self._send_uds_command(UDS_DIAGNOSTIC_SESSION_CONTROL, [SESSION_DEFAULT])
        if response and response[0] == UDS_DIAGNOSTIC_SESSION_CONTROL + POSITIVE_RESPONSE:
            return True
            
        return False
    
    def _try_kwp_communication(self) -> bool:
        """Try to communicate using KWP2000 protocol."""
        # Send tester present
        response = self._send_kwp_command(KWP_TESTER_PRESENT, [0x00])
        if response and response[0] == KWP_TESTER_PRESENT + POSITIVE_RESPONSE:
            return True
            
        # Try start diagnostic session
        response = self._send_kwp_command(KWP_START_DIAGNOSTIC_SESSION, [0x81])  # BMW-specific session type
        if response and response[0] == KWP_START_DIAGNOSTIC_SESSION + POSITIVE_RESPONSE:
            return True
            
        return False
    
    def _send_uds_command(self, service_id: int, data: List[int]) -> Optional[bytes]:
        """Send a UDS command to the ECU and return the response."""
        if not self.diag_link:
            logger.error("Not connected to ECU")
            return None

        # Update last activity time
        self.last_activity = time.time()

        # Format UDS message
        message = bytes([service_id]) + bytes(data)

        try:
            # Send via diagnostic transport
            response = self.diag_link.send(message)

            # Handle negative response
            if response and len(response) >= 3 and response[0] == NEGATIVE_RESPONSE and response[1] == service_id:
                nrc = response[2]

                # Handle response pending
                if nrc == NRC_RESPONSE_PENDING:
                    pending_count = 0
                    while pending_count < 10:
                        time.sleep(0.1)
                        if hasattr(self.diag_link, '_receive_isotp'):
                            response = self.diag_link._receive_isotp()
                        elif hasattr(self.diag_link, 'receive'):
                            response = self.diag_link.receive()
                        else:
                            break
                        if not response:
                            break
                        if response[0] != NEGATIVE_RESPONSE or response[2] != NRC_RESPONSE_PENDING:
                            break
                        pending_count += 1
                else:
                    logger.warning(f"Negative response for service 0x{service_id:02X}: NRC=0x{nrc:02X}")

            return response

        except Exception as e:
            logger.error(f"Error sending UDS command: {str(e)}")
            if isinstance(e, OSError):
                self._mark_transport_lost()
            return None

    def _send_kwp_command(self, service_id: int, data: List[int]) -> Optional[bytes]:
        """Send a KWP2000 command to the ECU and return the response."""
        if not self.diag_link:
            logger.error("Not connected to ECU")
            return None

        # Update last activity time
        self.last_activity = time.time()

        # Format KWP2000 message
        message = bytes([service_id]) + bytes(data)

        try:
            response = self.diag_link.send(message)
            
            # Handle negative response
            if response and len(response) >= 3 and response[0] == NEGATIVE_RESPONSE and response[1] == service_id:
                nrc = response[2]
                logger.warning(f"Negative response for service 0x{service_id:02X}: NRC=0x{nrc:02X}")
            
            return response
            
        except Exception as e:
            logger.error(f"Error sending KWP command: {str(e)}")
            if isinstance(e, OSError):
                self._mark_transport_lost()
            return None
    
    def _mark_transport_lost(self):
        """Stop background traffic after the diagnostic link drops."""
        if not self.connected:
            return
        logger.warning("Diagnostic transport connection lost")
        self.connected = False
        if self.watchdog_timer:
            self.watchdog_timer.cancel()
            self.watchdog_timer = None
    
    def _start_watchdog(self):
        """Start the watchdog timer to keep the ECU awake."""
        if self.watchdog_timer:
            self.watchdog_timer.cancel()
            
        def watchdog_function():
            if not self.connected:
                return
            # Check if we need to send tester present
            current_time = time.time()
            if current_time - self.last_activity >= 2.0:  # Send every 2 seconds of inactivity
                if self.protocol == "UDS":
                    self._send_uds_command(UDS_TESTER_PRESENT, [0x00])
                else:
                    self._send_kwp_command(KWP_TESTER_PRESENT, [0x00])
                    
            # Check battery voltage periodically
            if current_time - self.last_activity >= 5.0:  # Check every 5 seconds
                self._check_battery_voltage()
                
            # Restart timer
            if self.connected:
                self.watchdog_timer = threading.Timer(1.0, watchdog_function)
                self.watchdog_timer.daemon = True
                self.watchdog_timer.start()
            
        # Start the timer
        self.watchdog_timer = threading.Timer(1.0, watchdog_function)
        self.watchdog_timer.daemon = True
        self.watchdog_timer.start()
    
    def _check_battery_voltage(self):
        """Check the battery voltage."""
        try:
            if self.protocol == "UDS":
                # UDS typically uses DID 0xF405 for battery voltage
                response = self._send_uds_command(UDS_READ_DATA_BY_IDENTIFIER, [0xF4, 0x05])
                if response and response[0] == UDS_READ_DATA_BY_IDENTIFIER + POSITIVE_RESPONSE:
                    # Extract voltage (usually 2 bytes representing voltage in 0.1V)
                    voltage_raw = (response[3] << 8) | response[4]
                    self.battery_voltage = voltage_raw / 10.0
            else:
                # KWP2000 typically uses local ID 0x10 for battery voltage
                response = self._send_kwp_command(KWP_READ_DATA_BY_LOCAL_ID, [0x10])
                if response and response[0] == KWP_READ_DATA_BY_LOCAL_ID + POSITIVE_RESPONSE:
                    # Extract voltage (usually 1 byte representing voltage in 0.1V)
                    voltage_raw = response[2]
                    self.battery_voltage = voltage_raw / 10.0
                    
            if self.battery_voltage < 12.0:
                logger.warning(f"Low battery voltage: {self.battery_voltage:.1f}V")
                
        except Exception as e:
            logger.error(f"Error checking battery voltage: {str(e)}")
    
    def disconnect(self):
        """Disconnect from the ECU."""
        if self.watchdog_timer:
            self.watchdog_timer.cancel()
            self.watchdog_timer = None

        if self.diag_link:
            # Return to default session if needed
            if self.session_type != SESSION_DEFAULT:
                try:
                    if self.protocol == "UDS":
                        self._send_uds_command(UDS_DIAGNOSTIC_SESSION_CONTROL, [SESSION_DEFAULT])
                    else:
                        self._send_kwp_command(KWP_START_DIAGNOSTIC_SESSION, [0x81])
                except Exception:
                    pass

        self._cleanup_connection()
        self.security_level = 0
        self.session_type = SESSION_DEFAULT
        logger.info("Disconnected from ECU")

    def restore_vehicle_after_diagnostic(self) -> None:
        """Best-effort restore after flash/backup attempts (clears dash fault warnings)."""
        if not self.connected:
            return
        if self.interface == self.INTERFACE_ENET and self.hsfz:
            gateway = HSFZ_ECU_TARGETS["ZGW (Gateway)"]
            previous = self._set_hsfz_target(gateway)
            try:
                self._deactivate_flash_mode_at_target("gateway")
            finally:
                self._set_hsfz_target(previous)
        self._restore_normal_communication()
    
    @staticmethod
    def _decode_ident_string(raw: bytes) -> Optional[str]:
        """Decode an ECU identification string, ignoring nulls and whitespace padding."""
        if not raw:
            return None
        text = raw.decode("ascii", errors="ignore").strip("\x00 \t\r\n")
        if not text or len(text) < 3:
            return None
        printable = sum(1 for ch in text if ch.isprintable())
        if printable < max(3, int(len(text) * 0.75)):
            return None
        return text

    def _read_uds_did_raw(self, did: int) -> Optional[bytes]:
        """Read a single UDS DID and return the raw payload bytes."""
        response = self._send_uds_command(
            UDS_READ_DATA_BY_IDENTIFIER,
            [(did >> 8) & 0xFF, did & 0xFF],
        )
        if response and response[0] == UDS_READ_DATA_BY_IDENTIFIER + POSITIVE_RESPONSE:
            return bytes(response[3:])
        return None

    def _read_uds_did(self, did: int) -> Optional[str]:
        """Read a single UDS data identifier and return its ASCII payload."""
        raw = self._read_uds_did_raw(did)
        return self._decode_ident_string(raw) if raw else None

    def _read_uds_did_first(self, dids: List[int], log_label: str = None) -> Optional[str]:
        """Try several DIDs and return the first non-empty identification string."""
        for did in dids:
            raw = self._read_uds_did_raw(did)
            if raw is None:
                continue
            value = self._decode_ident_string(raw)
            if value:
                if log_label:
                    logger.info(f"  {log_label} (0x{did:04X}): {value}")
                return value
            if log_label:
                logger.debug(f"  {log_label} (0x{did:04X}): raw={raw.hex()}")
        return None

    @staticmethod
    def _format_svk_entry_token(svk_id: bytes, main: int, sub: int, patch: int) -> str:
        ident = svk_id.hex().upper().zfill(8)
        return f"{ident}-{main:03d}.{sub:03d}.{patch:03d}"

    @staticmethod
    def _parse_bmw_svk_binary(raw: bytes) -> Dict[str, str]:
        """Parse BMW binary SVK structure (ISO-14229 DID F101/F102)."""
        parsed: Dict[str, str] = {}
        if len(raw) < 15:
            return parsed

        entries_count = struct.unpack_from(">H", raw, 2)[0]
        if entries_count < 1 or entries_count > 32:
            return parsed

        entries_size = entries_count * 8
        entries_start = len(raw) - entries_size
        if entries_start < 7 or entries_start + entries_size > len(raw):
            return parsed

        for index in range(entries_count):
            offset = entries_start + (index * 8)
            process_class, svk_id, main, sub, patch = struct.unpack_from(
                ">B4sBBB", raw, offset
            )
            field = SVK_PROCESS_CLASS_FIELDS.get(process_class)
            if not field:
                continue
            token = BMWFlasher._format_svk_entry_token(svk_id, main, sub, patch)
            parsed[field] = token
            logger.info(
                f"  SVK {field.upper()} (0x{process_class:02X}): {token}"
            )
        return parsed

    @staticmethod
    def _parse_bmw_svk_regex(raw: bytes) -> Dict[str, str]:
        """Best-effort token extraction when SVK layout is unknown."""
        parsed: Dict[str, str] = {}
        text = raw.decode("ascii", errors="ignore").upper()
        for match in SVK_TOKEN_RE.finditer(text):
            token = match.group(0).upper()
            ident = token.split("-", 1)[0]
            if ident in MEVD17_GEN1_BTLD_IDS:
                parsed.setdefault("bootloader", token)
            elif ident in MEVD17_GEN1_SW_IDS:
                if ident == "0000437F":
                    parsed.setdefault("swfk_version", token)
                else:
                    parsed.setdefault("swfl_version", token)
                    parsed.setdefault("hwel", token)
            elif ident.startswith("000043"):
                parsed.setdefault("swfk_version", token)
            elif ident.startswith("000030"):
                if "swfl_version" not in parsed and ident.endswith("76"):
                    parsed.setdefault("swfl_version", token)
                elif "hwel" not in parsed and ident.endswith("74"):
                    parsed.setdefault("hwel", token)
                elif "bootloader" not in parsed and ident.endswith("72"):
                    parsed.setdefault("bootloader", token)
        return parsed

    @staticmethod
    def _finalize_svk_parsed(parsed: Dict[str, str], raw: bytes) -> Dict[str, str]:
        if parsed.get("swfl_version"):
            parsed["sw_version"] = parsed["swfl_version"]
        elif parsed.get("swfk_version"):
            parsed["sw_version"] = parsed["swfk_version"]
        if parsed.get("hwel"):
            parsed["hw_version"] = parsed["hwel"]
        elif parsed.get("hwap"):
            parsed["hw_version"] = parsed["hwap"]

        text = raw.decode("ascii", errors="ignore").upper()
        for family in ("MEVD17", "MG1CP", "MG1CS", "MD1CP", "MD1"):
            if family in text:
                parsed["ecu_family"] = family
                break
        if "ecu_family" not in parsed and re.search(r"\bMG1(C[PS][0-9A-Z]+)?\b", text):
            parsed["ecu_family"] = "MG1"

        inferred = BMWFlasher._ecu_type_from_svk(parsed)
        if inferred:
            if inferred == "MEVD17.2":
                parsed["ecu_family"] = "MEVD17"
            elif not parsed.get("ecu_family"):
                parsed["ecu_family"] = inferred

        part_match = re.search(r"0[89]\d{9}", text)
        if part_match:
            parsed["bmw_part"] = part_match.group(0)
        return parsed

    @staticmethod
    def _parse_bmw_svk(raw: bytes) -> Dict[str, str]:
        """Extract HW/SW identifiers from a BMW current-SVK (DID 0xF101) payload."""
        if not raw:
            return {}

        parsed: Dict[str, str] = {}
        parsed.update(BMWFlasher._parse_bmw_svk_binary(raw))

        markers = {
            b"HWEL": "hwel",
            b"HWAP": "hwap",
            b"SWFL": "swfl_version",
            b"SWFF": "swff_version",
            b"SWFK": "swfk_version",
            b"BTLD": "bootloader",
            b"CAFD": "cafd_version",
        }
        for marker, field in markers.items():
            if parsed.get(field):
                continue
            found = raw.find(marker)
            if found < 0:
                continue
            chunk = raw[found + 4 : found + 28]
            value = BMWFlasher._decode_ident_string(chunk)
            if value:
                parsed[field] = value
                logger.info(f"  SVK {marker.decode()}: {value}")

        if not parsed.get("bootloader") and not parsed.get("swfk_version"):
            parsed.update(BMWFlasher._parse_bmw_svk_regex(raw))

        return BMWFlasher._finalize_svk_parsed(parsed, raw)

    def _read_bmw_svk_identification(self) -> Dict[str, str]:
        """Read DID 0xF101/0xF102 and parse SVK entries for HW/SW/part numbers."""
        info: Dict[str, str] = {}

        current_raw = self._read_uds_did_raw(BMW_DID_CURRENT_SVK)
        if current_raw:
            logger.info(
                f"  Read current SVK (0x{BMW_DID_CURRENT_SVK:04X}), {len(current_raw)} bytes"
            )
            info.update(self._parse_bmw_svk(current_raw))

        supplier_raw = self._read_uds_did_raw(BMW_DID_SUPPLIER_SVK)
        if supplier_raw:
            logger.info(
                f"  Read supplier SVK (0x{BMW_DID_SUPPLIER_SVK:04X}), {len(supplier_raw)} bytes"
            )
            supplier = self._parse_bmw_svk(supplier_raw)
            # F101 (current SVK) is authoritative for active flash tokens; F102 is reference.
            if supplier.get("swfk_version"):
                info["supplier_swfk_version"] = supplier["swfk_version"]
            for key, value in supplier.items():
                info.setdefault(key, value)

        return info

    def _read_bmw_ecu_ident(self, record_id: int) -> Optional[str]:
        """Read BMW-specific ECU identification via UDS service 0x1A."""
        response = self._send_uds_command(UDS_READ_ECU_IDENTIFICATION, [record_id])
        if response and response[0] == UDS_READ_ECU_IDENTIFICATION + POSITIVE_RESPONSE:
            return self._decode_ident_string(response[2:])
        return None

    def read_ecu_info(self) -> Dict:
        """Read ECU information (VIN, ECU ID, Software Version)."""
        if not self.connected and not self.connect():
            raise ConnectionError("Could not connect to ECU")
        
        ecu_info = {}
        
        # Read VIN
        if self.protocol == "KWP2000":
            # KWP2000 ECU identification
            response = self._send_kwp_command(KWP_READ_ECU_IDENTIFICATION, [0x90])  # VIN
            if response and response[0] == KWP_READ_ECU_IDENTIFICATION + POSITIVE_RESPONSE:
                self.vin = self._decode_ident_string(response[2:])
                if self.vin:
                    ecu_info['vin'] = self.vin
                
            # Read ECU ID
            response = self._send_kwp_command(KWP_READ_ECU_IDENTIFICATION, [0x92])  # ECU ID
            if response and response[0] == KWP_READ_ECU_IDENTIFICATION + POSITIVE_RESPONSE:
                self.ecu_id = self._decode_ident_string(response[2:])
                if self.ecu_id:
                    ecu_info['ecu_id'] = self.ecu_id
                
            # Read Software Version
            response = self._send_kwp_command(KWP_READ_ECU_IDENTIFICATION, [0x94])  # SW Version
            if response and response[0] == KWP_READ_ECU_IDENTIFICATION + POSITIVE_RESPONSE:
                self.sw_version = self._decode_ident_string(response[2:])
                if self.sw_version:
                    ecu_info['sw_version'] = self.sw_version
                
            # Read Hardware Version
            response = self._send_kwp_command(KWP_READ_ECU_IDENTIFICATION, [0x93])  # HW Version
            if response and response[0] == KWP_READ_ECU_IDENTIFICATION + POSITIVE_RESPONSE:
                self.hw_version = self._decode_ident_string(response[2:])
                if self.hw_version:
                    ecu_info['hw_version'] = self.hw_version
                
        else:  # UDS
            # VIN is usually readable in the default session.
            self.vin = self._read_uds_did_first([0xF190], "VIN")
            if self.vin:
                ecu_info["vin"] = self.vin

            entered_extended = False
            try:
                if self._enter_diagnostic_session(SESSION_EXTENDED):
                    entered_extended = True
                    time.sleep(0.15)
                    logger.info("Reading ECU identification DIDs in extended session...")

                    if not self.vin:
                        self.vin = self._read_uds_did_first([0xF190], "VIN")
                        if self.vin:
                            ecu_info["vin"] = self.vin

                    self.hw_version = self._read_uds_did_first(
                        [0xF191, 0xF192],
                        "hardware number",
                    )
                    self.sw_version = self._read_uds_did_first(
                        [0xF189, 0xF195, 0xF193],
                        "software version",
                    )
                    bmw_part = self._read_uds_did_first([0xF187], "BMW part number")
                    bmw_sw = self._read_uds_did_first([0xF188], "BMW software number")
                    supplier_sw = self._read_uds_did_first([0xF18A], "supplier software number")
                    system_name = self._read_uds_did_first([0xF197], "system name")
                    sgbd_index = self._read_uds_did_first([0xF150], "SGBD index")
                    odx_id = self._read_uds_did_first([0xF19E], "ODX identifier")
                    serial_no = self._read_uds_did_first([0xF18C], "ECU serial number")
                    mfg_data = self._read_uds_did_first([0xF18B], "ECU manufacturing data")

                    svk_info = self._read_bmw_svk_identification()
                    self.svk_info = dict(svk_info)
                    ecu_info["svk"] = dict(svk_info)
                    if svk_info.get("swfk_version"):
                        ecu_info["swfk_version"] = svk_info["swfk_version"]
                    if svk_info.get("swfl_version"):
                        ecu_info["swfl_version"] = svk_info["swfl_version"]
                    if svk_info.get("bootloader"):
                        ecu_info["bootloader"] = svk_info["bootloader"]
                    if not self.hw_version and svk_info.get("hw_version"):
                        self.hw_version = svk_info["hw_version"]
                    if not self.sw_version and svk_info.get("sw_version"):
                        self.sw_version = svk_info["sw_version"]

                    self.ecu_id = (
                        bmw_part
                        or svk_info.get("bmw_part")
                        or bmw_sw
                        or supplier_sw
                        or system_name
                        or serial_no
                    )
                    if self.ecu_id:
                        ecu_info["ecu_id"] = self.ecu_id
                    if self.sw_version:
                        ecu_info["sw_version"] = self.sw_version
                    if self.hw_version:
                        ecu_info["hw_version"] = self.hw_version
                    if system_name:
                        ecu_info["system_name"] = system_name
                    if sgbd_index:
                        ecu_info["sgbd_index"] = sgbd_index
                    if odx_id:
                        ecu_info["odx_id"] = odx_id
                    if mfg_data:
                        ecu_info["mfg_data"] = mfg_data
                    if svk_info.get("ecu_family"):
                        ecu_info["ecu_family"] = svk_info["ecu_family"]
                else:
                    logger.warning(
                        "Could not enter extended diagnostic session for ECU identification; "
                        "trying default session DIDs"
                    )
                    self.ecu_id = self._read_uds_did_first(
                        [0xF187, 0xF188, 0xF18A, 0xF18C],
                    )
                    if self.ecu_id:
                        ecu_info["ecu_id"] = self.ecu_id
                    self.sw_version = self._read_uds_did_first([0xF189, 0xF193])
                    if self.sw_version:
                        ecu_info["sw_version"] = self.sw_version
                    self.hw_version = self._read_uds_did_first([0xF191, 0xF192])
                    if self.hw_version:
                        ecu_info["hw_version"] = self.hw_version
                    system_name = None
                    sgbd_index = None
            finally:
                if entered_extended:
                    self._enter_diagnostic_session(SESSION_DEFAULT)

            if not self.ecu_id:
                engine_type = self._read_bmw_ecu_ident(0x97)
                if engine_type:
                    self.ecu_id = engine_type
                    ecu_info["ecu_id"] = self.ecu_id
        
        # Determine ECU type from available identification data
        self.ecu_type = self._determine_ecu_type(
            self.ecu_id or "",
            sw_version=self.sw_version,
            hw_version=self.hw_version,
            system_name=ecu_info.get("system_name"),
            sgbd_index=ecu_info.get("sgbd_index"),
            odx_id=ecu_info.get("odx_id"),
            ecu_family=ecu_info.get("ecu_family"),
            svk_info=self.svk_info,
        )
        ecu_info['ecu_type'] = self.ecu_type
        self.ecu_memory_map = self._get_memory_map(self.ecu_type)

        if (self.ecu_type or "").upper().startswith("MEVD17"):
            self.security_wave = classify_mevd_security(
                self.svk_info,
                boot_control=ecu_info.get("boot_control"),
                manufacturing_date=ecu_info.get("mfg_data"),
            )
            ecu_info["security_wave"] = self.security_wave
            ecu_info["wave1_obd_flash"] = self.security_wave == "Wave1"
            
        # Check if we're in bootloader mode
        self.in_bootloader = self._check_bootloader_mode()
        ecu_info['in_bootloader'] = self.in_bootloader
        
        logger.info(f"ECU Info: VIN={self.vin}, ECU ID={self.ecu_id}, SW={self.sw_version}, HW={self.hw_version}")
        logger.info(f"ECU Type: {self.ecu_type}, Bootloader Mode: {self.in_bootloader}")
        
        return ecu_info
    
    def _default_ecu_type(self) -> str:
        """Fallback ECU type when identification strings are unavailable."""
        if self.interface in (self.INTERFACE_ENET, self.INTERFACE_ENET_CAN, self.INTERFACE_DOIP):
            if self.enet_target in FLASHABLE_HSFZ_TARGETS:
                # F-series DME over ENET is usually MEVD17.2 unless SVK proves MG1/MD1.
                return "MEVD17.2"
            return "MEVD17.2"
        return "MSD80"

    @staticmethod
    def _svk_token_id(value: Optional[str]) -> str:
        if not value:
            return ""
        token = value.strip().upper().replace(" ", "")
        return token.split("-", 1)[0]

    @staticmethod
    def _ecu_type_from_svk(svk_info: Optional[Dict[str, str]]) -> Optional[str]:
        """Infer ECU type from BMW SVK HW/SW/BTLD tokens."""
        if not svk_info:
            return None

        btld_id = BMWFlasher._svk_token_id(svk_info.get("bootloader"))
        swfl_id = BMWFlasher._svk_token_id(svk_info.get("swfl_version"))
        swfk_id = BMWFlasher._svk_token_id(svk_info.get("swfk_version"))
        hwel_id = BMWFlasher._svk_token_id(svk_info.get("hwel"))

        if btld_id in MG1_GEN2_BTLD_IDS:
            return "MG1"

        if btld_id in MEVD17_GEN1_BTLD_IDS:
            return "MEVD17.2"

        if detect_mevd_cal(b"", svk_info):
            return "MEVD17.2"

        btld_raw = svk_info.get("bootloader") or ""
        if btld_raw:
            _, btld_ver = split_svk_token(btld_raw)
            if btld_ver in GEN1_WAVE1_BTLD_VERSIONS or btld_ver in GEN1_WAVE2_BTLD_VERSIONS:
                return "MEVD17.2"

        for token in (swfl_id, swfk_id, hwel_id):
            if token in MEVD17_GEN1_SW_IDS or token.startswith("000030"):
                return "MEVD17.2"

        family = (svk_info.get("ecu_family") or "").upper()
        if family.startswith("MEVD17"):
            return "MEVD17.2"
        if family.startswith("MG1"):
            return "MG1"
        if family.startswith("MD1"):
            return "MD1"
        return None

    def _determine_ecu_type(
        self,
        ecu_id: str,
        sw_version: str = None,
        hw_version: str = None,
        system_name: str = None,
        sgbd_index: str = None,
        odx_id: str = None,
        ecu_family: str = None,
        svk_info: Optional[Dict[str, str]] = None,
    ) -> str:
        """Determine the ECU type from identification strings."""
        svk_info = svk_info or {}
        from_svk = self._ecu_type_from_svk(svk_info)
        if from_svk:
            logger.info(f"ECU type from SVK: {from_svk}")
            return from_svk

        combined = " ".join(
            part for part in (
                ecu_id, sw_version, hw_version, system_name, sgbd_index, odx_id, ecu_family,
            ) if part
        ).upper()

        if ecu_family:
            if ecu_family.startswith("MEVD17"):
                return "MEVD17.2"
            if ecu_family.startswith("MG1"):
                return "MG1"
            if ecu_family.startswith("MD1"):
                return "MD1"

        if combined:
            if "MEVD17" in combined:
                return "MEVD17.2"
            if re.search(r"\bMG1(C[PS][0-9A-Z]+)?\b", combined):
                return "MG1"
            if re.search(r"\bMD1(C[PS][0-9A-Z]+)?\b", combined):
                return "MD1"
            for candidate in ("MEVD17.2", "MSD81", "MSD80"):
                if candidate in combined:
                    return candidate
            for ecu_type in ECU_MEMORY_MAPS.keys():
                if ecu_type in combined:
                    return ecu_type
            if hw_version and re.match(r"^0281", hw_version):
                return "MG1"

        fallback = self._default_ecu_type()
        logger.warning(
            f"Could not determine ECU type from identification data "
            f"(ecu_id={ecu_id!r}); defaulting to {fallback}"
        )
        return fallback
    
    def _get_memory_map(self, ecu_type: str) -> Dict:
        """Get the memory map for the specified ECU type."""
        return ECU_MEMORY_MAPS.get(ecu_type, DEFAULT_MEMORY_MAP)
    
    def _classify_mevd_security(self) -> str:
        """Return Wave1/Wave2/Wave3 for the connected MEVD17 ECU."""
        if self.security_wave:
            return self.security_wave
        self.security_wave = classify_mevd_security(self.svk_info)
        return self.security_wave

    def _require_wave1_obd_cal_flash(self) -> None:
        """Raise if this ECU cannot use the Wave1 OBD cal flash path."""
        if self._is_authenticated_flash_ecu():
            raise RuntimeError(self._bench_workflow_message())
        if not (self.ecu_type or "").upper().startswith("MEVD17"):
            raise RuntimeError(
                f"Cal-only flash is supported for MEVD17.2 ECUs only (detected: {self.ecu_type})"
            )
        wave = self._classify_mevd_security()
        if wave != "Wave1":
            raise RuntimeError(
                f"{wave} security detected — OBD cal patch/flash requires Wave1.\n\n"
                "Your DME needs a bench unlock (Wave2) or ship-to-unlock service (Wave3) "
                "before custom map flashing is possible."
            )

    def _wave1_cal_flash_message(self) -> str:
        return (
            "Wave1 MEVD17.2 cal patch/flash over OBD.\n\n"
            "Ensure ignition ON, engine OFF, Park, stable 12V+ charger connected.\n"
            "First flash applies the cal unlock patch; subsequent flashes can load custom maps."
        )

    def _get_cal_sector(self) -> Dict:
        if not self.ecu_memory_map:
            self.ecu_memory_map = self._get_memory_map(self.ecu_type)
        for sector in self.ecu_memory_map.get("sectors", []):
            if sector.get("name") == "Calibration":
                return sector
        return {
            "name": "Calibration",
            "start": self.ecu_memory_map.get("cal_start", MEVD17_CAL_START),
            "size": self.ecu_memory_map.get("cal_size", MEVD17_CAL_SIZE),
            "protected": False,
        }

    def read_cal_sector(self, progress_callback: Callable = None) -> bytes:
        """Read the calibration sector from the ECU."""
        if not self.connected and not self.connect():
            raise ConnectionError("Could not connect to ECU")
        if not self.vin:
            self.read_ecu_info()

        if not self.ecu_memory_map:
            self.ecu_memory_map = self._get_memory_map(self.ecu_type)

        sector = self._get_cal_sector()
        sector_start = sector["start"]
        sector_size = sector["size"]
        cal_data = bytearray()

        readonly_ok = self._probe_readonly_backup()
        if not readonly_ok:
            if self.session_type != SESSION_PROGRAMMING and not self.enter_programming_session(for_flash=False):
                raise RuntimeError("Could not enter programming session to read cal sector")
            if self.security_level < SECURITY_LEVEL_PROGRAMMING and not self.security_access():
                raise RuntimeError("Could not get security access to read cal sector")

        block_size = min(self.ecu_memory_map.get("transfer_size", 0x800), 0x1000)
        for offset in range(0, sector_size, block_size):
            address = sector_start + offset
            size = min(block_size, sector_size - offset)
            block = self._read_memory(address, size)
            if not block:
                raise RuntimeError(f"Failed to read cal memory at 0x{address:X}")
            cal_data.extend(block)
            if progress_callback:
                progress_callback((offset + size) / sector_size * 100)

        logger.info(f"Read cal sector: {len(cal_data)} bytes from 0x{sector_start:X}")
        return bytes(cal_data)

    def _run_programming_integrity_check(self) -> bool:
        """Run BMW check programming integrity routine after cal write."""
        routine_control_type = 0x01
        routine_id_bytes = ROUTINE_CHECK_PROGRAMMING_INTEGRITY.to_bytes(2, byteorder="big")
        response = self._send_uds_command(
            UDS_ROUTINE_CONTROL,
            [routine_control_type] + list(routine_id_bytes),
        )
        if response and response[0] == UDS_ROUTINE_CONTROL + POSITIVE_RESPONSE:
            logger.info("Programming integrity check routine accepted")
            return True
        logger.warning("Programming integrity check routine not accepted (may be optional)")
        return False

    def flash_cal_only(
        self,
        flash_file: str,
        progress_callback: Callable = None,
        *,
        cal_data: bytes = None,
    ) -> bool:
        """Partial flash: write calibration sector only."""
        self._require_wave1_obd_cal_flash()

        if not self.connected and not self.connect():
            raise ConnectionError("Could not connect to ECU")

        if not self.vin or not self.ecu_type:
            self.read_ecu_info()

        if not self.ecu_memory_map:
            self.ecu_memory_map = self._get_memory_map(self.ecu_type)

        if self.session_type != SESSION_PROGRAMMING and not self.enter_programming_session():
            raise RuntimeError("Could not enter programming session for cal flash")

        if self.security_level < SECURITY_LEVEL_PROGRAMMING and not self.security_access():
            raise RuntimeError("Could not get security access for cal flash")

        if cal_data is None:
            with open(flash_file, "rb") as f:
                raw = f.read()
            if len(raw) > MEVD17_CAL_SIZE:
                cal_data = extract_cal_from_full_flash(raw)
            else:
                cal_data = raw

        sector = self._get_cal_sector()
        sector_start = sector["start"]
        sector_size = sector["size"]

        if len(cal_data) > sector_size:
            raise ValueError(
                f"Cal data too large: {len(cal_data)} bytes, max: {sector_size} bytes"
            )
        if len(cal_data) < sector_size:
            cal_data = cal_data + b"\xFF" * (sector_size - len(cal_data))

        logger.info(
            f"Starting partial cal flash ({len(cal_data) / 1024:.1f} KB) at 0x{sector_start:X}"
        )

        if self.ecu_memory_map.get("erase_required", True):
            if not self._erase_memory_sector(sector_start, sector_size):
                raise RuntimeError("Failed to erase calibration sector")

        block_size = self.ecu_memory_map.get("transfer_size", 0x800)
        bytes_written = 0
        for offset in range(0, len(cal_data), block_size):
            address = sector_start + offset
            block = cal_data[offset : offset + block_size]
            if not self._write_memory(address, block):
                raise RuntimeError(f"Failed to write cal block at 0x{address:X}")
            bytes_written += len(block)
            if progress_callback:
                progress_callback(bytes_written / len(cal_data) * 100)
            if offset % 0x10000 == 0 and offset > 0:
                self._send_uds_command(UDS_TESTER_PRESENT, [0x00])

        self._run_programming_integrity_check()
        logger.info("Partial cal flash completed successfully")
        return True

    def flash_cal_patch(
        self,
        stock_cal_path: str = None,
        progress_callback: Callable = None,
    ) -> bool:
        """Read/patch stock cal and partial-flash the unlock patch (Wave1)."""
        self._require_wave1_obd_cal_flash()

        if not self.connected and not self.connect():
            raise ConnectionError("Could not connect to ECU")

        if not self.svk_info:
            self.read_ecu_info()

        profile = detect_mevd_cal(b"", self.svk_info)
        if not profile:
            swfk = (self.svk_info or {}).get("swfk_version", "unknown")
            raise RuntimeError(
                "No cal patch profile matches this ECU SVK "
                f"(swfk_version={swfk!r}). "
                "Expected SWFK 0000437F-030.005.011 or add rules to bmw_mevd_cal_patcher.py"
            )

        if not profile.signature_patches and not profile.fixed_patches:
            raise RuntimeError(
                f"Cal profile matched ({profile.ecu.name}) but no patch rules are configured.\n\n"
                "Add reference files to derive unlock bytes:\n"
                "  cal_refs/stock.bin    — stock cal read (512 KB or full 2 MB flash)\n"
                "  cal_refs/patched.bin  — unlocked/patched cal for the same SWFK\n\n"
                "Restart RFTX after adding both files, or contact RFTX-TUNING for a "
                "pre-built patch for SWFK 0000437F-030.005.011."
            )

        if stock_cal_path and os.path.isfile(stock_cal_path):
            with open(stock_cal_path, "rb") as f:
                stock_data = f.read()
            logger.info(f"Using stock cal file: {stock_cal_path}")
        else:
            logger.info("Reading cal sector from ECU...")
            stock_data = self.read_cal_sector(
                lambda p: progress_callback(p * 0.3) if progress_callback else None
            )

        patched_data, patch_logs = patch_cal(stock_data, profile, is_full_flash=False)
        for line in patch_logs:
            logger.info(f"  Cal patch: {line}")

        if patched_data == stock_data:
            raise RuntimeError(
                "Cal patch produced no changes — patch rules did not modify the cal image.\n\n"
                "Verify cal_refs/stock.bin and cal_refs/patched.bin match SWFK "
                "0000437F-030.005.011, then restart RFTX."
            )

        return self.flash_cal_only(
            flash_file="",
            progress_callback=(
                lambda p: progress_callback(30 + p * 0.7) if progress_callback else None
            ),
            cal_data=patched_data,
        )

    def _check_bootloader_mode(self) -> bool:
        """Check if the ECU is in bootloader mode."""
        # Different ECUs have different ways to check bootloader mode
        # This is a simplified implementation
        
        if self.protocol == "KWP2000":
            # In KWP2000, we can check by reading a specific local ID
            response = self._send_kwp_command(KWP_READ_DATA_BY_LOCAL_ID, [0x01])  # Status
            if response and response[0] == KWP_READ_DATA_BY_LOCAL_ID + POSITIVE_RESPONSE:
                # Check status byte (this is ECU-specific)
                if len(response) > 2 and (response[2] & 0x80):  # Bit 7 set = bootloader
                    return True
        else:  # UDS
            # In UDS, we can check by reading a specific DID
            response = self._send_uds_command(UDS_READ_DATA_BY_IDENTIFIER, [0xF1, 0x80])  # Boot Software ID
            if response and response[0] == UDS_READ_DATA_BY_IDENTIFIER + POSITIVE_RESPONSE:
                # If we can read the boot software ID, we're likely in bootloader mode
                return True
                
        # If we can't determine, assume we're not in bootloader mode
        return False

    def _hsfz_target_name(self) -> str:
        for name, addr in HSFZ_ECU_TARGETS.items():
            if addr == self.enet_target:
                return name
        return f"0x{self.enet_target:02X}"

    def _is_flashable_target(self) -> bool:
        if self.interface != self.INTERFACE_ENET:
            return True
        return self.enet_target in FLASHABLE_HSFZ_TARGETS

    def _is_authenticated_flash_ecu(self) -> bool:
        """True for ECUs that require signed/authenticated flashing (no OBD seed/key).

        Bosch MG1/MD1 generations (BMW B/S-series engines, F/G platforms) use
        signature-checked flash and do not expose classic UDS security access over
        OBD — they are flashed via authenticated containers or bench/boot mode.
        """
        return (self.ecu_type or "").upper() in ("MG1", "MD1")

    def _bench_workflow_message(self) -> str:
        return (
            f"{self.ecu_type} OBD programming over ENET — COMING SOON in RFTX.\n\n"
            f"{self.ecu_type} is an authentication-protected Bosch ECU. Full reprogramming "
            "over OBD/UDS is not available yet because this ECU does not expose classic "
            "security access (0x27) and flash content is signature-checked.\n\n"
            "Available now — use the iROM Patcher tab in RFTX:\n"
            "  1. Read the ECU on a bench in boot mode (BSL) to get the full BIN.\n"
            "  2. Open the iROM Patcher tab and patch the BIN (unlock + OBD bypass).\n"
            "  3. Write the patched BIN back via your bench/boot-mode tool.\n\n"
            "USE AT YOUR OWN RISK. Incorrect patching or flashing can brick your ECU."
        )

    @staticmethod
    def _describe_nrc(nrc: int) -> str:
        return NRC_DESCRIPTIONS.get(nrc, f"NRC=0x{nrc:02X}")

    def _enter_diagnostic_session(self, session: int) -> bool:
        """Switch to the requested diagnostic session."""
        if self.protocol == "KWP2000":
            kwp_sessions = {
                SESSION_DEFAULT: 0x81,
                SESSION_EXTENDED: 0x83,
                SESSION_PROGRAMMING: 0x85,
            }
            sub_function = kwp_sessions.get(session)
            if sub_function is None:
                return False
            response = self._send_kwp_command(KWP_START_DIAGNOSTIC_SESSION, [sub_function])
            if response and response[0] == KWP_START_DIAGNOSTIC_SESSION + POSITIVE_RESPONSE:
                self.session_type = session
                return True
            return False

        response = self._send_uds_command(UDS_DIAGNOSTIC_SESSION_CONTROL, [session])
        if response and response[0] == UDS_DIAGNOSTIC_SESSION_CONTROL + POSITIVE_RESPONSE:
            self.session_type = session
            return True
        if response and len(response) >= 3 and response[0] == NEGATIVE_RESPONSE:
            nrc = response[2]
            logger.warning(
                f"Failed to enter session 0x{session:02X}: {self._describe_nrc(nrc)}"
            )
        return False

    @staticmethod
    def _decode_precondition_status(status: int) -> str:
        if status == 0x00:
            return "all preconditions met"
        failed = [
            description
            for bit, description in BMW_PRECONDITION_STATUS_BITS.items()
            if status & bit
        ]
        if failed:
            return "; ".join(failed)
        return f"unknown precondition code 0x{status:02X}"

    def _set_hsfz_target(self, target: int) -> int:
        """Temporarily route HSFZ diagnostics to another ECU address."""
        previous = self.enet_target
        self.enet_target = target
        if self.hsfz:
            self.hsfz.target = target
        return previous

    def _activate_flash_mode_at_target(self, target_name: str) -> bool:
        """Run BMW PSdZ 'Goto FMA' flash-mode sequence on the current HSFZ target."""
        logger.info(f"Activating flash mode on {target_name}...")
        if not self._enter_diagnostic_session(SESSION_EXTENDED):
            logger.warning(f"Could not enter extended session on {target_name}")
            return False

        energy = self._read_uds_did_raw(BMW_DID_ENERGY_MODE)
        if energy is not None:
            logger.info(f"  energy mode (0x{BMW_DID_ENERGY_MODE:04X}): {energy.hex()}")

        if self._start_uds_routine(ROUTINE_SET_ENERGY_MODE, b"\x03") is None:
            logger.warning(f"  SetEnergyModeFlash (0x{ROUTINE_SET_ENERGY_MODE:04X}) not accepted")
        else:
            logger.info("  SetEnergyModeFlash OK")

        self._send_uds_command(UDS_CONTROL_DTC_SETTING, [0x02])
        self._send_uds_command(UDS_COMMUNICATION_CONTROL, [0x03, 0x01])

        if self._start_uds_routine(ROUTINE_SET_EXTENDED_MODE_FLASH, b"\x01") is None:
            logger.warning(
                f"  SetExtendedModeFlash (0x{ROUTINE_SET_EXTENDED_MODE_FLASH:04X}) not accepted"
            )
        else:
            logger.info("  SetExtendedModeFlash OK")

        energy = self._read_uds_did_raw(BMW_DID_ENERGY_MODE)
        if energy is not None:
            logger.info(f"  energy mode after FMA (0x{BMW_DID_ENERGY_MODE:04X}): {energy.hex()}")
        return True

    def _deactivate_flash_mode_at_target(self, target_name: str) -> None:
        """Return the current HSFZ target to normal energy/communication mode."""
        try:
            logger.info(f"Deactivating flash mode on {target_name}...")
            self._start_uds_routine(ROUTINE_SET_ENERGY_MODE, b"\x00")
            self._send_uds_command(UDS_COMMUNICATION_CONTROL, [0x00, 0x01])
            self._send_uds_command(UDS_CONTROL_DTC_SETTING, [0x01])
            self._enter_diagnostic_session(SESSION_DEFAULT)
        except Exception as exc:
            logger.warning(f"Could not fully deactivate flash mode on {target_name}: {exc}")

    def _prepare_gateway_for_flash(self) -> None:
        """Activate BMW gateway flash mode (required before DME programming session)."""
        if self.interface != self.INTERFACE_ENET or not self.hsfz:
            return

        gateway = HSFZ_ECU_TARGETS["ZGW (Gateway)"]
        previous = self._set_hsfz_target(gateway)
        previous_session = self.session_type
        try:
            logger.info(f"Preparing gateway for flash (HSFZ target 0x{gateway:02X})...")
            self._activate_flash_mode_at_target("gateway")

            status = self._start_uds_routine(ROUTINE_CHECK_PROGRAMMING_PRECONDITIONS)
            if status is None:
                logger.info("Gateway precondition routine not supported")
            else:
                result = status[0] if status else 0
                if result == 0x00:
                    logger.info("Gateway programming preconditions passed")
                else:
                    logger.warning(
                        f"Gateway precondition status 0x{result:02X}: "
                        f"{self._decode_precondition_status(result)}"
                    )
            # Leave gateway in extended flash mode — do not return to default session here.
        finally:
            self._set_hsfz_target(previous)
            self.session_type = previous_session

    def _disable_normal_communication(self) -> None:
        """Silence normal bus traffic during flash (can trigger dash faults)."""
        self._send_uds_command(UDS_COMMUNICATION_CONTROL, [0x03, 0x01])
        self._send_uds_command(UDS_CONTROL_DTC_SETTING, [0x02])

    def _restore_normal_communication(self) -> None:
        """Re-enable vehicle communication and return to default session."""
        if self.protocol != "UDS" or not self.connected:
            return
        try:
            logger.info("Restoring normal vehicle communication...")
            self._send_uds_command(UDS_COMMUNICATION_CONTROL, [0x00, 0x01])
            self._send_uds_command(UDS_CONTROL_DTC_SETTING, [0x01])
            self._enter_diagnostic_session(SESSION_DEFAULT)
        except Exception as e:
            logger.warning(f"Could not fully restore vehicle communication: {e}")

    def _start_uds_routine(self, routine_id: int, params: bytes = b"") -> Optional[bytes]:
        """Start a UDS routine and return the routine status record, if any."""
        data = [0x01, (routine_id >> 8) & 0xFF, routine_id & 0xFF] + list(params)
        response = self._send_uds_command(UDS_ROUTINE_CONTROL, data)
        if response and response[0] == UDS_ROUTINE_CONTROL + POSITIVE_RESPONSE:
            return response[4:] if len(response) > 4 else b""
        return None

    def _log_programming_preconditions(self) -> None:
        """Read and log vehicle state DIDs that gate programming session entry."""
        logger.info("Reading programming precondition signals...")
        precondition_dids = [
            (0xF405, "battery voltage"),
            (0xF40D, "vehicle speed"),
            (0xF40C, "engine RPM"),
            (0xF186, "active diagnostic session"),
        ]
        for did, name in precondition_dids:
            response = self._send_uds_command(
                UDS_READ_DATA_BY_IDENTIFIER,
                [(did >> 8) & 0xFF, did & 0xFF],
            )
            if response and response[0] == UDS_READ_DATA_BY_IDENTIFIER + POSITIVE_RESPONSE:
                logger.info(f"  {name} (0x{did:04X}): {response[3:].hex()}")
            else:
                logger.info(f"  {name} (0x{did:04X}): not available")

    def _run_programming_precondition_routine(self, retries: int = 3) -> Optional[int]:
        """Run BMW CheckProgrammingPreConditions routine (0x0203).

        The speed/RPM signals the routine checks are read off the bus and can be
        momentarily unavailable when the vehicle is freshly woken, so the routine
        is retried a few times before being treated as a hard failure.
        """
        logger.info("Running CheckProgrammingPreConditions routine (0x0203)...")
        result = None
        for attempt in range(1, retries + 1):
            status = self._start_uds_routine(ROUTINE_CHECK_PROGRAMMING_PRECONDITIONS)
            if status is None:
                logger.warning("Precondition routine 0x0203 not supported or rejected")
                return None
            result = status[0] if status else 0
            if result == 0x00:
                logger.info("Programming preconditions passed (routine 0x0203)")
                return result
            logger.warning(
                f"Programming preconditions not met (attempt {attempt}/{retries}, "
                f"status 0x{result:02X}): {self._decode_precondition_status(result)}"
            )
            if attempt < retries:
                time.sleep(0.5)
        logger.error(
            f"Programming preconditions FAILED (status 0x{result:02X}): "
            f"{self._decode_precondition_status(result)}. "
            "Ensure ignition is fully ON (kl.15) so all modules broadcast speed=0; "
            "engine OFF, transmission in P, vehicle stationary, charger connected."
        )
        return result

    def _write_programming_fingerprint(self) -> bool:
        """Write BMW programming fingerprint to DID 0xF101 (best effort)."""
        timestamp = time.strftime("%Y%m%d%H%M%S")
        payload = f"RFTX{timestamp}".encode("ascii")
        response = self._send_uds_command(
            UDS_WRITE_DATA_BY_IDENTIFIER,
            [0xF1, 0x01] + list(payload),
        )
        if response and response[0] == UDS_WRITE_DATA_BY_IDENTIFIER + POSITIVE_RESPONSE:
            logger.info("Programming fingerprint written to DID 0xF101")
            return True
        logger.info("Fingerprint write to 0xF101 not accepted (may require security access)")
        return False

    def _prepare_dme_flash_mode(self) -> None:
        """Enable DME-side BMW flash mode routines before programming session entry."""
        logger.info("Activating DME flash mode routines...")
        if self._start_uds_routine(ROUTINE_SET_EXTENDED_MODE_FLASH, b"\x01") is not None:
            logger.info("  DME SetExtendedModeFlash OK")
        else:
            logger.info("  DME SetExtendedModeFlash not supported")
        if self._start_uds_routine(ROUTINE_SET_FLASH_MODE) is not None:
            logger.info("  DME setFlashMode OK")
        else:
            logger.info("  DME setFlashMode not supported")
        extended = self._read_uds_did_raw(BMW_DID_EXTENDED_MODE)
        if extended is not None:
            logger.info(f"  DME extended mode (0x{BMW_DID_EXTENDED_MODE:04X}): {extended.hex()}")

    def _verify_gateway_flash_mode(self) -> None:
        """Log gateway energy/extended mode while preparing DME (debugging aid)."""
        if self.interface != self.INTERFACE_ENET or not self.hsfz:
            return
        gateway = HSFZ_ECU_TARGETS["ZGW (Gateway)"]
        previous = self._set_hsfz_target(gateway)
        try:
            energy = self._read_uds_did_raw(BMW_DID_ENERGY_MODE)
            extended = self._read_uds_did_raw(BMW_DID_EXTENDED_MODE)
            logger.info(
                "Gateway flash state: "
                f"energy=0x{energy.hex() if energy else 'n/a'}, "
                f"extended=0x{extended.hex() if extended else 'n/a'}"
            )
        finally:
            self._set_hsfz_target(previous)

    def _prepare_uds_programming(self, for_flash: bool = True) -> bool:
        """Run BMW UDS pre-programming steps in extended diagnostic session."""
        if self.interface == self.INTERFACE_ENET:
            self._prepare_gateway_for_flash()
            self._verify_gateway_flash_mode()

        # Do not return to default session — that cancels vehicle flash mode (FMA).
        if self.session_type != SESSION_EXTENDED:
            if not self._enter_diagnostic_session(SESSION_EXTENDED):
                logger.error("Failed to enter extended diagnostic session")
                return False
        logger.info("Entered extended diagnostic session")

        if for_flash:
            self._disable_normal_communication()

        logger.info("Trying security access in extended session (pre-programming)...")
        self._try_security_access_levels(UDS_PROGRAMMING_SECURITY_LEVELS)
        if for_flash:
            self._write_programming_fingerprint()

        self._log_programming_preconditions()
        precondition_status = self._run_programming_precondition_routine()
        if precondition_status not in (None, 0x00):
            logger.error(
                "Cannot enter programming session until vehicle preconditions pass. "
                "Fix the issues above, then retry."
            )
            return False

        self._prepare_dme_flash_mode()
        time.sleep(0.1)
        return True

    def _request_security_seed(self, request_sub: int) -> Optional[bytes]:
        """Request a security seed for the given sub-function level."""
        if self.protocol == "KWP2000":
            response = self._send_kwp_command(KWP_SECURITY_ACCESS, [request_sub])
            positive_sid = KWP_SECURITY_ACCESS + POSITIVE_RESPONSE
        else:
            response = self._send_uds_command(UDS_SECURITY_ACCESS, [request_sub])
            positive_sid = UDS_SECURITY_ACCESS + POSITIVE_RESPONSE

        if response and response[0] == positive_sid:
            return response[2:]
        if response and len(response) >= 3 and response[0] == NEGATIVE_RESPONSE:
            nrc = response[2]
            logger.info(
                f"Security seed level 0x{request_sub:02X} rejected: {self._describe_nrc(nrc)}"
            )
        else:
            logger.info(f"Security seed level 0x{request_sub:02X}: no valid response")
        return None

    def _try_security_access_levels(self, levels: List[int]) -> Optional[int]:
        """Try multiple security levels; return the first that unlocks."""
        for request_sub in levels:
            logger.info(f"Trying security access level 0x{request_sub:02X}...")
            if self._perform_security_access(request_sub):
                return request_sub
        return None

    def _perform_security_access(self, request_sub: int) -> bool:
        """Request seed and send key for the given security-access sub-function."""
        response_sub = request_sub + 1
        security_algorithm = self.ecu_memory_map.get("security_algorithm", "xor") if self.ecu_memory_map else "xor"
        seed_key_length = self.ecu_memory_map.get("seed_key_length", 4) if self.ecu_memory_map else 4

        seed_bytes = self._request_security_seed(request_sub)
        if not seed_bytes:
            return False

        if len(seed_bytes) < seed_key_length:
            seed_key_length = len(seed_bytes)
        seed = int.from_bytes(seed_bytes, byteorder="big")
        logger.info(f"Received seed: 0x{seed:X} ({seed_key_length} bytes)")

        key = self._calculate_key(seed, security_algorithm, access_level=request_sub)
        key_bytes = key.to_bytes(seed_key_length, byteorder="big")

        if self.protocol == "KWP2000":
            response = self._send_kwp_command(KWP_SECURITY_ACCESS, [response_sub] + list(key_bytes))
            positive_sid = KWP_SECURITY_ACCESS + POSITIVE_RESPONSE
        else:
            response = self._send_uds_command(UDS_SECURITY_ACCESS, [response_sub] + list(key_bytes))
            positive_sid = UDS_SECURITY_ACCESS + POSITIVE_RESPONSE

        if not response or response[0] != positive_sid:
            logger.error("Security access denied — seed/key algorithm may be incorrect for this ECU")
            return False

        self.security_level = max(self.security_level, request_sub)
        logger.info(f"Security access granted (level 0x{request_sub:02X})")
        return True
    
    def enter_programming_session(self, for_flash: bool = True) -> bool:
        """Enter programming session for flashing or backup."""
        if not self.connected and not self.connect():
            logger.error("Could not connect to ECU")
            return False

        if not self.ecu_memory_map:
            self.ecu_memory_map = self._get_memory_map(self.ecu_type or self._default_ecu_type())

        if not self._is_flashable_target():
            logger.error(
                f"HSFZ target {self._hsfz_target_name()} (0x{self.enet_target:02X}) "
                "does not support ECU flashing. Reconnect with DME (Engine) 0x12."
            )
            return False
            
        logger.info("Entering programming session...")
        
        if self.protocol == "KWP2000":
            if not self._enter_diagnostic_session(SESSION_PROGRAMMING):
                logger.error("Failed to enter programming session")
                return False
            logger.info("Entered KWP2000 programming session")
            return True

        comm_was_disabled = for_flash
        try:
            if not self._prepare_uds_programming(for_flash=for_flash):
                return False

            # Enter programming session immediately after preconditions pass.
            if not self._enter_diagnostic_session(SESSION_PROGRAMMING):
                logger.error(
                    "Failed to enter programming session (NRC 0x22 = conditions not correct). "
                    "Verify: ignition ON (kl.15), engine OFF, transmission in P/N, "
                    "vehicle stationary (0 km/h), battery charger connected (12V+). "
                    "Gateway flash mode must be active (SetEnergyModeFlash / SetExtendedModeFlash)."
                )
                return False

            logger.info("Entered UDS programming session")

            if self.security_level < SECURITY_LEVEL_PROGRAMMING:
                logger.info("Requesting security access in programming session...")
                unlocked = self._try_security_access_levels(UDS_PROGRAMMING_SECURITY_LEVELS)
                if unlocked is None:
                    logger.warning(
                        "Could not unlock security access in programming session. "
                        "Flash operations will likely fail without the correct Bosch seed/key algorithm."
                    )
            return True
        finally:
            if comm_was_disabled and self.session_type != SESSION_PROGRAMMING:
                self._restore_normal_communication()
    
    def security_access(self) -> bool:
        """Gain security access to the ECU for flashing."""
        if self.security_level >= SECURITY_LEVEL_PROGRAMMING:
            return True
            
        if not self.connected and not self.connect():
            logger.error("Could not connect to ECU")
            return False

        if not self.ecu_memory_map:
            self.ecu_memory_map = self._get_memory_map(self.ecu_type or self._default_ecu_type())

        if self.session_type != SESSION_PROGRAMMING:
            if not self.enter_programming_session():
                return False
            return self.security_level >= SECURITY_LEVEL_PROGRAMMING

        levels = UDS_PROGRAMMING_SECURITY_LEVELS if self.protocol == "UDS" else [0x01]
        logger.info("Requesting programming security access...")
        unlocked = self._try_security_access_levels(levels)
        if unlocked is None:
            return False

        self.security_level = SECURITY_LEVEL_PROGRAMMING
        return True
    
    def _calculate_key(
        self, seed: int, algorithm: str, access_level: int = 0x01
    ) -> int:
        """Calculate the security access key from the seed using the specified algorithm."""
        if algorithm == "xor":
            key = ((seed ^ 0x5A3C) + 0x7F1B) & 0xFFFFFFFF
            return key

        if algorithm == "mevd17":
            return mevd17_security_key(seed, access_level)

        if algorithm == "crc":
            key = seed
            for _ in range(32):
                if key & 0x80000000:
                    key = ((key << 1) ^ 0x4C11DB7) & 0xFFFFFFFF
                else:
                    key = (key << 1) & 0xFFFFFFFF
            return key

        logger.warning(f"Unknown security algorithm: {algorithm}, using default")
        return ((seed ^ 0xA35C) + 0xF12B) & 0xFFFFFFFF
    
    def backup_ecu(self, backup_path: str = None, progress_callback: Callable = None) -> str:
        """Backup the ECU to a file and return the filename."""
        if not self.connected and not self.connect():
            raise ConnectionError("Could not connect to ECU")
            
        # Get ECU info if we don't have it yet
        if not self.vin or not self.ecu_id:
            self.read_ecu_info()
            
        # Get memory map
        if not self.ecu_memory_map:
            self.ecu_memory_map = self._get_memory_map(self.ecu_type)
            
        # Preferred path: read memory directly in the extended session without a
        # programming session or security access. This probe is non-disruptive
        # (no gateway flash mode, no communication disable) so it won't trigger
        # dashboard faults.
        readonly_ok = self._probe_readonly_backup()

        if not readonly_ok:
            # For authentication-protected ECUs (MG1/MD1) the classic programming
            # path cannot work over OBD and only disrupts the vehicle (dash faults),
            # so stop here with bench guidance instead of running it.
            if self._is_authenticated_flash_ecu():
                self._restore_normal_communication()
                raise RuntimeError(self._bench_workflow_message())

            # Older ECUs (MEVD17/MSD): fall back to programming session + security.
            if self.session_type != SESSION_PROGRAMMING and not self.enter_programming_session(for_flash=False):
                raise RuntimeError("Could not enter programming session for backup")

            if self.security_level < SECURITY_LEVEL_PROGRAMMING and not self.security_access():
                raise RuntimeError(
                    "Could not get security access for backup. This ECU likely requires "
                    "the manufacturer seed/key (or bench/boot-mode access) that this tool "
                    "does not implement."
                )
            
        # Create a backup filename based on VIN and date
        if not backup_path:
            date_str = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_filename = f"BACKUP_{self.vin}_{self.ecu_type}_{date_str}.bin"
        else:
            backup_filename = backup_path
            
        logger.info(f"Starting ECU backup to {backup_filename}")
        
        # Open the backup file
        with open(backup_filename, 'wb') as backup_file:
            # Calculate total size for progress reporting
            total_size = sum(sector["size"] for sector in self.ecu_memory_map["sectors"])
            bytes_read = 0
            
            # Read each sector
            for sector in self.ecu_memory_map["sectors"]:
                sector_start = sector["start"]
                sector_size = sector["size"]
                sector_name = sector["name"]
                
                logger.info(f"Backing up sector: {sector_name} ({sector_size/1024:.1f} KB)")
                
                # Read the sector in blocks
                block_size = min(self.ecu_memory_map["transfer_size"], 0x1000)  # Max 4KB blocks
                for offset in range(0, sector_size, block_size):
                    address = sector_start + offset
                    size = min(block_size, sector_size - offset)
                    
                    # Read memory block
                    block_data = self._read_memory(address, size)
                    if not block_data:
                        raise RuntimeError(f"Failed to read memory at 0x{address:X}")
                        
                    # Write to backup file
                    backup_file.write(block_data)
                    
                    # Update progress
                    bytes_read += size
                    if progress_callback:
                        progress_callback(bytes_read / total_size * 100)
                        
                    # Send tester present to keep the session alive
                    if offset % 0x10000 == 0 and offset > 0:
                        if self.protocol == "UDS":
                            self._send_uds_command(UDS_TESTER_PRESENT, [0x00])
                        else:
                            self._send_kwp_command(KWP_TESTER_PRESENT, [0x00])
        
        logger.info(f"ECU backup completed: {backup_filename}")
        return backup_filename
    
    def _read_memory(self, address: int, size: int) -> Optional[bytes]:
        """Read memory from the ECU."""
        if self.protocol == "KWP2000":
            # KWP2000 read memory by address
            # Format: [address (4 bytes), size (1 byte)]
            addr_bytes = address.to_bytes(4, byteorder='big')
            response = self._send_kwp_command(KWP_READ_MEMORY_BY_ADDRESS, 
                                             list(addr_bytes) + [size])
            
            if not response or response[0] != KWP_READ_MEMORY_BY_ADDRESS + POSITIVE_RESPONSE:
                logger.error(f"Failed to read memory at 0x{address:X}")
                return None
                
            # Extract data (skip service ID and address)
            return response[6:]
            
        else:  # UDS
            data, _ = self._read_memory_by_address(address, size)
            if data is None:
                logger.error(f"Failed to read memory at 0x{address:X}")
            return data

    @staticmethod
    def _response_nrc(response: Optional[bytes]) -> Optional[int]:
        """Return the negative-response code from a UDS/KWP response, if any."""
        if response and len(response) >= 3 and response[0] == NEGATIVE_RESPONSE:
            return response[2]
        return None

    def _read_memory_by_address(
        self, address: int, size: int
    ) -> Tuple[Optional[bytes], Optional[int]]:
        """UDS ReadMemoryByAddress (0x23). Returns (data, nrc).

        Uses a correct addressAndLengthFormatIdentifier: high nibble = number of
        size bytes (2), low nibble = number of address bytes (4) -> 0x24.
        """
        alfid = 0x24
        addr_bytes = address.to_bytes(4, byteorder="big")
        size_bytes = size.to_bytes(2, byteorder="big")
        response = self._send_uds_command(
            UDS_READ_MEMORY_BY_ADDRESS,
            [alfid] + list(addr_bytes) + list(size_bytes),
        )
        if response and response[0] == UDS_READ_MEMORY_BY_ADDRESS + POSITIVE_RESPONSE:
            return bytes(response[1:]), None
        return None, self._response_nrc(response)

    def _probe_readonly_backup(self) -> bool:
        """Check whether memory can be read without a programming session/security.

        Some BMW ECUs allow ReadMemoryByAddress (0x23) in the extended diagnostic
        session. MG1/MD1 typically deny this (NRC 0x33/0x7F) because flash content
        is authentication-protected, in which case an OBD backup is not possible.
        Returns True if a small probe read succeeds.
        """
        if self.protocol != "UDS" or not self.ecu_memory_map:
            return False

        if self.session_type != SESSION_EXTENDED:
            if not self._enter_diagnostic_session(SESSION_EXTENDED):
                logger.info("Read-only probe: could not enter extended session")
                return False

        probe_addr = self.ecu_memory_map.get("flash_start", 0x800000)
        logger.info(
            f"Probing read-only memory access at 0x{probe_addr:X} "
            "(ReadMemoryByAddress 0x23, no security)..."
        )
        data, nrc = self._read_memory_by_address(probe_addr, 0x10)
        if data:
            logger.info("Read-only memory access available — backup can proceed without security")
            return True

        if nrc is not None:
            logger.info(
                f"Read-only memory access denied (NRC 0x{nrc:02X}: {self._describe_nrc(nrc)})"
            )
        else:
            logger.info("Read-only memory access not available (no valid response)")
        return False
    
    def flash_ecu(self, flash_file: str, progress_callback: Callable = None) -> bool:
        """Flash the ECU with the specified file."""
        if not self.connected and not self.connect():
            raise ConnectionError("Could not connect to ECU")
            
        # Get ECU info if we don't have it yet
        if not self.vin or not self.ecu_id:
            self.read_ecu_info()
            
        # Get memory map
        if not self.ecu_memory_map:
            self.ecu_memory_map = self._get_memory_map(self.ecu_type)
            
        # Authentication-protected ECUs (MG1/MD1) cannot be flashed over OBD and the
        # programming sequence only disrupts the vehicle — stop early with guidance.
        if self._is_authenticated_flash_ecu():
            raise RuntimeError(self._bench_workflow_message())

        # Make sure we're in programming session
        if self.session_type != SESSION_PROGRAMMING and not self.enter_programming_session():
            raise RuntimeError("Could not enter programming session for flashing")
            
        # Get security access if needed
        if self.security_level < SECURITY_LEVEL_PROGRAMMING and not self.security_access():
            raise RuntimeError("Could not get security access for flashing")
            
        logger.info(f"Starting ECU flash with file: {flash_file}")
        
        # Read the flash file
        with open(flash_file, 'rb') as f:
            flash_data = f.read()

        generation = detect_irom(flash_data)
        if generation:
            logger.info(f"iROM image detected: {generation}")
            for key, value in describe_irom(flash_data).items():
                if key != "generation" and value:
                    logger.info(f"  iROM {key}: {value}")
            patched_data, patch_logs = patch_irom(flash_data)
            for line in patch_logs:
                logger.info(f"  iROM patch: {line}")
            flash_data = patched_data
        else:
            logger.info("Not a recognized iROM image — flashing file as-is (no unlock patch applied)")
            
        # Verify file size
        if len(flash_data) > self.ecu_memory_map["flash_size"]:
            raise ValueError(f"Flash file too large: {len(flash_data)} bytes, max: {self.ecu_memory_map['flash_size']} bytes")
            
        # Calculate total size for progress reporting
        total_size = len(flash_data)
        bytes_written = 0
        
        # Flash each sector
        for sector in self.ecu_memory_map["sectors"]:
            sector_start = sector["start"]
            sector_size = sector["size"]
            sector_name = sector["name"]
            protected = sector.get("protected", False)
            
            # Skip protected sectors
            if protected:
                logger.info(f"Skipping protected sector: {sector_name}")
                continue
                
            # Calculate sector range in flash data
            data_start = sector_start - self.ecu_memory_map["flash_start"]
            data_end = data_start + sector_size
            
            # Skip if this sector is not in the flash data
            if data_start >= len(flash_data):
                logger.info(f"Skipping sector outside flash data: {sector_name}")
                continue
                
            # Get the data for this sector
            sector_data = flash_data[data_start:min(data_end, len(flash_data))]
            
            # If the sector data is smaller than the sector, pad with 0xFF
            if len(sector_data) < sector_size:
                sector_data += b'\xFF' * (sector_size - len(sector_data))
                
            logger.info(f"Flashing sector: {sector_name} ({len(sector_data)/1024:.1f} KB)")
            
            # Erase the sector first if required
            if self.ecu_memory_map.get("erase_required", True):
                if not self._erase_memory_sector(sector_start, sector_size):
                    raise RuntimeError(f"Failed to erase sector: {sector_name}")
                    
            # Flash the sector in blocks
            block_size = self.ecu_memory_map.get("transfer_size", 0x200)  # Default 512 bytes
            for offset in range(0, len(sector_data), block_size):
                address = sector_start + offset
                block = sector_data[offset:offset+block_size]
                
                # Write memory block
                if not self._write_memory(address, block):
                    raise RuntimeError(f"Failed to write memory at 0x{address:X}")
                    
                # Update progress
                bytes_written += len(block)
                if progress_callback:
                    progress_callback(bytes_written / total_size * 100)
                    
                # Send tester present to keep the session alive
                if offset % 0x10000 == 0 and offset > 0:
                    if self.protocol == "UDS":
                        self._send_uds_command(UDS_TESTER_PRESENT, [0x00])
                    else:
                        self._send_kwp_command(KWP_TESTER_PRESENT, [0x00])
        
        # Verify the flash
        logger.info("Verifying flash...")
        if not self._verify_flash(flash_data, progress_callback):
            raise RuntimeError("Flash verification failed")
            
        logger.info("ECU flash completed successfully")
        return True
    
    def _erase_memory_sector(self, address: int, size: int) -> bool:
        """Erase a memory sector in the ECU."""
        logger.info(f"Erasing memory sector at 0x{address:X}, size: 0x{size:X}")
        
        if self.protocol == "KWP2000":
            # KWP2000 typically uses a routine control for erasing
            # Format depends on the ECU, but typically: [routine ID (2 bytes), address (4 bytes), size (4 bytes)]
            routine_id = 0x00  # Erase routine
            addr_bytes = address.to_bytes(4, byteorder='big')
            size_bytes = size.to_bytes(4, byteorder='big')
            
            response = self._send_kwp_command(0x31, [routine_id] + list(addr_bytes) + list(size_bytes))
            if not response or response[0] != 0x31 + POSITIVE_RESPONSE:
                logger.error(f"Failed to erase memory sector at 0x{address:X}")
                return False
                
            return True
            
        else:  # UDS
            # UDS uses routine control for erasing
            # Format: [routine control type (1 byte), routine ID (2 bytes), parameters]
            routine_control_type = 0x01  # Start routine
            routine_id_bytes = ROUTINE_ERASE_MEMORY_SECTOR.to_bytes(2, byteorder='big')
            addr_bytes = address.to_bytes(4, byteorder='big')
            size_bytes = size.to_bytes(4, byteorder='big')
            
            response = self._send_uds_command(UDS_ROUTINE_CONTROL, 
                                             [routine_control_type] + list(routine_id_bytes) + 
                                             list(addr_bytes) + list(size_bytes))
            
            if not response or response[0] != UDS_ROUTINE_CONTROL + POSITIVE_RESPONSE:
                logger.error(f"Failed to erase memory sector at 0x{address:X}")
                return False
                
            return True
    
    def _write_memory(self, address: int, data: bytes) -> bool:
        """Write data to ECU memory."""
        if self.protocol == "KWP2000":
            # KWP2000 write memory by address
            # Format: [address (4 bytes), data]
            addr_bytes = address.to_bytes(4, byteorder='big')
            
            response = self._send_kwp_command(KWP_WRITE_MEMORY_BY_ADDRESS, 
                                             list(addr_bytes) + list(data))
            
            if not response or response[0] != KWP_WRITE_MEMORY_BY_ADDRESS + POSITIVE_RESPONSE:
                logger.error(f"Failed to write memory at 0x{address:X}")
                return False
                
            return True
            
        else:  # UDS
            # UDS has two methods: write memory by address or request download + transfer data
            # We'll use request download + transfer data for larger blocks
            
            # Request download
            # Format: [data format (1 byte), address format (1 byte), address (variable), size format (1 byte), size (variable)]
            data_format = 0x00  # Default format
            addr_format = 0x24  # 4 bytes
            addr_bytes = address.to_bytes(4, byteorder='big')
            size_format = 0x24  # 4 bytes
            size_bytes = len(data).to_bytes(4, byteorder='big')
            
            response = self._send_uds_command(UDS_REQUEST_DOWNLOAD, 
                                             [data_format, addr_format] + list(addr_bytes) + 
                                             [size_format] + list(size_bytes))
            
            if not response or response[0] != UDS_REQUEST_DOWNLOAD + POSITIVE_RESPONSE:
                logger.error(f"Failed to request download at 0x{address:X}")
                return False
                
            # Extract max block size and block sequence counter
            max_block_size = 0
            if len(response) >= 3:
                max_block_size = int.from_bytes(response[2:], byteorder='big')
                
            # Use the smaller of our block size and the ECU's max block size
            block_size = min(len(data), max_block_size if max_block_size > 0 else len(data))
            
            # Transfer data
            # Format: [block sequence counter (1 byte), data]
            block_sequence_counter = 1
            
            for i in range(0, len(data), block_size):
                block = data[i:i+block_size]
                
                response = self._send_uds_command(UDS_TRANSFER_DATA, 
                                                [block_sequence_counter] + list(block))
                
                if not response or response[0] != UDS_TRANSFER_DATA + POSITIVE_RESPONSE:
                    logger.error(f"Failed to transfer data block {block_sequence_counter} at 0x{address+i:X}")
                    return False
                    
                block_sequence_counter = (block_sequence_counter + 1) & 0xFF
                
            # Request transfer exit
            response = self._send_uds_command(UDS_REQUEST_TRANSFER_EXIT, [])
            
            if not response or response[0] != UDS_REQUEST_TRANSFER_EXIT + POSITIVE_RESPONSE:
                logger.error("Failed to exit transfer")
                return False
                
            return True
    
    def _verify_flash(self, flash_data: bytes, progress_callback: Callable = None) -> bool:
        """Verify that the ECU flash matches the provided data."""
        # Calculate total size for progress reporting
        total_size = len(flash_data)
        bytes_verified = 0
        
        # Verify each sector
        for sector in self.ecu_memory_map["sectors"]:
            sector_start = sector["start"]
            sector_size = sector["size"]
            sector_name = sector["name"]
            protected = sector.get("protected", False)
            
            # Skip protected sectors
            if protected:
                logger.info(f"Skipping verification of protected sector: {sector_name}")
                continue
                
            # Calculate sector range in flash data
            data_start = sector_start - self.ecu_memory_map["flash_start"]
            data_end = data_start + sector_size
            
            # Skip if this sector is not in the flash data
            if data_start >= len(flash_data):
                logger.info(f"Skipping verification of sector outside flash data: {sector_name}")
                continue
                
            # Get the data for this sector
            sector_data = flash_data[data_start:min(data_end, len(flash_data))]
            
            # If the sector data is smaller than the sector, pad with 0xFF
            if len(sector_data) < sector_size:
                sector_data += b'\xFF' * (sector_size - len(sector_data))
                
            logger.info(f"Verifying sector: {sector_name} ({len(sector_data)/1024:.1f} KB)")
            
            # Read and verify the sector in blocks
            block_size = min(self.ecu_memory_map.get("transfer_size", 0x200), 0x1000)  # Max 4KB blocks
            for offset in range(0, len(sector_data), block_size):
                address = sector_start + offset
                expected_block = sector_data[offset:offset+block_size]
                
                # Read memory block
                actual_block = self._read_memory(address, len(expected_block))
                if not actual_block:
                    logger.error(f"Failed to read memory at 0x{address:X} during verification")
                    return False
                    
                # Compare blocks
                if actual_block != expected_block:
                    logger.error(f"Verification failed at 0x{address:X}: data mismatch")
                    return False
                    
                # Update progress
                bytes_verified += len(expected_block)
                if progress_callback:
                    progress_callback(bytes_verified / total_size * 100)
                    
                # Send tester present to keep the session alive
                if offset % 0x10000 == 0 and offset > 0:
                    if self.protocol == "UDS":
                        self._send_uds_command(UDS_TESTER_PRESENT, [0x00])
                    else:
                        self._send_kwp_command(KWP_TESTER_PRESENT, [0x00])
        
        logger.info("Flash verification completed successfully")
        return True
    
    def reset_ecu(self) -> bool:
        """Reset the ECU."""
        logger.info("Resetting ECU...")
        
        if self.protocol == "KWP2000":
            self._send_kwp_command(KWP_ECU_RESET, [0x01])  # Hard reset
        else:  # UDS
            self._send_uds_command(UDS_ECU_RESET, [0x01])  # Hard reset
        self._mark_transport_lost()
        return True
    
    def read_dtcs(self) -> List[Dict]:
        """Read Diagnostic Trouble Codes (DTCs) from the ECU."""
        if not self.connected and not self.connect():
            raise ConnectionError("Could not connect to ECU")
            
        dtcs = []
        
        if self.protocol == "KWP2000":
            # KWP2000 read DTCs by status
            response = self._send_kwp_command(KWP_READ_DTC_BY_STATUS, [0x00])  # All DTCs
            if not response or response[0] != KWP_READ_DTC_BY_STATUS + POSITIVE_RESPONSE:
                logger.error("Failed to read DTCs")
                return dtcs
                
            # Parse DTCs
            # Format: [status byte, DTC high byte, DTC low byte] repeated
            for i in range(2, len(response), 3):
                if i + 2 < len(response):
                    status = response[i]
                    dtc_high = response[i+1]
                    dtc_low = response[i+2]
                    
                    dtc_code = (dtc_high << 8) | dtc_low
                    dtc_text = f"P{dtc_code:04X}"
                    
                    dtcs.append({
                        "code": dtc_code,
                        "text": dtc_text,
                        "status": status
                    })
                    
        else:  # UDS
            # UDS read DTCs
            response = self._send_uds_command(UDS_READ_DTC, [0x02, 0xFF])  # All DTCs
            if not response or response[0] != UDS_READ_DTC + POSITIVE_RESPONSE:
                logger.error("Failed to read DTCs")
                return dtcs
                
            # Parse DTCs
            # Format: [DTC high byte, DTC mid byte, DTC low byte, status byte] repeated
            for i in range(3, len(response), 4):
                if i + 3 < len(response):
                    dtc_high = response[i]
                    dtc_mid = response[i+1]
                    dtc_low = response[i+2]
                    status = response[i+3]
                    
                    dtc_code = (dtc_high << 16) | (dtc_mid << 8) | dtc_low
                    
                    # Convert to standard OBD-II format
                    if dtc_high & 0xC0 == 0x00:
                        dtc_type = "P"  # Powertrain
                    elif dtc_high & 0xC0 == 0x40:
                        dtc_type = "C"  # Chassis
                    elif dtc_high & 0xC0 == 0x80:
                        dtc_type = "B"  # Body
                    else:
                        dtc_type = "U"  # Network
                        
                    dtc_text = f"{dtc_type}{dtc_high & 0x3F:X}{dtc_mid:02X}{dtc_low:02X}"
                    
                    dtcs.append({
                        "code": dtc_code,
                        "text": dtc_text,
                        "status": status
                    })
                    
        logger.info(f"Read {len(dtcs)} DTCs from ECU")
        return dtcs
    
    def clear_dtcs(self) -> bool:
        """Clear Diagnostic Trouble Codes (DTCs) from the ECU."""
        if not self.connected and not self.connect():
            raise ConnectionError("Could not connect to ECU")
            
        logger.info("Clearing DTCs...")
        
        if self.protocol == "KWP2000":
            # KWP2000 clear DTCs
            response = self._send_kwp_command(KWP_CLEAR_DIAGNOSTIC_INFORMATION, [0xFF, 0xFF, 0xFF])  # All DTCs
            if not response or response[0] != KWP_CLEAR_DIAGNOSTIC_INFORMATION + POSITIVE_RESPONSE:
                logger.error("Failed to clear DTCs")
                return False
                
            logger.info("DTCs cleared successfully")
            return True
            
        else:  # UDS
            # UDS clear DTCs
            response = self._send_uds_command(UDS_CLEAR_DTC, [0xFF, 0xFF, 0xFF])  # All DTCs
            if not response or response[0] != UDS_CLEAR_DTC + POSITIVE_RESPONSE:
                logger.error("Failed to clear DTCs")
                return False
                
            logger.info("DTCs cleared successfully")
            return True
    
    def read_live_data(self, pids: List[int] = None) -> Dict:
        """Read live data parameters from the ECU."""
        if not self.connected and not self.connect():
            raise ConnectionError("Could not connect to ECU")
            
        # Default PIDs if none specified
        if not pids:
            pids = [0x0C, 0x0D, 0x0F, 0x10, 0x11, 0x0B]  # RPM, Speed, IAT, MAF, TPS, MAP
            
        data = {}
        
        if self.protocol == "KWP2000":
            # KWP2000 read data by local ID
            for pid in pids:
                response = self._send_kwp_command(KWP_READ_DATA_BY_LOCAL_ID, [pid])
                if response and response[0] == KWP_READ_DATA_BY_LOCAL_ID + POSITIVE_RESPONSE:
                    # Parse data based on PID
                    value = self._parse_live_data(pid, response[2:])
                    data[pid] = value
                    
        else:  # UDS
            # UDS read data by identifier
            for pid in pids:
                # Convert OBD-II PID to UDS DID (typically 0xF400 + PID)
                did = 0xF400 + pid
                did_bytes = did.to_bytes(2, byteorder='big')
                
                response = self._send_uds_command(UDS_READ_DATA_BY_IDENTIFIER, list(did_bytes))
                if response and response[0] == UDS_READ_DATA_BY_IDENTIFIER + POSITIVE_RESPONSE:
                    # Parse data based on PID
                    value = self._parse_live_data(pid, response[3:])
                    data[pid] = value
                    
        return data
    
    def _parse_live_data(self, pid: int, data: bytes) -> Any:
        """Parse live data based on PID."""
        if pid == 0x0C:  # RPM
            if len(data) >= 2:
                rpm = ((data[0] << 8) | data[1]) / 4
                return {"value": rpm, "unit": "RPM"}
                
        elif pid == 0x0D:  # Speed
            if len(data) >= 1:
                speed = data[0]
                return {"value": speed, "unit": "km/h"}
                
        elif pid == 0x0F:  # IAT (Intake Air Temperature)
            if len(data) >= 1:
                temp = data[0] - 40
                return {"value": temp, "unit": "°C"}
                
        elif pid == 0x10:  # MAF (Mass Air Flow)
            if len(data) >= 2:
                maf = ((data[0] << 8) | data[1]) / 100
                return {"value": maf, "unit": "g/s"}
                
        elif pid == 0x11:  # TPS (Throttle Position)
            if len(data) >= 1:
                tps = data[0] * 100 / 255
                return {"value": tps, "unit": "%"}
                
        elif pid == 0x0B:  # MAP (Manifold Absolute Pressure)
            if len(data) >= 1:
                map_value = data[0]
                return {"value": map_value, "unit": "kPa"}
                
        # Default case
        return {"value": data.hex(), "unit": "hex"}

def main():
    """Main function for command-line usage."""
    import argparse
    parser = argparse.ArgumentParser(description='BMW ECU Flasher Tool')
    parser.add_argument('--port', help='COM port (K+DCAN) or ENET host IP (ENET CAN tunnel)')
    parser.add_argument('--interface', choices=['k+dcan', 'enet', 'enet_can', 'doip'],
                        default='k+dcan', help='Communication interface (default: k+dcan)')
    parser.add_argument('--enet-host', default=HSFZ_DEFAULT_HOST,
                        help=f'ENET gateway IP address (default: {HSFZ_DEFAULT_HOST})')
    parser.add_argument('--enet-target', type=lambda x: int(x, 0), default=HSFZ_ECU_TARGETS["DME (Engine)"],
                        help='HSFZ target ECU address in hex (default: 0x12 for DME)')
    parser.add_argument('--discover-enet', action='store_true', help='Discover ENET gateways and exit')
    parser.add_argument('--info', action='store_true', help='Read ECU information')
    parser.add_argument('--backup', help='Backup ECU to specified file')
    parser.add_argument('--flash', help='Flash ECU with specified file')
    parser.add_argument('--dtcs', action='store_true', help='Read DTCs')
    parser.add_argument('--clear-dtcs', action='store_true', help='Clear DTCs')
    parser.add_argument('--live-data', action='store_true', help='Read live data')
    parser.add_argument('--flash-cal', metavar='FILE', help='Partial flash cal sector only (Wave1 MEVD17.2)')
    parser.add_argument('--flash-cal-patch', action='store_true', help='Read, patch, and flash cal unlock (Wave1)')
    parser.add_argument('--stock-cal', metavar='FILE', help='Stock cal file for --flash-cal-patch (optional)')
    
    args = parser.parse_args()
    
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler("rftx_flasher.log"),
            logging.StreamHandler()
        ]
    )
    
    flasher = BMWFlasher(
        port_name=args.port,
        interface=args.interface,
        enet_host=args.enet_host,
        enet_target=args.enet_target,
    )

    if args.discover_enet:
        hosts = flasher.find_enet_hosts()
        if hosts:
            print("Discovered ENET gateways:")
            for host in hosts:
                print(f"  {host}:{HSFZ_PORT}")
        else:
            print("No ENET gateways found on link-local network")
        return 0

    try:
        # Connect to ECU
        connect_kwargs = {}
        if args.interface == 'k+dcan':
            connect_kwargs['port_name'] = args.port
        elif args.interface == 'enet':
            connect_kwargs['enet_host'] = args.enet_host or args.port
            connect_kwargs['enet_target'] = args.enet_target
        elif args.interface == 'enet_can':
            connect_kwargs['port_name'] = args.enet_host if not args.port else args.port
        elif args.interface == 'doip':
            # DoIP auto-discovers; a non-default --enet-host is used if provided
            connect_kwargs['enet_host'] = args.enet_host

        if not flasher.connect(**connect_kwargs):
            logger.error("Failed to connect to ECU")
            return 1
            
        # Process commands
        if args.info:
            ecu_info = flasher.read_ecu_info()
            print("\nECU Information:")
            print(f"VIN: {ecu_info.get('vin', 'Unknown')}")
            print(f"ECU ID: {ecu_info.get('ecu_id', 'Unknown')}")
            print(f"Software Version: {ecu_info.get('sw_version', 'Unknown')}")
            print(f"Hardware Version: {ecu_info.get('hw_version', 'Unknown')}")
            print(f"ECU Type: {ecu_info.get('ecu_type', 'Unknown')}")
            print(f"Bootloader Mode: {ecu_info.get('in_bootloader', False)}")
            if ecu_info.get('security_wave'):
                print(f"Security Wave: {ecu_info.get('security_wave')}")
            if ecu_info.get('swfk_version'):
                print(f"SWFK: {ecu_info.get('swfk_version')}")
            
        elif args.flash_cal:
            def progress(percent):
                sys.stdout.write(f"\rCal flash progress: {percent:.1f}%")
                sys.stdout.flush()
            try:
                flasher.flash_cal_only(args.flash_cal, progress)
                print("\nCal flash completed successfully")
            finally:
                flasher.restore_vehicle_after_diagnostic()

        elif args.flash_cal_patch:
            def progress(percent):
                sys.stdout.write(f"\rCal patch flash progress: {percent:.1f}%")
                sys.stdout.flush()
            try:
                flasher.flash_cal_patch(args.stock_cal, progress)
                print("\nCal patch flash completed successfully")
            finally:
                flasher.restore_vehicle_after_diagnostic()

        elif args.backup:
            def progress(percent):
                sys.stdout.write(f"\rBackup progress: {percent:.1f}%")
                sys.stdout.flush()
                
            backup_file = flasher.backup_ecu(args.backup, progress)
            print(f"\nBackup completed: {backup_file}")
            
        elif args.flash:
            def progress(percent):
                sys.stdout.write(f"\rFlash progress: {percent:.1f}%")
                sys.stdout.flush()
                
            flasher.flash_ecu(args.flash, progress)
            print("\nFlash completed successfully")
            
        elif args.dtcs:
            dtcs = flasher.read_dtcs()
            print("\nDiagnostic Trouble Codes:")
            if not dtcs:
                print("No DTCs found")
            else:
                for dtc in dtcs:
                    status_str = bin(dtc['status'])[2:].zfill(8)
                    print(f"{dtc['text']} - Status: {status_str}")
                    
        elif args.clear_dtcs:
            if flasher.clear_dtcs():
                print("DTCs cleared successfully")
            else:
                print("Failed to clear DTCs")
                
        elif args.live_data:
            print("\nLive Data:")
            for _ in range(10):  # Read 10 samples
                data = flasher.read_live_data()
                print("\033[H\033[J")  # Clear screen
                for pid, value in data.items():
                    print(f"PID 0x{pid:02X}: {value['value']} {value['unit']}")
                time.sleep(0.5)
                
        elif args.reset:
            if flasher.reset_ecu():
                print("ECU reset command sent")
            else:
                print("Failed to reset ECU")
                
    except Exception as e:
        logger.error(f"Error: {str(e)}")
        return 1
        
    finally:
        # Disconnect
        flasher.disconnect()
        
    return 0

if __name__ == "__main__":
    sys.exit(main())