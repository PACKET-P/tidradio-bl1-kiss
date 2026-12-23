<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The PACKET/P Authors -->
# KISS firmware for the TIDRADIO BL-1

<img src="web/bl1.jpg" width="160" alt="The TIDRADIO BL-1, a small black box with a two-pin radio plug">

Adds KISS over BLE support to the TIDRADIO BL-1 programming adapter, for apps such as [aprs.fi](https://aprs.fi/page/app_support).

## Install

Open the **[web flasher](https://packet-p.github.io/tidradio-bl1-kiss/)** in Chrome or Edge. It works over Bluetooth, backs up the original
firmware first, and can put it back.

**Experimental:** only tested against one device. Use at your own risk.

To build it yourself or see how it works, start with [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

## Licence

MIT, see [LICENSE](LICENSE). The built firmware also contains [code by others](web/licences/NOTICE.txt).
