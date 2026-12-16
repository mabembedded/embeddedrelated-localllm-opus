/*
 * Hardware abstraction for LED0 / SW0 with UART-shell emulation support.
 *
 * The switch has two sources: the physical SW0 GPIO and an emulated value
 * that can be forced from the shell ("hw sw press|release|toggle").  While
 * emulation is active the emulated value wins; "hw sw physical" hands control
 * back to the real button.
 */
#ifndef APP_HW_H_
#define APP_HW_H_

#include <stdbool.h>

typedef void (*hw_switch_cb_t)(bool pressed);

int hw_init(void);

int hw_led_set(bool on);
bool hw_led_get(void);

bool hw_switch_get(void);
void hw_switch_set_callback(hw_switch_cb_t cb);

/* Emulation: force a switch state (true = pressed). */
void hw_switch_emulate(bool pressed);
/* Stop emulating and follow the physical switch again. */
void hw_switch_emulate_stop(void);
bool hw_switch_is_emulated(void);

/* Called by the GPIO handler (or tests) with the raw physical state. */
void hw_switch_physical_update(bool pressed);

#endif
