/*
 * Custom "LED/Switch" GATT service.
 *
 *   Service  8e7f1a20-4b2c-4d6e-9a10-3c5b7d9e0f00
 *   "led"    8e7f1a21-...  Write (1 byte: 0 = off, 1 = on)
 *   "switch" 8e7f1a22-...  Read + Notify (1 byte: 0 = released, 1 = pressed)
 *
 * Each characteristic carries a Characteristic User Description descriptor
 * holding its name ("led" / "switch").
 */
#ifndef APP_LED_SVC_H_
#define APP_LED_SVC_H_

#include <stdbool.h>
#include <zephyr/bluetooth/uuid.h>

#define LED_SVC_UUID_VAL \
	BT_UUID_128_ENCODE(0x8e7f1a20, 0x4b2c, 0x4d6e, 0x9a10, 0x3c5b7d9e0f00)
#define LED_SVC_LED_UUID_VAL \
	BT_UUID_128_ENCODE(0x8e7f1a21, 0x4b2c, 0x4d6e, 0x9a10, 0x3c5b7d9e0f00)
#define LED_SVC_SWITCH_UUID_VAL \
	BT_UUID_128_ENCODE(0x8e7f1a22, 0x4b2c, 0x4d6e, 0x9a10, 0x3c5b7d9e0f00)

#define BT_UUID_LED_SVC        BT_UUID_DECLARE_128(LED_SVC_UUID_VAL)
#define BT_UUID_LED_SVC_LED    BT_UUID_DECLARE_128(LED_SVC_LED_UUID_VAL)
#define BT_UUID_LED_SVC_SWITCH BT_UUID_DECLARE_128(LED_SVC_SWITCH_UUID_VAL)

/* Hook the service up to the hardware layer (switch change callback). */
void led_svc_init(void);

/* Push a switch state notification to subscribed peers. */
int led_svc_notify_switch(bool pressed);

#endif
