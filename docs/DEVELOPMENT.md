<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The PACKET/P Authors -->
# Building and developing

**Status, 2026-12-23:** on one BL-1, over Bluetooth only: the stock firmware was backed up, our firmware (now 0.1.2) was installed
from that backup, and the stock firmware was put back. Ours has the BLE KISS service, and keeps the stock programming service, AT
commands and name.

KISS works in both directions with a Baofeng DM-32UV running PACKET/P (2026-12-24).

**Auto-off** (new, for 0.3.0): it switches off after a time without a Bluetooth connection, 1 hour unless changed. `AT+AUTOOFF?` gives the
minutes, and `AT+AUTOOFF=` sets them to 10, 30, 60, 120, or 0 for never. An app that is connected keeps it on, even without traffic. The button
switches it on again.
Tested on a real BL-1 (2026-12-24): it switches off on time, stays on while an app is connected, starts the time again after a disconnect, and
keeps the setting when switched off and when updated.

**Not tested yet:** TIDRADIO's app with this firmware, a power cut while it writes, and any BL-1 other than this one, which has been opened. If an update goes wrong on an unopened unit, there may be no way back without opening it.

- [FINDINGS.md](FINDINGS.md): what was measured, which chips fit, and what is only a guess
- [RELEASING.md](RELEASING.md): how a version is released
- [PLAN.md](PLAN.md): the next steps, in order, and what not to do
- [STOCK-FIRMWARE.md](STOCK-FIRMWARE.md): the BL-1's pins and behaviour, read from the dump
- [STOCK-PROTOCOL.md](STOCK-PROTOCOL.md): how the stock firmware behaves (from
  [tidradio-bl1](https://github.com/PACKET-P/tidradio-bl1))

## Build

`./build.sh` builds the firmware in Docker, into `build/firmware`. The first run makes the toolchain image, with downloads.

## The web page

`web/` is a page for Chrome or Edge that backs up, installs, updates and restores over Web Bluetooth, and changes the name, baud rates and auto-off.
It works on the one BL-1 it was tried on (2026-12-23), and offers every release at
<https://packet-p.github.io/tidradio-bl1-kiss/>. To try it here, after `./build.sh`:

    web/build.sh                                  # build/web: the page and the firmware
    python3 -m http.server -d build/web 8000      # then open http://localhost:8000, or http://localhost:8000/?demo for the simulated BL-1

Web Bluetooth needs `localhost` or HTTPS. The page needs no server of its own, and sends nothing anywhere.
The built page contains compiled code from JieLi's SDK (Apache 2.0) and what that includes: see
[web/licences/NOTICE.txt](../web/licences/NOTICE.txt), which goes with it.

It uses [Bootstrap](https://getbootstrap.com) (MIT), kept in `web/vendor`. Its tests need Python's playwright with Chromium: `web/tests/run.py` (packages, protocol, broken updates) and `web/tests/ui.py` (the page).

## Tools

Only `bl1write.py`, `bleupdate.py` and `blestock.py` write to the flash, and only with `--commit`. Close other programs connected to the BL-1 first: it takes one connection.

| | |
|---|---|
| `tools/rcsp.py MAC` | log in to JieLi's RCSP service and send three read-only queries. It refuses every other opcode |
| `tools/decode_info.py FILE` | decode the device information in `rcsp.py`'s output |
| `tools/e1.py --test` | the login's calculation, and its self-test |
| `tools/windows/` | Bluetooth helpers for Windows: `scan`, `adv` (adverts), `gatt`, `read`, `at` (the BL-1's AT commands), `blei` (used by `rcsp.py`) |
| `tools/fetch-refs.sh` | fetch JieLi's SDK and jl-uboot-tool into `ref/`, at the commits used |
| `tools/bl1dump.py OUT_PREFIX` | read the whole flash twice over the board's header, through the bridge |
| `tools/bl1write.py` | write the flash: `test`, or `image` to load or restore a whole image. Only compares, without `--commit` |
| `tools/bridge-reset.sh` | reboot the bridge, needed before each dump or write |
| `tools/bl1led.py`, `ramtest/` | blink the two LED pins from the chip's RAM, to see which has the green LED. Doesn't write the flash |
| `tools/jlimage.py DUMP` | check a dump: list its files and verify their checksums |
| `bridge/` | the bridge's firmware for a Waveshare RP2350-PiZero, and the built `bl1bridge.uf2` |
| `build.sh` | build the firmware in Docker; `docker/` makes the toolchain image, `firmware/` is our code |
| `tools/blebackup.py MAC OUT.bin` | back up the whole flash over Bluetooth, from a BL-1 running this firmware (86 s) |
| `tools/mkufw.py` | make a unit's own update package, with this firmware or with the stock one from a backup |
| `tools/blestock.py`, `tools/mkbackup.py`, `loader/` | back up a BL-1 over Bluetooth whatever firmware it runs |
| `tools/bleupdate.py MAC FILE.ufw` | install a package over Bluetooth |
| `tools/mkflash.py` | make a whole flash image, to write over the header |
| `tools/re/` | disassemble the stock firmware and name its functions |
| `tests/hardware/` | checks on a real BL-1: against stock, the KISS service, broken updates, repeated updates |
| `web/`, `web/build.sh`, `web/tests/` | the web page, see above |
| `tests/run.sh` | test the dump and write scripts and the bridge's key code, without hardware; some need a dump or a build |

`at` can also change the BL-1's settings, if it is given a command that does.

## Back up, install, restore

    ./build.sh                                                            # build/firmware/jl_isd.ufw
    U=build/firmware/jl_isd.ufw
    tools/mkbackup.py $U READ.ufw                                         # a loader that can read the flash; holds no firmware
    tools/blestock.py MAC READ.ufw BACKUP.bin --commit                    # back up: about 2 minutes. The BL-1 now waits in the loader
    tools/jlimage.py BACKUP.bin                                           # all CRCs must be right. Keep this file, and keep it private
    tools/mkufw.py BACKUP.bin $U NEW.ufw                                  # this firmware, for this unit
    tools/bleupdate.py MAC NEW.ufw --commit --stage2                      # install: 20 seconds

To put stock back, or to leave the loader without changing the firmware, make the package with `--app` and a backup that has it:

    tools/mkufw.py BACKUP.bin $U OLD.ufw --app BACKUP.bin
    tools/bleupdate.py MAC OLD.ufw --commit                               # with --stage2 if the BL-1 is already in the loader

If something stops for good after the loader has started, repeat with `--stage2` (or `--loaded` for `blestock.py`): the BL-1 waits there, also
after being switched off and on. Its LED is dark then, and the button does nothing useful.

## Other tools

Build the helpers with the compiler that Windows ships, then probe from WSL (MAC is 12 hex digits, no colons):

    cd tools/windows && powershell.exe -ExecutionPolicy Bypass -File build.ps1 && chmod +x *.exe && cd ../..
    tools/windows/scan.exe
    python3 tools/rcsp.py MAC | tee logs/rcsp.txt
    python3 tools/decode_info.py logs/rcsp.txt

Dump the flash, once the header is checked and wired ([PLAN.md](PLAN.md), which also has the risk):

    tools/fetch-refs.sh jl-uboot-tool
    tools/bl1dump.py dumps/bl1 --ble MAC        # or without --ble, using the BL-1's button

The bridge's firmware is the one from [dm36-jieli-bt-tools](https://github.com/PACKET-P/dm36-jieli-bt-tools) with these changes:
it can reboot on command, it can send the download key for up to 255 seconds, until the chip takes it, and it no longer misses the chip's answer when the
chip starts listening right at the start of a key. To build it, put `pico_sdk_import.cmake` (Pico SDK 2.1.1) and
Pico-PIO-USB (`b186e36`) in `bridge/`, then with TinyUSB `ab719fa`:

    cmake -S bridge -B build -DPICO_SDK_PATH=... -DPICO_TINYUSB_PATH=... -DPICO_BOARD=pico2 -DPICO_PLATFORM=rp2350-arm-s
    make -C build

`logs/`, `dumps/`, `ref/`, `build/`, `*.bin` and `*.ufw` are in `.gitignore`: logs hold device addresses, dumps and packages hold
TIDRADIO's firmware or a unit's chip key.
