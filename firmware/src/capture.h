/* The hardware: sensor, MOSFETs, comparator and logic inputs. */
#ifndef CAPTURE_H
#define CAPTURE_H

#include <zephyr/sys/ring_buffer.h>

#include "ranges.h"

struct totals {			/* valid readings in the requested range */
	int64_t sum;
	uint32_t count;
};

void capture_init(void);
int capture_init_sensor(void);	/* negative if there is no INA228 */
int32_t capture_supply(void);	/* uV, or negative. Only while stopped */
void capture_inputs(uint8_t used);	/* bit mask of connected logic inputs */

#define OUTPUTS 4
enum output_state {OFF, LOW_LEVEL, HIGH_LEVEL};

void capture_output(int output, enum output_state state);	/* also during a stream, which records it */
enum output_state capture_output_state(int output);

/* With `out`, stream frames into it and call `notify` after each one. Without, only add up totals. */
int capture_start(const struct calibration *cal, int32_t supply_uv, enum range lowest, bool locked,
		  struct ring_buf *out, void (*notify)(void));
uint32_t capture_stop(void);	/* returns the number of frames that did not fit */

uint32_t capture_conversions(void);	/* since start. Not growing means that the sensor stopped */
enum range capture_range(void);
struct totals capture_totals(void);	/* since the last call */

#endif
