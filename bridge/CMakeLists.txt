# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The PACKET/P Authors
cmake_minimum_required(VERSION 3.13)

include(pico_sdk_import.cmake)

project(jlbridge C CXX ASM)

set(PICO_PIO_USB_PATH ${CMAKE_CURRENT_LIST_DIR}/Pico-PIO-USB)

pico_sdk_init()

add_executable(jlbridge
    jlbridge.c
    usb_descriptors.c
)

target_include_directories(jlbridge PRIVATE ${CMAKE_CURRENT_LIST_DIR})

target_link_libraries(jlbridge PRIVATE
    pico_stdlib
    pico_multicore
    hardware_clocks
    hardware_uart
    hardware_irq hardware_watchdog
    tinyusb_device
    tinyusb_host
    tinyusb_pico_pio_usb
)

pico_add_extra_outputs(jlbridge)
