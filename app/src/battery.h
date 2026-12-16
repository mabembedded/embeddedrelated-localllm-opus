#ifndef APP_BATTERY_H_
#define APP_BATTERY_H_

#include <stdbool.h>
#include <stdint.h>

/*
 * Mocked battery: drains 1 % every CONFIG_APP_BATTERY_MOCK_PERIOD_S seconds
 * and wraps from 0 back to 100.  "hw batt <0-100>" sets the level and
 * "hw batt auto|hold" resumes/stops the automatic drain.
 */
void battery_mock_start(void);
int battery_mock_set(uint8_t level);
void battery_mock_auto(bool enable);
uint8_t battery_mock_get(void);

#endif
