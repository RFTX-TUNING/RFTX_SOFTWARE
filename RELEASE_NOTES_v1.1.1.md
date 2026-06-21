# RFTX TUNING — Release Notes v1.1.1

**Release date:** June 19, 2026  
**USE AT YOUR OWN RISK.** ECU flashing, diagnostic access, and iROM patching can permanently damage your vehicle, void warranties, and may violate local laws. You assume all responsibility.

---

## Highlights

- **M Sport UI theme** — subtle cyan-on-charcoal styling across the full GUI
- **Visual refresh** — header stripe, tab accents, buttons, panels, splash screen, Help/About content

---

## Changes

### User interface

- New `MSportTheme` palette: charcoal backgrounds with cyan accents (`#00C8E8`, `#5CE1FF`)
- Header updated with `///` motif and **M SPORT** badge
- Tabs, buttons, progress bar, text panels, and scrollbars aligned to the new theme
- Help and About tabs use matching accent colors
- Splash screen updated with M Sport branding

### No functional changes

- Flash, backup, iROM patcher, ENET, and MG1 **Coming Soon** behavior unchanged from v1.1

---

## Credits

| Contributor | Contribution |
|-------------|--------------|
| **RFTX-TUNING** | RFTX Software source code and original programming |
| **Chavezsd92** | ENET Mod |
| **Jtootie** | BMW IROM PATCHER (iROM unlock/OBD patch logic) |

---

## Upgrade

1. Replace `rftx_gui.py` (or pull the latest repository).
2. No new dependencies.
3. Run: `python rftx_gui.py`

---

## Contact

**RFTX-TUNING** — rftxtuning@gmail.com
