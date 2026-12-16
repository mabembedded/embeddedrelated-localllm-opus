cmake_minimum_required(VERSION 3.20.0)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(ble_led_switch)

target_sources(app PRIVATE
  src/main.c
  src/hw.c
  src/led_svc.c
  src/battery.c
  src/shell.c
)
