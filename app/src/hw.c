#include "hw.h"

#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/logging/log.h>

LOG_MODULE_REGISTER(hw, LOG_LEVEL_INF);

#define LED_NODE DT_ALIAS(led0)
#define SW_NODE  DT_ALIAS(sw0)

#if DT_NODE_HAS_STATUS_OKAY(LED_NODE)
static const struct gpio_dt_spec led = GPIO_DT_SPEC_GET(LED_NODE, gpios);
#define HAVE_LED 1
#else
#define HAVE_LED 0
#endif

#if DT_NODE_HAS_STATUS_OKAY(SW_NODE)
static const struct gpio_dt_spec sw = GPIO_DT_SPEC_GET(SW_NODE, gpios);
static struct gpio_callback sw_cb_data;
#define HAVE_SW 1
#else
#define HAVE_SW 0
#endif

#define SW_DEBOUNCE_MS 20

static bool led_state;
static bool sw_physical;
static bool sw_emulated;
static bool sw_emulating;
static bool sw_reported;
static hw_switch_cb_t sw_cb;
static K_MUTEX_DEFINE(hw_lock);

static bool effective_switch(void)
{
	return sw_emulating ? sw_emulated : sw_physical;
}

/* Re-evaluate the effective switch state; fire callback on change. */
static void switch_evaluate(void)
{
	bool now;
	bool changed;
	hw_switch_cb_t cb;

	k_mutex_lock(&hw_lock, K_FOREVER);
	now = effective_switch();
	changed = (now != sw_reported);
	sw_reported = now;
	cb = sw_cb;
	k_mutex_unlock(&hw_lock);

	if (changed) {
		LOG_INF("SW0 %s%s", now ? "pressed" : "released",
			sw_emulating ? " (emulated)" : "");
		if (cb) {
			cb(now);
		}
	}
}

int hw_led_set(bool on)
{
	int err = 0;

	k_mutex_lock(&hw_lock, K_FOREVER);
	led_state = on;
#if HAVE_LED
	err = gpio_pin_set_dt(&led, on ? 1 : 0);
#endif
	k_mutex_unlock(&hw_lock);

	LOG_INF("LED0 %s", on ? "ON" : "OFF");
	return err;
}

bool hw_led_get(void)
{
	return led_state;
}

bool hw_switch_get(void)
{
	bool v;

	k_mutex_lock(&hw_lock, K_FOREVER);
	v = sw_reported;
	k_mutex_unlock(&hw_lock);
	return v;
}

void hw_switch_set_callback(hw_switch_cb_t cb)
{
	k_mutex_lock(&hw_lock, K_FOREVER);
	sw_cb = cb;
	k_mutex_unlock(&hw_lock);
}

void hw_switch_emulate(bool pressed)
{
	k_mutex_lock(&hw_lock, K_FOREVER);
	sw_emulating = true;
	sw_emulated = pressed;
	k_mutex_unlock(&hw_lock);
	switch_evaluate();
}

void hw_switch_emulate_stop(void)
{
	k_mutex_lock(&hw_lock, K_FOREVER);
	sw_emulating = false;
	k_mutex_unlock(&hw_lock);
	switch_evaluate();
}

bool hw_switch_is_emulated(void)
{
	return sw_emulating;
}

void hw_switch_physical_update(bool pressed)
{
	k_mutex_lock(&hw_lock, K_FOREVER);
	sw_physical = pressed;
	k_mutex_unlock(&hw_lock);
	switch_evaluate();
}

#if HAVE_SW
static void debounce_handler(struct k_work *work)
{
	int v = gpio_pin_get_dt(&sw);

	if (v >= 0) {
		hw_switch_physical_update(v > 0);
	}
}

static K_WORK_DELAYABLE_DEFINE(debounce_work, debounce_handler);

static void sw_isr(const struct device *dev, struct gpio_callback *cb, uint32_t pins)
{
	k_work_reschedule(&debounce_work, K_MSEC(SW_DEBOUNCE_MS));
}
#endif

int hw_init(void)
{
	int err = 0;

#if HAVE_LED
	if (!gpio_is_ready_dt(&led)) {
		LOG_ERR("LED0 GPIO not ready");
		return -ENODEV;
	}
	err = gpio_pin_configure_dt(&led, GPIO_OUTPUT_INACTIVE);
	if (err) {
		return err;
	}
#endif
	led_state = false;

#if HAVE_SW
	if (!gpio_is_ready_dt(&sw)) {
		LOG_ERR("SW0 GPIO not ready");
		return -ENODEV;
	}
	err = gpio_pin_configure_dt(&sw, GPIO_INPUT);
	if (err) {
		return err;
	}
	err = gpio_pin_interrupt_configure_dt(&sw, GPIO_INT_EDGE_BOTH);
	if (err) {
		return err;
	}
	gpio_init_callback(&sw_cb_data, sw_isr, BIT(sw.pin));
	err = gpio_add_callback(sw.port, &sw_cb_data);
	if (err) {
		return err;
	}
	sw_physical = gpio_pin_get_dt(&sw) > 0;
#endif
	sw_reported = effective_switch();

	return 0;
}
