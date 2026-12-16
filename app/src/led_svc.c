#include "led_svc.h"
#include "hw.h"

#include <zephyr/kernel.h>
#include <zephyr/bluetooth/bluetooth.h>
#include <zephyr/bluetooth/conn.h>
#include <zephyr/bluetooth/gatt.h>
#include <zephyr/logging/log.h>

LOG_MODULE_REGISTER(led_svc, LOG_LEVEL_INF);

static bool switch_notify_enabled;

static ssize_t led_write(struct bt_conn *conn, const struct bt_gatt_attr *attr,
			 const void *buf, uint16_t len, uint16_t offset, uint8_t flags)
{
	uint8_t val;

	if (offset != 0) {
		return BT_GATT_ERR(BT_ATT_ERR_INVALID_OFFSET);
	}
	if (len != 1) {
		return BT_GATT_ERR(BT_ATT_ERR_INVALID_ATTRIBUTE_LEN);
	}

	val = *(const uint8_t *)buf;
	if (val > 1) {
		LOG_WRN("led: rejected value %u", val);
		return BT_GATT_ERR(BT_ATT_ERR_VALUE_NOT_ALLOWED);
	}

	LOG_INF("led <- %u", val);
	hw_led_set(val == 1);
	return len;
}

static ssize_t switch_read(struct bt_conn *conn, const struct bt_gatt_attr *attr,
			   void *buf, uint16_t len, uint16_t offset)
{
	uint8_t val = hw_switch_get() ? 1 : 0;

	LOG_INF("switch -> %u (read)", val);
	return bt_gatt_attr_read(conn, attr, buf, len, offset, &val, sizeof(val));
}

static void switch_ccc_changed(const struct bt_gatt_attr *attr, uint16_t value)
{
	switch_notify_enabled = (value == BT_GATT_CCC_NOTIFY);
	LOG_INF("switch notifications %s", switch_notify_enabled ? "enabled" : "disabled");
}

/* Attribute indices: 0 svc, 1 led decl, 2 led value, 3 led CUD,
 *                    4 sw decl, 5 sw value, 6 sw CCC, 7 sw CUD
 */
#define SWITCH_VALUE_ATTR_IDX 5

BT_GATT_SERVICE_DEFINE(led_svc,
	BT_GATT_PRIMARY_SERVICE(BT_UUID_LED_SVC),

	BT_GATT_CHARACTERISTIC(BT_UUID_LED_SVC_LED,
			       BT_GATT_CHRC_WRITE | BT_GATT_CHRC_WRITE_WITHOUT_RESP,
			       BT_GATT_PERM_WRITE, NULL, led_write, NULL),
	BT_GATT_CUD("led", BT_GATT_PERM_READ),

	BT_GATT_CHARACTERISTIC(BT_UUID_LED_SVC_SWITCH,
			       BT_GATT_CHRC_READ | BT_GATT_CHRC_NOTIFY,
			       BT_GATT_PERM_READ, switch_read, NULL, NULL),
	BT_GATT_CCC(switch_ccc_changed, BT_GATT_PERM_READ | BT_GATT_PERM_WRITE),
	BT_GATT_CUD("switch", BT_GATT_PERM_READ),
);

int led_svc_notify_switch(bool pressed)
{
	uint8_t val = pressed ? 1 : 0;
	int err;

	/* bt_gatt_notify() with conn == NULL only reaches subscribed peers. */
	err = bt_gatt_notify(NULL, &led_svc.attrs[SWITCH_VALUE_ATTR_IDX], &val, sizeof(val));
	if (err && err != -ENOTCONN) {
		LOG_WRN("switch notify failed (%d)", err);
		return err;
	}
	if (switch_notify_enabled) {
		LOG_INF("switch -> %u (notify)", val);
	}
	return 0;
}

static void on_switch_change(bool pressed)
{
	(void)led_svc_notify_switch(pressed);
}

void led_svc_init(void)
{
	hw_switch_set_callback(on_switch_change);
}
