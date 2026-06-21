Place reference calibration binaries here to auto-derive Wave1 cal patch rules:

  stock.bin   — stock cal read (512 KB cal-only OR full 2 MB flash)
  patched.bin — known-good patched/unlocked cal for the same SWFK

For SWFK 0000437F-030.005.011, both files must match your ECU software version.
After adding both files, restart RFTX or re-import bmw_mevd_cal_patcher to load rules.
