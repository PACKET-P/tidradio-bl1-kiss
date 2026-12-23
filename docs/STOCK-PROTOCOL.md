<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The PACKET/P Authors -->
# TIDRADIO TD-BL-1: what we know about the protocol

The TD-BL-1 is a small BLE-to-UART adapter that plugs into a handheld's programming port (the two-pin 3.5 mm / 2.5 mm
"K" connector). It advertises as **`TIDRADIO KIT`**. Its vendor tool is Odmaster / Odmaster Web
(`https://web.odmaster.net`), which is a Web Bluetooth page.

Everything here was found by experiment on one dongle (2026-12-15), with the radio's side being a DM-32UV running
PACKET/P. Treat anything not marked *verified* as a guess. The method is in
[tidradio-bl1](https://github.com/PACKET-P/tidradio-bl1), where this file comes from; corrected here from the dump and later tests.

## What it is

A transparent serial bridge with a small command interface for its own settings:

```
  browser / app  <--BLE-->  [ BL-1 ]  <--UART, 3.3 V-->  radio programming port
                              ^
                              AT commands (name, baud rate) are answered by the dongle itself
```

The dongle stores its serial rate across power cycles. **The vendor tool changes that rate to suit whichever radio
model you pick**, so after using Odmaster the dongle may no longer match your radio (see
[Gotchas](#gotchas)).

## GATT table (verified)

| Service | Characteristic | Properties | Use |
|---|---|---|---|
| `1800` Generic Access | `2A00` | read, write | device name: reads `TIDRADIO KIT` |
| `1801` Generic Attribute | `2B00` | read, write | reads empty |
| `180A` Device Information | `2A24`, `2A26`, `2A29` | read | model, firmware, manufacturer: **all read as 0 bytes** |
| `180F` Battery | `2A19` | read, notify | battery level: **reads as 0 bytes and never notified in 20 s** (see below) |
| **`FF00`** | **`FF01`** | notify | **bytes from the radio** (UART RX) |
| | **`FF02`** | write, write-without-response | **bytes to the radio** (UART TX) |
| | **`FF21`** | notify | **replies to AT commands** |
| | **`FF22`** | write (with response only) | **AT commands** |
| `AE00` | `AE01` | write-without-response | JieLi's RCSP: app and update protocol. Unused by Odmaster as far as we saw |
| | `AE02` | notify | |

All UUIDs are the Bluetooth base form `0000xxxx-0000-1000-8000-00805f9b34fb`.

Two pairs, easy to mix up (we did, repeatedly):

- **Radio data:** write `FF02`, read `FF01`.
- **Dongle AT:** write `FF22`, read `FF21`.

## Radio data path (verified)

- Write bytes to `FF02`; they come out of the dongle's UART TX unchanged.
- Whatever the radio sends arrives as notifications on `FF01`, in chunks of up to the ATT payload (20 bytes by default;
  we saw 20-byte chunks). Chunk boundaries are arbitrary: a word or a UTF-8 character can be split.
- Writes should be split into 20-byte pieces (the default MTU 23 minus 3). `writeValueWithoutResponse` works and is
  faster than with response.
- There is no flow control and no framing; the dongle does not interpret the data.

Seen working against PACKET/P's serial console at 115200 8N1: writing `\r` on `FF02` made `FF01` deliver
`\r\nPACKET/P TNC (HELP for commands)\r\n\r\ncmd:`.

## AT command channel (verified)

Write the command with a trailing `\r\n` to **`FF22` using write-with-response**, and read the reply from `FF21`.
Write-without-response is silently ignored (our first attempts got no reply for this reason).

| Command | Reply on `FF21` | Notes |
|---|---|---|
| `AT+NAME?` | `\r\n+NAME: TIDRADIO KIT\r\nOK` | |
| `AT+BAUD?` | `+BAUD: 115200bps\r\nOK` | the UART rate towards the radio |
| `AT+BAUD=<code>` | `OK`, padded with NULs | stores a new rate, see the table below; takes effect after a reset |
| `AT+GMR` | `+VERSION: TID BLE SLAVE Module Ver1007 \r\nOK` | the firmware version (found in the dump) |
| `AT+BATV?` | `\r\n+BATV: 96\r\nOK` | battery percentage (found in the dump) |
| `AT+RST` | none | restarts the dongle; **the BLE link drops** |

Replies can be padded with `00` bytes, and the dongle sometimes sends zeros on `FF21` for no reason we found. Strip
NULs. A reply ends with `OK`. Odmaster's own parser looks for `+NAME: ` and `+BAUD: ` and, as far as we can tell,
also treats the first byte of a reply as `\r` (13) or `+` (43).

Anything that is not an `AT+...` command written to `FF22` is not forwarded to the radio: the dongle answers with one
`00` byte per byte written.

**Unknown commands** are answered with NUL bytes only (one `00` per byte written, and no `ERROR` text), so a reply with
no text means "not understood". The exception is a 16-byte write, which gets 16 other bytes back: the firmware encrypts it. What
TIDRADIO's app uses that for isn't known, and our firmware leaves it out. Tried and not understood: `AT`, `AT+NAME`, `AT+BAUD` (no `?`), and as queries
`AT+BAT?`, `AT+VBAT?`, `AT+BATT?`, `AT+BATTERY?`, `AT+VOLT?`, `AT+VER?`, `AT+VERSION?`, `AT+MAC?`, `AT+ADDR?`,
`AT+POWER?`, `AT+PWR?`, `AT+RSSI?`, `AT+STATE?`, `AT+STAT?`, `AT+CHG?`, `AT+HELP`, `AT+?`, `AT?`. None of
those exist. The dump shows seven commands in all: the six above and `AT+NAME=<name>`, which stores a new name.

### Baud rate codes (verified by trial)

`AT+BAUD=<n>` takes a code, not a rate. Each code was set from a 115200 baseline, followed by `AT+RST`, then read back
with `AT+BAUD?`. Codes 0 to 12 and 15 were tried.

| Code | Rate |
|---|---|
| 2 | 9600 |
| 5 | 38400 |
| 6 | 57600 |
| 7 | **115200** (the maximum) |
| 0, 1, 3, 4, 8, 9, 10, 11, 12, 15 | no effect (rate unchanged); codes 13 and 14 were not tried |

Odmaster sent `AT+BAUD=2` for the radio model we selected. Sequence it used (from a capture, times in seconds after the
page started):

```
 7.58  startNotifications FF01, FF21
 7.64  write FF22  "AT+NAME?\r\n"      ->  FF21  "\r\n+NAME: TIDRADIO KIT\r\nOK"
36.46  write FF22  "AT+BAUD?\r\n"      ->  FF21  "+BAUD: 115200bps\r\nOK"
40.18  write FF22  "AT+BAUD=2\r\n"
40.22  write FF22  "AT+RST\r\n"        ->  FF21  "\r\nOK\0\0\0\0\0\0\0"   (the answer to AT+BAUD=)
```

The radio's own protocol (for the model it programmed) then went over the data path as `abcd<len>...dcba` frames,
unrelated to this dongle.

## Connection behaviour

- **One central at a time.** While a browser tab or other program holds the connection, a second one cannot connect,
  and enumeration from it fails oddly (missing characteristics). Close the other tab, or use Disconnect.
- The dongle advertises `0000ff00-...` as a service UUID, as do other cheap BLE gadgets (we saw several `EL30...` and
  `EF-BK...` devices advertise it too). Filter on the `TIDRADIO` name, and check the MAC if more than one is around.
- No pairing or bonding was needed. The dongle needs no PIN.
- After `AT+RST` allow about 6 seconds before reconnecting.

## Gotchas

1. **The baud rate must match the radio's UART.** If it does not, the radio's replies arrive as garbage or not at all.
   We saw `F9 FA FD F9` for a 115200 radio read at 9600, and silence at other rates.
2. **Odmaster resets the rate** each time you use it with a different radio model (we saw 115200, 9600, 38400 and
   57600 appear this way). Set it back with `AT+BAUD=<code>`, `AT+RST`.
3. **A radio console can hang** on junk. The PACKET/P console stopped answering after the mismatched-baud session and
   needed a reboot of the radio. Nothing in the dongle was wrong. Reboot the radio if the baud is right but it is
   silent.
4. Write to `FF22` with response, to `FF02` with or without response.
5. A write of AT text to `FF02` goes to the radio, not to the dongle. `AT+BAUD?` typed into a radio console produced
   `?EH` (the console's "unknown command") and nothing from the dongle.

## Not known

- The maximum MTU the dongle negotiates. We used 20-byte writes throughout.
- The levels on the UART and the pinout of the programming plug; we did not open it.

## Battery and device information (checked, empty)

Read with `tools/windows/read.exe <MAC> 20` (reads every readable characteristic, then watches the battery
characteristic for 20 s). On our unit, plugged into a powered radio:

- `180F/2A19` Battery Level: a read returns **no bytes**. The standard format is one byte, 0 to 100 (percent), and this
  is not it. Subscribing to notifications succeeds, and none arrived in 20 s.
- `180A/2A24`, `2A26`, `2A29` (model number, firmware revision, manufacturer name): also **no bytes**.

So the dongle declares the standard services but leaves them empty. A second run watched for 90 s while the dongle was unplugged from the radio and put on a
charger: still no value and no notifications. The battery level comes from
`AT+BATV?` instead (see the AT table above).
