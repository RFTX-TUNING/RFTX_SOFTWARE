# RFTX TUNING – BMW ECU Flasher

**v1.1.1** — Free BMW ECU flashing and diagnostic tool with support for **K+DCAN** and **ENET** interfaces. Communicates with engine control units over CAN using ISO-TP (K+DCAN) or HSFZ over Ethernet (ENET).

> **Latest:** v1.1.1 — M Sport cyan UI theme. See [RELEASE_NOTES_v1.1.1.md](RELEASE_NOTES_v1.1.1.md).

> **USE AT YOUR OWN RISK.** ECU flashing, diagnostic access, and iROM patching can permanently damage your vehicle, void warranties, and may violate local laws. You assume all responsibility. Always keep backups and use stable 12V+ power during any operation.

## Credits

| Contributor | Contribution |
|-------------|--------------|
| **RFTX-TUNING** | RFTX Software source code and original programming |
| **Chavezsd92** | ENET Mod |
| **Jtootie** | BMW IROM PATCHER (iROM unlock/OBD patch logic) |

## Features

- Read ECU information (VIN, ECU ID, serial, SVK, ECU type)
- Flash calibration and firmware from `.bin` files (MEVD17.2, MSD80/81)
- **Cal Patcher** — Wave1 MEVD17.2 cal-section unlock patch + partial cal-only OBD flash
- **iROM Patcher** — offline unlock/OBD patch for bench workflow (Gen1/Gen2 iROM)
- Backup ECU memory to a file (where OBD read is supported)
- Read and clear diagnostic trouble codes (DTCs)
- ECU reset
- Automatic tune matching from a `tunes/` directory
- ENET gateway flash-mode (FMA) preparation for programming
- Graphical UI and command-line interface

## Supported ECUs

| ECU Type   | Protocol  | Interface     | OBD Flash | OBD Backup | iROM Patch (bench) |
|------------|-----------|---------------|-----------|------------|-------------------|
| MSD80      | KWP2000   | K+DCAN        | ✅        | ✅         | —                 |
| MSD81      | KWP2000   | K+DCAN        | ✅        | ✅         | —                 |
| MEVD17.2   | UDS       | K+DCAN / ENET | ✅ (Wave1 cal) | ✅         | If iROM image     |
| **MG1**    | UDS       | ENET          | **Coming Soon** | **Coming Soon** | ✅ |
| **MD1**    | UDS       | ENET          | **Coming Soon** | **Coming Soon** | ✅ |

E-series vehicles (MSD80/81) generally require a **K+DCAN** cable. F-series and newer platforms typically use an **ENET** cable connected to the OBD port.

### MG1 / MD1 (B48, B58, etc.) — Coming Soon

MG1 and MD1 ECUs use **authentication-protected flash** and do not expose classic UDS security access (`0x27`) over OBD. Full OBD programming over ENET is **coming in a future release**.

**Available now — bench + iROM workflow:**

1. Read the ECU on a **bench in boot mode (BSL)** to obtain the full `.bin`
2. Open the **iROM Patcher** tab in RFTX → **Select iROM .bin** → **Patch & Save**
3. Write the patched `.bin` back using your bench/boot-mode tool

The iROM Patcher applies unlock and OBD bypass patches based on **BMW IROM PATCHER by Jtootie**. This is an **offline binary patch**, not live UDS seed/key unlock.

### MEVD17.2 Wave1 — Cal Patcher (partial cal flash)

For **Wave1** Gen1 SPC MEVD17.2 DMEs (e.g. N55 with low-security BTLD `000.001.030`), RFTX supports:

1. **Offline:** load a stock cal `.bin` (512 KB cal-only or full 2 MB flash) → **Patch & Save**
2. **Online (Wave1 only):** connect via ENET to DME `0x12` → **Patch & Flash Cal** (reads cal, applies unlock patch, partial-flashes cal sector)
3. **Custom maps:** after unlock, use **Flash Cal Only** with your tune `.bin`

**Patch rules:** place `cal_refs/stock.bin` and `cal_refs/patched.bin` (same SWFK) to auto-derive patch bytes. Pre-registered profile: **SWFK 0000437F-030.005.011**.

Wave2/3 ECUs require bench unlock before custom map flashing.

## Hardware

### K+DCAN (Serial)

USB K+DCAN adapter connected to the vehicle OBD-II port. The tool opens a COM port at 500 kbps and sends raw CAN diagnostic frames (IDs `0x6F1` / `0x6F9`) with ISO-TP framing.

### ENET (HSFZ)

BMW ENET cable over Ethernet for **older F-series**. The vehicle gateway (ZGW/FEM) listens on **TCP port 6801** using the **HSFZ** protocol. Diagnostic messages are routed to CAN-bus ECUs through the gateway.

- Discovery uses a **UDP broadcast on port 6811** (vehicle identification)
- Default gateway IP: `169.254.5.77` (link-local; yours may differ)
- Select the target ECU address (default **DME** at `0x12`)

> **Important:** Flash and backup require **DME (Engine) 0x12**, not the gateway (0x10).

### ENET (DoIP)

BMW ENET cable for **newer F/G-series** that use standard **DoIP (ISO 13400)**. Discovery and diagnostics both use **port 13400**.

- Discovery uses a **UDP broadcast on port 13400** (vehicle identification)
- The vehicle IP and logical address are detected automatically — click **Discover**, or leave the IP blank to auto-discover on connect

### Discovery notes

- Click **Discover** in the GUI (scans both HSFZ and DoIP) or use `--discover-enet` on the CLI
- Requirements for ENET/DoIP: ENET cable connected, ignition **ON** (terminal 15), laptop NIC set to automatic/DHCP (link-local `169.254.x.x`), firewall allowing UDP `6811` / `13400`

### ENET CAN Tunnel

For CAN-over-Ethernet bridge devices that expose raw CAN frames over TCP (default port **6802**). Uses the same ISO-TP framing as K+DCAN.

## Requirements

- Python 3.8+
- Windows (primary target; may work on Linux/macOS with serial port support)

### Python packages

```bash
pip install pyserial PyQt5
```

## Installation

1. Clone or download this repository.
2. Install dependencies (see above).
3. Optional: create a `tunes/` folder and add `.bin` tune files or `.zip` tune packages with `tune_info.json` for automatic matching.

## Usage

### Graphical interface

```bash
python rftx_gui.py
```

1. Open the **Home** tab.
2. Choose an interface:
   - **K+DCAN (Serial)** — select your COM port
   - **ENET (HSFZ)** — enter gateway IP, pick **DME (Engine) 0x12**, or click **Discover**
   - **ENET (DoIP)** — newer F/G-series; click **Discover** to auto-detect
   - **ENET CAN Tunnel** — enter the bridge IP address
3. Click **Connect**. ECU info appears after a successful connection.
4. Use the **Flash**, **Cal Patcher**, **iROM Patcher**, **DTC**, **Settings**, **Logs**, **Help**, and **About** tabs.

#### Cal Patcher tab (Wave1 MEVD17.2)

1. Connect via ENET to **DME 0x12** and confirm SVK / Wave level on the Home tab.
2. **Offline:** **Select Cal .bin** → preview patch → **Patch & Save**
3. **Online (Wave1):** **Patch & Flash Cal** for the one-time unlock patch
4. **Flash Cal Only** to write custom tune map bins to the cal sector

#### iROM Patcher tab (no vehicle connection required)

1. Go to **iROM Patcher**.
2. Click **Select iROM .bin** and choose a bench-read flash image.
3. Review detection (Gen1/Gen2, engine, chassis) and patch preview.
4. Click **Patch & Save** to write an unlock/OBD-patched copy.
5. Flash the patched file using your bench/boot-mode tool.

#### Flash tab (MEVD17.2 / MSD — not MG1 OBD yet)

1. Connect to the ECU and go to **Flash**.
2. Select a compatible `.bin` file (iROM images are auto-detected and patched at flash time).
3. Confirm programming preconditions (ignition ON, engine OFF, Park, stationary, charger connected).
4. Click **Flash ECU** and monitor the progress bar.

### Command line

```bash
# Discover ENET gateways on the network
python RFTX_FLASHER.py --discover-enet

# Read ECU info via K+DCAN
python RFTX_FLASHER.py --interface k+dcan --port COM3 --info

# Read ECU info via ENET HSFZ (DME at 0x12)
python RFTX_FLASHER.py --interface enet --enet-host 169.254.5.77 --info

# Read ECU info via DoIP (auto-discovers the vehicle IP)
python RFTX_FLASHER.py --interface doip --info

# Flash a tune file (MEVD17.2 / MSD — not MG1 over OBD)
python RFTX_FLASHER.py --interface enet --enet-host 169.254.5.77 --flash tune.bin

# Wave1 MEVD17.2 partial cal flash
python RFTX_FLASHER.py --interface enet --flash-cal tune_cal.bin

# Wave1 cal unlock patch + flash (optional stock cal file)
python RFTX_FLASHER.py --interface enet --flash-cal-patch --stock-cal stock_cal.bin

# Backup ECU
python RFTX_FLASHER.py --interface k+dcan --port COM3 --backup backup.bin

# Read / clear DTCs
python RFTX_FLASHER.py --interface enet --dtcs
python RFTX_FLASHER.py --interface enet --clear-dtcs

# Reset ECU
python RFTX_FLASHER.py --interface k+dcan --port COM3 --reset
```

#### CLI options

| Option            | Description                                      |
|-------------------|--------------------------------------------------|
| `--interface`     | `k+dcan` (default), `enet`, `doip`, or `enet_can` |
| `--port`          | COM port (K+DCAN) or host IP (ENET CAN tunnel)   |
| `--enet-host`     | ENET gateway IP (default: `169.254.5.77`)      |
| `--enet-target`   | HSFZ ECU address in hex (default: `0x12` / DME)  |
| `--discover-enet` | Scan for ENET gateways and exit                  |
| `--info`          | Read ECU information                             |
| `--backup FILE`   | Backup ECU to file                               |
| `--flash FILE`    | Flash ECU from `.bin` file                       |
| `--flash-cal FILE`| Partial flash cal sector only (Wave1 MEVD17.2)   |
| `--flash-cal-patch` | Read, patch, and flash cal unlock (Wave1)      |
| `--stock-cal FILE` | Optional stock cal for `--flash-cal-patch`      |
| `--dtcs`          | Read DTCs                                        |
| `--clear-dtcs`    | Clear DTCs                                       |
| `--live-data`     | Read live data (10 samples)                      |
| `--reset`         | Reset ECU                                        |

## Project structure

```
RFTX_SOFTWARE/
├── RFTX_FLASHER.py    # Core flasher, transports, and CLI
├── rftx_gui.py        # PyQt5 graphical interface
├── bmw_irom_patcher.py # iROM unlock/OBD patch (based on Jtootie)
├── bmw_mevd_cal_patcher.py # Wave1 MEVD17.2 cal patch + checksum fixup
├── cal_refs/          # Optional stock+patched cal refs for patch derivation
├── tune_matcher.py    # Tune package matching logic
├── tunes/             # Optional tune files (not included)
├── RELEASE_NOTES_v1.1.1.md
└── README.md
```

Logs are written to `rftx_flasher.log` (CLI/core) and `RFTX.log` (GUI).

## Safety

- **USE AT YOUR OWN RISK** — incorrect flashing or patching can brick your ECU.
- Maintain a **stable 12 V+ power supply** during flashing (battery charger recommended).
- Do **not** disconnect the cable or turn off power while a flash is in progress.
- Always **back up** the original `.bin` before patching or flashing.
- Use tune files that match your ECU type and software version.
- For ENET: always target **DME 0x12** for flash/backup operations.
- Diagnostic sessions can trigger temporary dashboard warnings (chassis/drivetrain); turn ignition OFF, wait 30 seconds, and restart if warnings persist.
- ECU modification may void warranties or violate local regulations.

## Roadmap

- MG1/MD1 OBD cal flash over ENET
- Additional SWFK cal patch profiles beyond 0000437F
- PSdZData stock calibration matching from SVK
- ENET PCAP import for protocol analysis
- Expanded map definition support

## Contact

**RFTX-TUNING** — rftxtuning@gmail.com
**Mod Support** - jordan@sunsetprotocol.tech
