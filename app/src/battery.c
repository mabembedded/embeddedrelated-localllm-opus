#include "battery.h"

#include <zephyr/kernel.h>
#include <zephyr/bluetooth/services/bas.h>
#include <zephyr/logging/log.h>

LOG_MODULE_REGISTER(battery, LOG_LEVEL_INF);

static bool auto_drain = true;

static void battery_tick(struct k_work *work);
static K_WORK_DELAYABLE_DEFINE(battery_work, battery_tick);

static void battery_tick(struct k_work *work)
{
	if (auto_drain) {
		uint8_t lvl = bt_bas_get_battery_level();

		lvl = (lvl == 0) ? 100 : lvl - 1;
		bt_bas_set_battery_level(lvl);
		LOG_DBG("battery %u%%", lvl);
	}
	k_work_schedule(&battery_work, K_SECONDS(CONFIG_APP_BATTERY_MOCK_PERIOD_S));
}

void battery_mock_start(void)
{
	bt_bas_set_battery_level(100);
	k_work_schedule(&battery_work, K_SECONDS(CONFIG_APP_BATTERY_MOCK_PERIOD_S));
}

int battery_mock_set(uint8_t level)
{
	if (level > 100) {
		return -EINVAL;
	}
	LOG_INF("battery set to %u%%", level);
	return bt_bas_set_battery_level(level);
}

void battery_mock_auto(bool enable)
{
	auto_drain = enable;
}

uint8_t battery_mock_get(void)
{
	return bt_bas_get_battery_level();
}
