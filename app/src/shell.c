/*
 * UART shell commands to inspect state and emulate hardware.
 *
 *   hw led                      show LED0 state
 *   hw led on|off               drive LED0 locally (as if written over BLE)
 *   hw sw                       show SW0 state and source
 *   hw sw press|release|toggle  emulate SW0 (triggers BLE notification)
 *   hw sw physical              stop emulating, follow the real button
 *   hw batt                     show mocked battery level
 *   hw batt <0-100>             set mocked battery level
 *   hw batt auto|hold           enable/disable automatic drain
 */
#include <stdlib.h>
#include <string.h>
#include <zephyr/shell/shell.h>

#include "hw.h"
#include "battery.h"

static int cmd_led(const struct shell *sh, size_t argc, char **argv)
{
	if (argc > 1) {
		if (!strcmp(argv[1], "on") || !strcmp(argv[1], "1")) {
			hw_led_set(true);
		} else if (!strcmp(argv[1], "off") || !strcmp(argv[1], "0")) {
			hw_led_set(false);
		} else {
			shell_error(sh, "usage: hw led [on|off]");
			return -EINVAL;
		}
	}
	shell_print(sh, "led=%d", hw_led_get() ? 1 : 0);
	return 0;
}

static int cmd_sw(const struct shell *sh, size_t argc, char **argv)
{
	if (argc > 1) {
		if (!strcmp(argv[1], "press")) {
			hw_switch_emulate(true);
		} else if (!strcmp(argv[1], "release")) {
			hw_switch_emulate(false);
		} else if (!strcmp(argv[1], "toggle")) {
			hw_switch_emulate(!hw_switch_get());
		} else if (!strcmp(argv[1], "physical")) {
			hw_switch_emulate_stop();
		} else {
			shell_error(sh, "usage: hw sw [press|release|toggle|physical]");
			return -EINVAL;
		}
	}
	shell_print(sh, "switch=%d source=%s", hw_switch_get() ? 1 : 0,
		    hw_switch_is_emulated() ? "emulated" : "physical");
	return 0;
}

static int cmd_batt(const struct shell *sh, size_t argc, char **argv)
{
	if (argc > 1) {
		if (!strcmp(argv[1], "auto")) {
			battery_mock_auto(true);
		} else if (!strcmp(argv[1], "hold")) {
			battery_mock_auto(false);
		} else {
			char *end;
			long v = strtol(argv[1], &end, 10);

			if (*end != '\0' || v < 0 || v > 100) {
				shell_error(sh, "usage: hw batt [<0-100>|auto|hold]");
				return -EINVAL;
			}
			battery_mock_set((uint8_t)v);
		}
	}
	shell_print(sh, "battery=%u", battery_mock_get());
	return 0;
}

SHELL_STATIC_SUBCMD_SET_CREATE(hw_cmds,
	SHELL_CMD_ARG(led, NULL, "Show/set LED0: [on|off]", cmd_led, 1, 1),
	SHELL_CMD_ARG(sw, NULL, "Show/emulate SW0: [press|release|toggle|physical]",
		      cmd_sw, 1, 1),
	SHELL_CMD_ARG(batt, NULL, "Show/set mock battery: [<0-100>|auto|hold]",
		      cmd_batt, 1, 1),
	SHELL_SUBCMD_SET_END);

SHELL_CMD_REGISTER(hw, &hw_cmds, "Hardware inspection/emulation", NULL);
