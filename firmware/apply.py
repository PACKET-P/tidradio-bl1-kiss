#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# Put our sources and settings into a clean checkout of JieLi's AC63 SDK v2.3.0. Stops if anything isn't as expected.
# Usage: apply.py SDKDIR     VERSION=0.2.0 or 0.2.0-beta01: what AT+KISSVER? says; without it, 0.0.0-dev
import os, re, shutil, sys
from pathlib import Path
sdk = Path(sys.argv[1]); src = Path(__file__).resolve().parent / "src"; app = sdk / "apps/spp_and_le"; board = app / "board/bd19"
def edit(path, *subs):
    t = path.read_text(encoding="utf-8")
    for old, new in subs:
        n = t.count(old)
        if n != 1: sys.exit("%s: expected once, found %d times: %r" % (path, n, old))
        t = t.replace(old, new)
    path.write_text(t, encoding="utf-8")
def define(path, **kv):         # change the value of a #define that appears once
    t = path.read_text(encoding="utf-8")
    for k, v in kv.items():
        t, n = re.subn(r"(?m)^(#define[ \t]+%s[ \t]+)[^\s/]+" % k, lambda m: m[1] + v, t)
        if n != 1: sys.exit("%s: expected one %s, found %d" % (path, k, n))
    path.write_text(t, encoding="utf-8")

dst = app / "examples/bl1"; dst.mkdir(exist_ok=True)
for f in src.iterdir(): shutil.copy(f, dst)
if os.environ.get("VERSION"):
    if not re.fullmatch(r"\d+\.\d+\.\d+(-beta\d\d)?", os.environ["VERSION"]): sys.exit("VERSION must be like 0.2.0 or 0.2.0-beta01")
    edit(dst / "bl1_core.h", ('"0.0.0-dev"', '"%s"' % os.environ["VERSION"]))
T = "\t../../../../apps/spp_and_le/examples/trans_data/%s.c \\\n"; O = "\t../../../../apps/spp_and_le/examples/bl1/%s.c \\\n"
edit(board / "Makefile", (T % "app_spp_and_le", O % "bl1_app"), (T % "ble_trans", O % "bl1_core"),
     (T % "ble_trans_ios_services", ""), (T % "ble_trans_search", ""))
edit(app / "include/app_config.h", ("\n#define CONFIG_DEBUG_ENABLE\n", "\n"))           # no debug text: smaller, and no UART0
edit(app / "app_main.c", ('    {"sys_event",           7,     0,   256,   0    },\n',
                          '    {"sys_event",           7,     0,   256,   0    },\n    {"radio",               2,     0,   512,   0    },\n'))
define(board / "board_ac632n_demo_cfg.h",
       TCFG_UART0_ENABLE="DISABLE_THIS_MOUDLE",         # its pin is the button's
       TCFG_ADKEY_ENABLE="DISABLE_THIS_MOUDLE", TCFG_IOKEY_ENABLE="ENABLE_THIS_MOUDLE",
       TCFG_IOKEY_POWER_ONE_PORT="IO_PORTA_00",         # the button: pull-up, and wakes the chip
       TCFG_LOWPOWER_LOWPOWER_SEL="0",                  # stay awake: the serial port loses data in power-down
       TCFG_USER_EDR_ENABLE="0")                        # no classic Bluetooth yet
define(board / "board_ac632n_demo_global_build_cfg.h",
       CONFIG_APP_OTA_ENABLE="1",                       # updates over Bluetooth
       CONFIG_FLASH_SIZE="FLASH_SIZE_256K",
       CONFIG_VM_LEAST_SIZE="68K")                      # what a Bluetooth update needs
edit(board / "board_ac632n_demo_global_build_cfg.h",
     ("#ifdef CONFIG_256K_FLASH\n", "#define CONFIG_256K_FLASH\n"
      "#define CONFIG_BTIF_LEN 0x1000\n#ifdef CONFIG_256K_FLASH\n"),
     # the stock image's layout: the unit's Bluetooth address stays where it is
     ("#define CONFIG_RESET_PIN                        PB01", "#define CONFIG_RESET_PIN                        PA00"))
edit(board / "board_ac632n_demo.c",                     # holding the button for 8 s resets the chip in hardware
     ("gpio_longpress_pin0_reset_config(IO_PORTA_09, 0, 0);", "gpio_longpress_pin0_reset_config(IO_PORTA_00, 0, 8);"))
print("applied")
