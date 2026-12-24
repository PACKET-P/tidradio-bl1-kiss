<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The PACKET/P Authors -->
# Findings

One BL-1, 2026-12-23. After the dump it restarted and was advertising again.

**In short:** the chip is JieLi's AC632N family (`bd19`), most likely an AC6329C. The stock firmware is built on JieLi's own
`trans_data` example from the public AC63 SDK, release v2.3.0, with AT commands added. The flash is backed up.

## The flash dump

`tools/bl1dump.py --ble` worked first time: `AT+RST` over Bluetooth does restart the chip through its ROM, so neither the button
nor the battery was touched. The chip named itself `BD19` `UBOOT1.00`. Flash id `856013`, 512 KiB. Two passes of 12 s each were
identical, and every file in it matches its stored CRC16 (`tools/jlimage.py`). The restart command at the end returned status
3, but the chip did restart.

| Flash | What |
|---|---|
| `0x00000` | header, product `AC632N` |
| `0x000A0` | `uboot.boot`, 4831 bytes, loads at `0x2000` |
| `0x0137F` | `isd_config.ini`, 121 bytes: SPI `2_3_0_0`, UTTX `PA05`, UTRX `PP00`, RESET `PB01_2_0` |
| `0x01400` | application area, encrypted with a 16-bit chip key that `jlimage.py` finds: `app.bin` (147620 bytes), `cfg_tool.bin` (718 bytes) |
| `0x26900` | `VM`, settings |
| `0x3DF00` | `EXIF` |
| `0x3EF00` | `BTIF`: holds this unit's Bluetooth address |
| `0x3FF00` | `key_mac`, empty |
| `0x40000` | empty to the end: the image is laid out for 256 KiB |

Source paths left in `app.bin`, all under `fw-AC63_BT_SDK-ac63_bt_sdk_release_v2.3.0`:

- `apps/spp_and_le/examples/trans_data/app_spp_and_le.c` and `ble_trans.c`
- `apps/spp_and_le/board/bd19/board_ac632n_demo.c`
- `apps/common/third_party_profile/jieli/gatt_common/le_gatt_common.c`

That release is a public tag, `97114708aa476b5f30eebbe5877bda91f187bcb6`. TIDRADIO's changes to it
aren't public; what was read from the dump is in [STOCK-FIRMWARE.md](STOCK-FIRMWARE.md).

## Over Bluetooth

| Observation | Meaning |
|---|---|
| Manufacturer data: company `0x05D6`, then `08 00` `JLAISDK` | JieLi's. The same bytes are `EIR_TAG_STRING` in examples of [fw-AC63_BT_SDK](https://github.com/Jieli-Tech/fw-AC63_BT_SDK) (`apps/hid/modules/bt/ble_hogp.c`, `apps/spp_and_le/examples/conn_24g/ble_24g_server.c`) |
| Windows' record of the link: LMP version `0x0D`, subversion `0x772`, maker `0x05D6` | Bluetooth 5.4, JieLi's controller |
| Service `AE00` (`AE01` write, `AE02` notify) takes the RCSP login with JieLi's default key | JieLi's app and update protocol is active, as on the DM-36's Bluetooth module |

What it reports about itself (RCSP GET_TARGET_INFO):

| Attribute | Value | Meaning |
|---|---|---|
| double partition | `00 01` | **one firmware copy**; an update has to load an updater first |
| U-boot version | not reported | the SDK's current source has this commented out too |
| MD5 support | 0 | the SDK's default |
| SDK type | 1 | same as the DM-36's module |
| max MTU | 128 out, 540 in | same as the DM-36's module |

So the firmware is very likely built with a recent AC63 SDK. RCSP has no command to read the flash.

## The hardware

From opening it: the chip's marking is lasered off, the package has 16 pins (SOP16 style), the antenna is on **pin 6**, and
the crystal is 24 MHz.

Of the 20 datasheets in the SDK, these have 16 pins with `BT_RF` on pin 6:

| | Family | Pin 1 | Pin 2 | Pin 3 | Pin 4 | Pin 5 |
|---|---|---|---|---|---|---|
| AC6329B | `bd19` (AC632N) | GND | DC-DC switch | VBAT + VDDIO | 1.3 V core | PA9 |
| **AC6329C** | `bd19` (AC632N) | PB6 | **5 V charger input** | VBAT | VDDIO, 3.3 V | GND |
| AC6329F | `bd19` (AC632N) | PB6 | PB5 | PB4 | VBAT + VDDIO | GND |
| **AC6369C** | `br25` (AC636N) | PB6 | **5 V charger input** | VBAT | VDDIO, 3.3 V | GND |
| AC6369F | `br25` (AC636N) | PB6 | PB5 | PB4 | VBAT + VDDIO | GND |

AC6329E also has 16 pins, but its antenna is on pin 4. On all five, the crystal is on pins 7 and 8, **USB D- is pin 11 and
USB D+ is pin 12**. All five datasheets say Bluetooth 5.4, so the LMP version doesn't separate them.

**Best guess: AC6329C or AC6369C**, because the BL-1 has a rechargeable battery and only those two have a charger input.
That is a guess: a separate charger chip would allow the others. The two have the same power, antenna, crystal and USB
pins, so measuring pins can't tell them apart. The USB download mode can: the chip answers with its family's name.
A JieLi chip outside the SDK's datasheets isn't ruled out either.

## The board (photos, 2026-12-23)

Marked `BL-1-V2.1`, `24/08/17`.

![The programming header: DM, DP, BAT, GND, LDOIN](images/bl1-programming-header.jpg)

- **There is a programming header:** five unfilled holes marked `DM`, `DP`, `BAT`, `GND`, `LDOIN`. LDOIN is JieLi's name for the
  5 V input. Of the five parts above only **AC6329C and AC6369C** have that pin, so this backs the best guess. Checked with a
  meter: `DM` goes to chip pin 11, `DP` to pin 12, `LDOIN` to pin 2 and `GND` to pin 5, as on those two parts.
- **The USB-C socket is power only:** it has six contacts, too few for data. With the stock firmware running, the BL-1 didn't
  appear on a PC with a known good data cable, which fits. USB has to go through the header.
- **The 6-pin chip** by the battery pads is most likely the battery charger. Its marking was read as `74AA`; no data sheet has
  been found or looked for. The two-colour LED (`LED`) is wired to it, so the charging light doesn't need the JieLi chip. The
  single LED (`GRE`) goes through a resistor to a via instead, towards the JieLi chip. So the board doesn't rely on the JieLi chip's own charger.
- Capacitors sit at pins 3 and 4, the antenna network at pin 6 and the crystal at pins 7 and 8, all as in the table.
- Pins 9 and 10 go off towards the radio's lead. On AC6329C they can be UART1's RX and TX, so they may be the radio's serial
  lines. The firmware confirms it: see
  [STOCK-FIRMWARE.md](STOCK-FIRMWARE.md).
- The button isn't a battery switch as far as the photos show, so "off" may leave the chip powered.

![The chip side of the board](images/bl1-chip-side.jpg)

## Writing the flash (2026-12-23)

`tools/bl1write.py test --commit --ble` on the wired BL-1: the empty sector `0x60000` was filled with a pattern and blanked again,
then the firmware sector `0x25000` was erased and rewritten with its own contents. No retries were needed, and the whole flash
read back identical to before. The BL-1 then restarted by itself, advertised, and answered `AT+NAME?` and `AT+BAUD?`.

Whole images have since been written this way too.

## Running code from RAM

The ROM's download mode also runs programs of our own from RAM, which needs no flash write: command `FB06` uploads, `FB08` calls
the address as a function, and a plain return goes back to the ROM. Uploads are scrambled, afresh for each 512 bytes
(jl-uboot-tool's `jl_crc_cipher`); JieLi's own loader unscrambles to clean code that way. `ramtest/` and `tools/bl1led.py` use this.
It worked on the BL-1
first time.

## The SDK build (2026-12-23)

The unmodified `spp_and_le` example (`trans_data`, board `ac632n_demo`) from the same release compiles on Linux with JieLi's
`q32s` compiler, and packages offline: `build.sh --example`.

- **Its `uboot.boot` is byte for byte the one in the BL-1.**
- `jlimage.py` finds every CRC right in our image. Two builds gave the same `jl_isd.bin`. The `.ufw` files differed; why
  hasn't been looked at.
- The application area starts at `0x2000` in ours and `0x1400` in the stock image, so TIDRADIO packaged it with other tools or
  settings.
- `app.bin` is 203724 bytes, against 147620 in the stock one. The example's default leaves JieLi's app update switched off
  (`CONFIG_APP_OTA_ENABLE`); the stock firmware has it on.

## Updating over Bluetooth

The packager reports the free flash each kind of update needs, because the single copy means the updater is parked in the `VM`
area first. For an update over BLE with RCSP: `0x11000` (68 KiB).

| | `VM` area | Enough? |
|---|---|---|
| Stock firmware | `0x17600` | yes |
| The example as it comes | `0x9000` | **no** |

So ours is laid out to keep `0x11000` free (`CONFIG_VM_LEAST_SIZE`).

**It works** (2026-12-23): 0.1.1 over a half-finished update, then stock over 0.1.1, then 0.1.1 over stock. A read-back of the
flash after the first and last matched the build byte for byte. The restored stock
application was identical to the first dump. It goes in two stages:

1. The running firmware takes JieLi's update loader (`ota.bin` in the package, 67 KB), stores it in the `VM` area and answers
   `0x80`. The sender must then send RCSP command `0x0B` with data `00`: the BL-1 disconnects by itself and restarts into the
   loader. If the sender only closes the connection, the BL-1 stays silent until it is restarted.
2. The loader appears under the same name and address, with only service `AE00`. It fetches the application from the top down,
   checks it, and marks it valid last. Then command `0xE7` restarts the BL-1.

What had to be right:

- **The chip key.** The application must be encrypted with the unit's own key. With another, the firmware answers "wrong key"
  before writing anything. That check looks at `flash.bin`: a package without that file
  skips it, which the backup below uses.
- **Both encrypted sections.** After the application comes a second one, `p11_code.bin` (4128 bytes, own header), encrypted in the same
  stream. The loader checks it too. With only the first one re-encrypted, everything was sent and the result was "file error".
- **The boot part.** The loader compares the boot entries in the package with the chip's, and if they are the same it leaves the boot
  part alone. `mkufw.py` always packs the unit's own, so an update shouldn't touch it. A consequence: stock restored over
  Bluetooth keeps our reset-button setting in `isd_config.ini`. Only the wires put back every byte.
- **Lost answers.** While it erases, the loader now and then misses an answer (3 of the first 9 tries). It waits for a block for 2 seconds,
  then goes on without it, and its final check fails. `bleupdate.py` repeats the last two answers after 0.8 s of silence, which
  cures it during the erase. An answer lost later can still spoil the update; then stage 2 is repeated from the start.

What was broken on purpose (`tests/hardware/breakcheck.py`), and what came of it:

| | |
|---|---|
| Link cut while the loader is being stored | the firmware runs on; a new update worked after reconnecting, but the first try once got no answer. The tool then restarts the BL-1, which hasn't been needed since |
| Link cut while it erases, in the middle, and near the end | the loader is there again, and starts over |
| Link cut after the last block, before the result is asked for | the loader finishes by itself and starts the new firmware |
| Answers left out during the erase | repeated in time; success |
| An answer left out in the middle | "file error"; the second try succeeds |

**Repeated** (`tests/hardware/cycles.sh`), stock and 0.1.2 in turn: 10 installs of 10 succeeded, both stages in about 40 s. One of them needed
three retries and took 110 s; why isn't known, its log wasn't kept. The last six had no retries or repeated answers. Afterwards the boot part
was still the original and the application matched the build.

**Cutting the power while it writes hasn't been tried.**

A firmware refuses an update with the same version of itself ("same file").

## Backing up over Bluetooth

RCSP has no command to read the flash, and neither has JieLi's update loader. `tools/mkbackup.py` adds one to the loader: a 214-byte
function (`loader/readflash.c`) behind it, and its address in the loader's command table. The package holds only `ota.bin`, so the stock
firmware takes it without a chip key. The loader goes into the settings area (`0x2D000` up), so the firmware stays as it was.

On the BL-1 running stock: 90 s for the flash after 20 s for the loader. The application was identical to the wired dump, and
the chip key found in it was right. The package made from that backup alone then installed 0.1.1.

- The settings and `EXIF` areas are lost to the loader, so a backup made this way doesn't hold their old contents. The unit's address is safe.
- The BL-1 stays in the loader until a firmware is installed, even if it is the one it already has.
- Done again after the whole stock image, boot part included, had been put back over the wires: the backup's boot part and application were
  identical to the first dump, and the update left the boot part alone.

## Compared with stock (2026-12-23)

`tests/hardware/appcheck.py` sends what TIDRADIO's web app sends, and some nonsense, at all four baud rates. Stock and 0.1.2 gave the same bytes
back every time. The one difference: stock restarts on `AT+RST` without confirming the write, ours confirms it first. The services are the
same too, plus KISS. The app itself hasn't been tried.

`tests/hardware/kisscheck.py` checks the KISS service without a radio. A write is confirmed only when its bytes have left the serial port, so
its duration shows the baud rate. The KISS rate applies while a KISS app is connected and changes at once with `AT+KISSBAUD=`. In
0.1.1 the programming rate didn't come back if another app connected within a few seconds, because Windows keeps the link open; in 0.1.2
writing to the programming service ends KISS mode.

With a radio, a Baofeng DM-32UV running PACKET/P, KISS works in both directions (2026-12-24).

## Not known

- Whether every BL-1 has this hardware, chip key and firmware. Only one has been looked at.
- Whether it is an AC6329C exactly: the family is certain, the variant is from the pins.

## The bridge's key code (simulated)

Tested against a model of the ROM (`tests/test_key.c`), not a chip. The DM-36 bridge's code waits for 16 high samples before it
accepts the chip's answer. A chip that starts listening right at the start of a key answers after 15, so the answer is
missed, and the key that follows spoils the USB timing: 74 of 320 start times failed. With 8 samples none did. `bridge/` has
the fix; dm36-jieli-bt-tools still has the old value.

## What carries over from the DM-36

[dm36-jieli-bt-tools](https://github.com/PACKET-P/dm36-jieli-bt-tools) reads and writes the same maker's AC6956A4 (`br23`).

| | |
|---|---|
| The RP2350 USB bridge and the download key | work on `bd19`, with the changes in `bridge/` |
| `dump.py`, `writeflash.py` | adapted as `tools/bl1dump.py` and `tools/bl1write.py`; both work. The loader also goes to `0x2000` on `bd19`, against `0x12000` on `br23` and `br25` |
| The KISS patch and flash addresses | no, they belong to that firmware |
| The assembler for small programs (`pi32v2`) | for `br25`; `bd19` has a different core, `q32s` |

[jl-uboot-tool](https://github.com/kagaimiq/jl-uboot-tool) has loaders for both families. It lists `br25` as working and
`bd19` as unknown; its `bd19` loader reads flash correctly here. Erasing and writing work too.
