// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The PACKET/P Authors
// TinyUSB config for the JieLi bridge: native USB = CDC device (to the PC), PIO-USB = MSC host (to the JieLi chip).
#ifndef _TUSB_CONFIG_H_
#define _TUSB_CONFIG_H_

#ifdef __cplusplus
extern "C" {
#endif

// ---- common ----
#define CFG_TUSB_MCU            OPT_MCU_RP2040   // RP2350 uses the same pico port define in the SDK
#define CFG_TUSB_OS             OPT_OS_PICO
#undef CFG_TUSB_DEBUG
#define CFG_TUSB_DEBUG          2
// route TinyUSB's debug printf into our in-RAM ring (jlbridge.c), readable over CDC with 'G'
int jlb_dbg_printf(const char *fmt, ...);
#define CFG_TUSB_DEBUG_PRINTF   jlb_dbg_printf
#define CFG_TUSB_MEM_SECTION
#define CFG_TUSB_MEM_ALIGN      __attribute__((aligned(4)))

// ---- device: native USB (rhport 0), CDC only ----
#define CFG_TUD_ENABLED         1
#define CFG_TUD_MAX_SPEED       OPT_MODE_FULL_SPEED
#define CFG_TUD_CDC             1
#define CFG_TUD_CDC_RX_BUFSIZE  512
#define CFG_TUD_CDC_TX_BUFSIZE  512
#define CFG_TUD_CDC_EP_BUFSIZE  64
#define CFG_TUD_MSC             0
#define CFG_TUD_HID             0
#define CFG_TUD_MIDI            0
#define CFG_TUD_VENDOR          0

// ---- host: PIO-USB (rhport 1), MSC only ----
#define CFG_TUH_ENABLED         1
#define CFG_TUH_RPI_PIO_USB     1          // use the Pico-PIO-USB host
#define CFG_TUH_MAX_SPEED       OPT_MODE_FULL_SPEED
#define CFG_TUH_HUB             0
#define CFG_TUH_DEVICE_MAX      1
#define CFG_TUH_ENUMERATION_BUFSIZE 256
#define CFG_TUH_MSC             1
#define CFG_TUH_CDC             0
#define CFG_TUH_HID             0

#ifdef __cplusplus
}
#endif

#endif
