cmake_minimum_required(VERSION 3.20.0)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(ble_led_switch_unit)

set(APP_SRC ${CMAKE_CURRENT_SOURCE_DIR}/../../src)

target_include_directories(app PRIVATE ${APP_SRC})
target_sources(app PRIVATE
  src/test_led_svc.c
  ${APP_SRC}/hw.c
  ${APP_SRC}/led_svc.c
  ${APP_SRC}/battery.c
)

# Intercept GATT notifications so tests can observe them without a peer.
zephyr_link_libraries(-Wl,--wrap=bt_gatt_notify_cb)
