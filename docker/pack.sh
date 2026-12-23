#!/bin/bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# Run by docker/build.sh in the image: what the SDK's download.bat does, without a device.
set -euo pipefail
T=/tmp/sdk/cpu/bd19/tools; B=/opt/jieli/q32s/bin
rm -rf /tmp/p; mkdir /tmp/p; cd /tmp/p
for s in text data data_code; do $B/objcopy -O binary -j .$s $T/sdk.elf $s.bin; done
for s in overlay_aec overlay_aac overlay_aptx common; do $B/objcopy -O binary -j .$s $T/sdk.elf o.bin; [ ! -s o.bin ] || { echo "$s isn't empty: not handled" >&2; exit 1; }; done
cat text.bin data.bin data_code.bin > app.bin
cp $T/{isd_config.ini,uboot.boot,cfg_tool.bin,p11_code.bin,ota.bin,bd19loader.bin,script.ver} .
# these tools don't return 0 on success without a device, so check for their files
made() { [ -s "$1" ] || { echo "$1 wasn't made" >&2; exit 1; }; }
timeout 60 /opt/jieli-post/isd_download isd_config.ini -tonorflash -dev bd19 -boot 0x2000 -div8 -wait 3 -uboot uboot.boot \
  -app app.bin cfg_tool.bin -res p11_code.bin -uboot_compress > pack.log 2>&1 || true
cat pack.log; grep -q "PASS: BLE rcsp upgrade" pack.log || { echo "WARNING: no room for a Bluetooth update"; }; made jl_isd.bin; made jl_isd.fw
/opt/jieli-post/fw_add -noenc -fw jl_isd.fw -add ota.bin -type 100 -out a.fw > /dev/null || true; made a.fw
/opt/jieli-post/fw_add -noenc -fw a.fw -add script.ver -out b.fw > /dev/null || true; made b.fw
mv b.fw jl_isd.fw; /opt/jieli-post/ufw_maker -fw_to_ufw jl_isd.fw > /dev/null || true; made jl_isd.ufw
cp app.bin jl_isd.bin jl_isd.ufw pack.log /out/; ls -l /out
