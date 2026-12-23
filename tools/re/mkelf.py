#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# Wrap a raw app.bin as an ELF so that JieLi's objdump disassembles it. Usage: mkelf.py SDK_ELF APP_BIN OUT_ELF 0x1e00120
import struct,sys
# wrap a raw app.bin as an ELF, borrowing machine and flags from sdk.elf
ref=open(sys.argv[1],"rb").read(52); d=open(sys.argv[2],"rb").read(); base=int(sys.argv[4],16)
h=list(struct.unpack("<16sHHIIIIIHHHHHH",ref)); names=b"\0.text\0.shstrtab\0"; off=52
so=off+len(d); sh=(so+len(names)+3)&~3
h[4]=base;h[5]=0;h[6]=sh;h[9]=0;h[10]=0;h[11]=40;h[12]=3;h[13]=2
sec=lambda *a: struct.pack("<10I",*a)
o=struct.pack("<16sHHIIIIIHHHHHH",*h)+d+names; o+=b"\0"*(sh-len(o))
o+=sec(*[0]*10)+sec(1,1,6,base,off,len(d),0,0,4,0)+sec(7,3,0,0,so,len(names),0,0,1,0)
open(sys.argv[3],"wb").write(o)
