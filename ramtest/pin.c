// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The PACKET/P Authors
// A program for the BL-1's RAM, uploaded and called by the chip's ROM: set some port A pins and return. It has no data, stack
// or calls, and doesn't know about the flash. MASK: the pins. LEVEL: 0 or 1 = drive low or high; 2 = back to inputs.
#define PA ((volatile unsigned *)0x1E5000)       // OUT, IN, DIR (1 = input), DIE, PU, PD
void start(void) {
#if LEVEL == 2
    PA[2] |= MASK; PA[0] &= ~MASK;
#else
#if LEVEL
    PA[0] |= MASK;
#else
    PA[0] &= ~MASK;
#endif
    PA[2] &= ~MASK;
#endif
}
