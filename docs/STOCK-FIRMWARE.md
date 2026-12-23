<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The PACKET/P Authors -->
# The stock firmware: pins and behaviour

It is JieLi's public `trans_data` example (AC63 SDK v2.3.0) with TIDRADIO's additions, which are what this page is about.

Read from the dump of one BL-1 on 2026-12-23. It reports `TID BLE SLAVE Module Ver1007` and was built on 9 November 2024. JieLi's
`objdump` disassembled it, and 475 functions were named by matching them with our own build of the same SDK example
(`tools/re/`). Addresses are where the code runs.

## Pins

Pin numbers are for the AC6329C, the likely variant.

| Use | Port | Chip pin | How it is known |
|---|---|---|---|
| UART to the radio, transmit | **PA7** (UART1) | 10 | set as the transmit pin at `0x1E0538E`; the board's traces fit |
| UART to the radio, receive | **PA8** (UART1) | 9 | the same, `0x1E05394` |
| Button | **PA0**, pressed = low | 15 | first entry of the key table at `0x1E16622` |
| LED output, battery | **PA1** | 14 | driven in the battery loop, `0x1E05506` |
| LED output, serial activity | **PA2** | 13 | driven at `0x1E0554A` when data from the radio has arrived |

- The key table also lists PB0 and PB2, which the AC6329C doesn't bring out: left over from the example.
- **The LED is on PA2.** Seen on the board with `tools/bl1led.py`: the single LED marked `GRE`, which is in fact blue, blinked
  with PA2 and stayed dark while PA1 was switched. It lights on high. PA1 seems to go nowhere.
- Pins 1 (PB6) and 16 (PB7) have no use that was found.

## Behaviour

- **Serial port:** 1024-byte receive buffer, 256-byte frames, time-out setting 10. The rate comes from setting 5, one byte.
- **Baud codes**, from the table at `0x1E16370`: 2, 3 and 4 give 9600, 5 gives 38400, 6 gives 57600, 7 gives 115200, and
  anything else 9600. `AT+BAUD=` stores only 2, 5, 6 and 7. The debug texts call 5 `UVK5`, 6 `H5/H6/A36` and 7 `UV17`.
- **Name:** `AT+NAME=` stores up to 32 bytes as setting 101.
- **Button:** a press turns Bluetooth off and goes to soft power-off.
- **Battery:** the percentage runs from the low-voltage limit up to 4.20 V. It switches itself off when the battery stays low.
  **`AT+BATV?` is right only once after a start, then always says 0** (measured: 84, then nine times 0, over 14 s). The percentage is the
  byte at 11 of a structure, and the handler (`0x1E06594`) writes its answer as text from byte 10 on. Next time it first clears the old
  text, and the percentage with it. Our firmware measures when asked, and doesn't have this.
- **Two commands that weren't known**, both tried on the BL-1: `AT+GMR` (version) and `AT+BATV?` (percentage).

## Not found

- What sets the flag that makes the battery LED output blink. It looks like charging, but the photos suggest this board never
  tells the chip: the two-colour LED is wired to the 6-pin charger chip, and no trace from the charger to the JieLi chip can be
  seen. The code may be left over from another design. Tracks on the other side or under parts aren't ruled out.
