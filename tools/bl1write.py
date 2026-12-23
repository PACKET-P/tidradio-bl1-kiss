#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
# Write the BL-1's flash through the bridge, 4 KiB sectors at a time, reading back every erase and every page. Adapted from
# dm36-jieli-bt-tools' writeflash.py. Without --commit it only reads and compares.
# Usage: bl1write.py test  BACKUP.bin [options]   write test: fill an empty sector (60000) and blank it again, then rewrite one
#                                                 firmware sector (25000) with its own contents
#        bl1write.py image BACKUP.bin NEW.bin [options]   make the flash equal NEW (512 KiB) except the last 8 KiB of the first
#                                                 256 KiB (Bluetooth address, keys), which stay. Restore: NEW = the backup
#   --commit          really write
#   --ble MAC, --port, --secs, --loaders   as in bl1dump.py
#   --attached        the loader is still running after a failed run: carry on without restarting the chip
# The whole flash is read first and saved in dumps/. "test" stops unless the firmware in it equals BACKUP (a verified dump).
# After a failure the chip is left in the loader, so the run can be repeated with --attached.
import argparse, os, struct, sys, time
import bl1dump as d
SECT, PAGE, SIZE, TRIES = 0x1000, 0x100, 0x80000, 3
FIRMWARE_END = 0x26000                  # whole sectors of the stock boot part and application; settings start at 26900
KEEP = (0x3E000, 0x40000)               # BTIF (this unit's Bluetooth address) and key_mac
SPARE, REWRITE = 0x60000, 0x25000
FLASH_ID = bytes.fromhex("856013")
ERASE, PROGRAM = 0xFB01, 0xFB04
BLANK = b"\xff" * SECT

class Writer:
    def __init__(self, b, sectors, commit):
        self.b, self.sectors, self.commit = b, set(sectors), commit
        if commit: d.ALLOWED.update({ERASE: "erase sector", PROGRAM: "program page"})
    def guard(self, addr):
        s = addr & ~(SECT - 1)
        if not self.commit or s not in self.sectors or not 0 <= s < SIZE or KEEP[0] <= s < KEEP[1]:
            raise RuntimeError("refusing to write at %#x" % addr)
    def read(self, addr, n):
        r = bytearray(); bad = 0
        while len(r) < n:
            k = min(d.CHUNK, n - len(r))
            try:
                c = self.b.cmd(0xFD05, struct.pack(">IH", addr + len(r), k), k)
                if len(c) != k: raise IOError("short read at %#x" % (addr + len(r)))
                r += c; bad = 0
            except IOError:
                bad += 1
                if bad >= 4: raise
                time.sleep(0.1); self.b.s.reset_input_buffer()
        return bytes(r)
    def sector(self, a, new):
        for t in range(TRIES):
            self.guard(a); self.b.cmd(ERASE, struct.pack(">I", a))
            if self.read(a, SECT) != BLANK: print("  %05x: not erased, try %d" % (a, t + 1)); continue
            for p in range(0, SECT, PAGE):
                c = new[p:p + PAGE]
                if c == BLANK[:PAGE]: continue
                self.guard(a + p); self.b.cmd(PROGRAM, struct.pack(">IHB", a + p, PAGE, 0) + struct.pack("<H", d.crc16(c)), out=c)
                if self.read(a + p, PAGE) != c: print("  %05x: page differs, try %d" % (a + p, t + 1)); break
            else:
                if self.read(a, SECT) == new: print("  %05x %s" % (a, "blank" if new == BLANK else "written"), flush=True); return
        raise IOError("sector %#x could not be written" % a)

def sect(img, a): return bytes(img[a:a + SECT])

def run(b, mode, backup, new, commit):
    w = Writer(b, [], commit); before = w.read(0, SIZE)
    os.makedirs(os.path.join(d.HERE, "..", "dumps"), exist_ok=True)
    p = os.path.join(os.environ.get("BL1_DUMPS", os.path.join(d.HERE, "..", "dumps")), time.strftime("before-%Y%m%d-%H%M%S.bin"))
    with open(p, "xb") as f: f.write(before)
    os.chmod(p, 0o600); print("flash read, saved as %s" % os.path.normpath(p))
    same = before[:FIRMWARE_END] == backup[:FIRMWARE_END]; diff = [a for a in range(0, SIZE, SECT) if sect(before, a) != sect(backup, a)]
    print("firmware equals the backup: %s; sectors that differ from it: %s" % ("yes" if same else "NO", " ".join("%05x" % a for a in diff) or "none"), flush=True)
    if mode == "test":
        if not same: raise IOError("the firmware isn't the one in the backup; nothing written")
        if sect(before, SPARE) != BLANK: raise IOError("sector %05x isn't empty; nothing written" % SPARE)
        pat = bytes((i * 7 + (i >> 8) * 31 + 1) & 0xFF for i in range(SECT))
        jobs = [(SPARE, pat), (SPARE, BLANK), (REWRITE, sect(before, REWRITE))]
    else:
        jobs = [(a, sect(new, a)) for a in range(0, SIZE, SECT) if not KEEP[0] <= a < KEEP[1] and sect(before, a) != sect(new, a)]
    want = bytearray(before)
    for a, c in jobs: want[a:a + SECT] = c
    print("%d sectors to write: %s" % (len(jobs), " ".join("%05x" % a for a, _ in jobs[:12]) + (" ..." if len(jobs) > 12 else "")), flush=True)
    if not commit: print("dry run: nothing written (add --commit)"); return
    w.sectors = {a for a, _ in jobs}
    for a, c in jobs: w.sector(a, c)
    if w.read(0, SIZE) != want: raise IOError("final check failed: repeat with --attached, or restore the backup")
    print("VERIFIED: the whole flash is as intended" + (", identical to before the test" if want == before else ""))

def main():
    a = argparse.ArgumentParser(description="Write the BL-1's flash through the RP2350 bridge. Reads and compares only, without --commit.")
    a.add_argument("mode", choices=("test", "image")); a.add_argument("backup"); a.add_argument("new", nargs="?")
    a.add_argument("--commit", action="store_true"); a.add_argument("--attached", action="store_true")
    a.add_argument("--ble", metavar="MAC"); a.add_argument("--port", default="/dev/ttyACM0"); a.add_argument("--secs", type=int, default=60)
    a.add_argument("--loaders", default=os.path.join(d.HERE, "..", "ref", "jl-uboot-tool", "data", "loaderblobs", "usb")); a = a.parse_args()
    if (a.mode == "image") != bool(a.new): sys.exit("image needs NEW.bin; test doesn't take one")
    if not 1 <= a.secs <= 255: sys.exit("--secs: 1 to 255")
    img = []
    for f in filter(None, (a.backup, a.new)):
        with open(f, "rb") as h: img.append(h.read())
        if len(img[-1]) != SIZE: sys.exit("%s isn't 512 KiB" % f)
        if img[-1][16:22] != b"AC632N": sys.exit("%s isn't an AC632N flash image" % f)
    loaders = d.read_loaders(a.loaders); b = d.open_bridge(a.port)
    try:
        if not a.attached: d.attach(b, a.secs, a.ble)
        fid = d.load(b, loaders, a.attached)
        if fid != FLASH_ID: raise IOError("not the BL-1's flash chip; nothing written")
        run(b, a.mode, img[0], img[-1], a.commit)
    except (IOError, RuntimeError) as e:
        d.failed(b, e); print("The chip was left as it is, not restarted. Leave everything connected and repeat the command with --attached."); sys.exit(1)
    d.restart(b)

if __name__ == "__main__": main()
