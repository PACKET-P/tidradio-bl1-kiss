<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The PACKET/P Authors -->
# Plan

**Goal:** put BLE KISS firmware on an unopened BL-1 from a web page, over Web Bluetooth, with no soldering. That means using
the stock firmware's own update service (JieLi's RCSP, service `AE00`). The opened, wired unit is for finding out whether that is
safe.

**Where it stands, 2026-12-23:** the firmware runs, and steps 1 to 8 are done except for the tests listed under 8. Step 9 works in
all three directions. Next is step 10, a backup of a stock unit over Bluetooth.

1. **Check the programming header with a meter.** *Done 2026-12-23, as expected:* `DM` to chip pin 11, `DP` to pin 12, `LDOIN`
   to pin 2, `GND` to pin 5.
2. *Done.* **Wire the RP2350 bridge to the header:** `DM` to GPIO 20, `DP` to GPIO 21, `GND` to GND. Use short wires with
   no resistors in line: on the DM-36, 1 kOhm stopped USB. Leave `BAT` and `LDOIN`
   alone: the BL-1 runs from its own battery, which stays connected. Load `bridge/bl1bridge.uf2` on the bridge: hold BOOTSEL
   while plugging it in, and copy the file to the drive that appears.
3. *Done: `BD19`, `MATCH`; `--ble` was enough.* **Enter the download mode and dump the flash twice**, with `tools/bl1dump.py`. It writes nothing to the flash. The bridge
   sends the key until the chip restarts and takes it. Ways to restart it, best first:
   - `--ble MAC`: `AT+RST` over Bluetooth, nothing to touch. This works.
   - without `--ble`: the BL-1's button, off and then on.
   - one battery lead off and on again, if neither works.

   The chip then names its family, which settles which chip it is. A family other than `BD19` or `BR25` stops the script there.
   It must end in `MATCH`. Keep the dumps private.

   **The risk:** a chip left in download mode won't start its firmware, and the battery keeps it there. The script asks it to
   restart at the end, but some loaders ignore that, and after an error it can't. Then hold the button for 10 seconds (not
   known to work), or take one battery lead off for a moment.
4. *Done, all CRCs match.* **Check the dump** with `tools/jlimage.py`.
5. *Done, `build.sh --example`.* **Build the SDK's example**, `apps/spp_and_le/examples/trans_data` for `bd19`, from the release the
   stock firmware used.
6. *Done:* **prove the way back, over the wires**: single sectors, then whole images (`tools/bl1write.py`). If a firmware doesn't
   answer `AT+RST`, the chip has to be restarted by lifting a battery lead.
7. *Done, [STOCK-FIRMWARE.md](STOCK-FIRMWARE.md).* **Find the BL-1's pins in the dump:** the radio's UART, the LEDs, the button.
8. *Written, version 0.1.1.* **The firmware:** BLE KISS, the stock `FF00` service, AT commands and name, and updates over
   Bluetooth. Still to test: KISS with a radio, the change to the KISS baud rate while a KISS app is connected, TIDRADIO's app, the
   button, and settings after a reset. aprs.fi's app finds it.
9. *Done, [FINDINGS.md](FINDINGS.md).* **Update over Bluetooth on the wired unit:** ours to ours, ours to stock, stock to ours. Still to do: cut the power
   while it writes. Breaking the link part way did no harm.
10. **Back up a stock unit over Bluetooth, and learn its chip key.** The stock firmware can't read out its flash. The idea: a
    package with only `ota.bin`, holding a small program of ours. It copies the 256 KiB in use to the empty upper half and
    restarts the stock firmware. This firmware can then read the copy. The chip key is needed before that, so
    the program has to report it, or do without.
11. **Settings and classic Bluetooth (SPP):** the KISS baud rate and name from a web page; SPP after BLE.
12. **The web page:** back up, install, restore. It must check that the unit is a BL-1 with known firmware (`AT+GMR`) before
    sending anything. Needs step 10, and more than one unit tested.

The BL-1 would only carry KISS: the radio has to speak it on its serial port, as PACKET/P does.
