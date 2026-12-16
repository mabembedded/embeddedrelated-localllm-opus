/*
 * Unit tests for the custom LED/Switch GATT service, the hardware/emulation
 * layer behind it and the mocked battery.
 *
 * The GATT attribute callbacks are invoked directly (no peer needed) and
 * bt_gatt_notify_cb() is wrapped at link time so notifications can be checked.
 */
#include <string.h>
#include <zephyr/ztest.h>
#include <zephyr/bluetooth/gatt.h>
#include <zephyr/bluetooth/uuid.h>

#include "hw.h"
#include "led_svc.h"
#include "battery.h"

extern const struct bt_gatt_service_static led_svc;

/* ---- bt_gatt_notify_cb() spy ------------------------------------------ */

static struct {
	int count;
	const struct bt_gatt_attr *attr;
	uint8_t data[8];
	uint16_t len;
} notify_spy;

int __wrap_bt_gatt_notify_cb(struct bt_conn *conn, struct bt_gatt_notify_params *params)
{
	/* Battery service notifications are not interesting here. */
	if (params->attr && params->attr->uuid &&
	    bt_uuid_cmp(params->attr->uuid, BT_UUID_LED_SVC_SWITCH) != 0) {
		return 0;
	}
	notify_spy.count++;
	notify_spy.attr = params->attr;
	notify_spy.len = MIN(params->len, sizeof(notify_spy.data));
	memcpy(notify_spy.data, params->data, notify_spy.len);
	return 0;
}

/* ---- helpers ---------------------------------------------------------- */

static const struct bt_gatt_attr *find_attr(const struct bt_uuid *uuid)
{
	for (size_t i = 0; i < led_svc.attr_count; i++) {
		if (!bt_uuid_cmp(led_svc.attrs[i].uuid, uuid)) {
			return &led_svc.attrs[i];
		}
	}
	return NULL;
}

/* Characteristic declaration preceding the value attribute. */
static const struct bt_gatt_chrc *chrc_decl(const struct bt_gatt_attr *value)
{
	return (const struct bt_gatt_chrc *)(value - 1)->user_data;
}

/* CUD string following a value attribute (skipping a CCC if present). */
static const char *cud_of(const struct bt_gatt_attr *value)
{
	for (const struct bt_gatt_attr *a = value + 1;
	     a < &led_svc.attrs[led_svc.attr_count]; a++) {
		if (!bt_uuid_cmp(a->uuid, BT_UUID_GATT_CHRC)) {
			break;
		}
		if (!bt_uuid_cmp(a->uuid, BT_UUID_GATT_CUD)) {
			return a->user_data;
		}
	}
	return NULL;
}

static ssize_t led_write(const void *buf, uint16_t len, uint16_t offset)
{
	const struct bt_gatt_attr *a = find_attr(BT_UUID_LED_SVC_LED);

	return a->write(NULL, a, buf, len, offset, 0);
}

static int switch_read(void)
{
	const struct bt_gatt_attr *a = find_attr(BT_UUID_LED_SVC_SWITCH);
	uint8_t buf[4] = {0xff};
	ssize_t n = a->read(NULL, a, buf, sizeof(buf), 0);

	zassert_equal(n, 1, "switch read returned %d bytes", (int)n);
	return buf[0];
}

static void before_each(void *f)
{
	ARG_UNUSED(f);
	hw_switch_emulate(false);
	hw_led_set(false);
	memset(&notify_spy, 0, sizeof(notify_spy));
}

static void *suite_setup(void)
{
	zassert_ok(hw_init());
	led_svc_init();
	return NULL;
}

ZTEST_SUITE(led_svc, NULL, suite_setup, before_each, NULL, NULL);

/* ---- service layout --------------------------------------------------- */

ZTEST(led_svc, test_primary_service_uuid)
{
	zassert_ok(bt_uuid_cmp(led_svc.attrs[0].uuid, BT_UUID_GATT_PRIMARY));
	zassert_ok(bt_uuid_cmp((const struct bt_uuid *)led_svc.attrs[0].user_data,
			       BT_UUID_LED_SVC));
}

ZTEST(led_svc, test_led_characteristic_is_write_only)
{
	const struct bt_gatt_attr *a = find_attr(BT_UUID_LED_SVC_LED);

	zassert_not_null(a, "led characteristic missing");
	zassert_true(chrc_decl(a)->properties & BT_GATT_CHRC_WRITE);
	zassert_false(chrc_decl(a)->properties & BT_GATT_CHRC_READ);
	zassert_false(chrc_decl(a)->properties & BT_GATT_CHRC_NOTIFY);
	zassert_not_null(a->write);
	zassert_str_equal(cud_of(a), "led");
}

ZTEST(led_svc, test_switch_characteristic_is_read_notify)
{
	const struct bt_gatt_attr *a = find_attr(BT_UUID_LED_SVC_SWITCH);

	zassert_not_null(a, "switch characteristic missing");
	zassert_true(chrc_decl(a)->properties & BT_GATT_CHRC_READ);
	zassert_true(chrc_decl(a)->properties & BT_GATT_CHRC_NOTIFY);
	zassert_false(chrc_decl(a)->properties & BT_GATT_CHRC_WRITE);
	zassert_ok(bt_uuid_cmp((a + 1)->uuid, BT_UUID_GATT_CCC), "CCC must follow value");
	zassert_str_equal(cud_of(a), "switch");
}

/* ---- "led" write ------------------------------------------------------ */

ZTEST(led_svc, test_led_write_on_off)
{
	uint8_t v = 1;

	zassert_equal(led_write(&v, 1, 0), 1);
	zassert_true(hw_led_get(), "LED should be on after writing 1");

	v = 0;
	zassert_equal(led_write(&v, 1, 0), 1);
	zassert_false(hw_led_get(), "LED should be off after writing 0");
}

ZTEST(led_svc, test_led_write_rejects_invalid_value)
{
	uint8_t v = 2;

	zassert_equal(led_write(&v, 1, 0), BT_GATT_ERR(BT_ATT_ERR_VALUE_NOT_ALLOWED));
	zassert_false(hw_led_get());
}

ZTEST(led_svc, test_led_write_rejects_bad_length)
{
	uint8_t v[2] = {1, 0};

	zassert_equal(led_write(v, 2, 0), BT_GATT_ERR(BT_ATT_ERR_INVALID_ATTRIBUTE_LEN));
	zassert_equal(led_write(v, 0, 0), BT_GATT_ERR(BT_ATT_ERR_INVALID_ATTRIBUTE_LEN));
	zassert_false(hw_led_get());
}

ZTEST(led_svc, test_led_write_rejects_offset)
{
	uint8_t v = 1;

	zassert_equal(led_write(&v, 1, 1), BT_GATT_ERR(BT_ATT_ERR_INVALID_OFFSET));
	zassert_false(hw_led_get());
}

/* ---- "switch" read ---------------------------------------------------- */

ZTEST(led_svc, test_switch_read_reflects_state)
{
	zassert_equal(switch_read(), 0);
	hw_switch_emulate(true);
	zassert_equal(switch_read(), 1);
	hw_switch_emulate(false);
	zassert_equal(switch_read(), 0);
}

/* ---- "switch" notify -------------------------------------------------- */

ZTEST(led_svc, test_switch_change_notifies)
{
	const struct bt_gatt_attr *sw = find_attr(BT_UUID_LED_SVC_SWITCH);

	hw_switch_emulate(true);
	zassert_equal(notify_spy.count, 1);
	zassert_equal_ptr(notify_spy.attr, sw, "notification on wrong attribute");
	zassert_equal(notify_spy.len, 1);
	zassert_equal(notify_spy.data[0], 1);

	hw_switch_emulate(false);
	zassert_equal(notify_spy.count, 2);
	zassert_equal(notify_spy.data[0], 0);
}

ZTEST(led_svc, test_no_notify_without_change)
{
	hw_switch_emulate(false);
	hw_switch_emulate(false);
	zassert_equal(notify_spy.count, 0);
}

ZTEST(led_svc, test_emulation_overrides_physical)
{
	hw_switch_physical_update(true);
	zassert_equal(notify_spy.count, 0, "physical change must be masked by emulation");
	zassert_equal(switch_read(), 0);

	/* Releasing emulation adopts the physical state -> notification. */
	hw_switch_emulate_stop();
	zassert_false(hw_switch_is_emulated());
	zassert_equal(switch_read(), 1);
	zassert_equal(notify_spy.count, 1);
	zassert_equal(notify_spy.data[0], 1);

	hw_switch_physical_update(false);
	zassert_equal(notify_spy.count, 2);
	zassert_equal(notify_spy.data[0], 0);
}

/* ---- mocked battery --------------------------------------------------- */

ZTEST(led_svc, test_battery_mock_level)
{
	zassert_ok(battery_mock_set(42));
	zassert_equal(battery_mock_get(), 42);
	zassert_equal(battery_mock_set(101), -EINVAL);
	zassert_equal(battery_mock_get(), 42);
}
