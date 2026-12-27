/*
 * Chooses the range. No hardware access, so that the tests can also run it on a PC.
 *
 * Going up is done in hardware by the comparator. This code notices it, and decides when to go down.
 */
#ifndef RANGES_H
#define RANGES_H

#include <stdbool.h>
#include <stdint.h>

enum range { HIGH, MEDIUM, FINE, RANGES };

enum status {
	VALID,
	SETTLING,		/* just after a range change */
	WAKE_UP,		/* the comparator tripped during this conversion */
	UNUSABLE,		/* overload, or the sensor did not answer */
};

struct calibration {
	int32_t ohms[RANGES];	/* uohm, including the MOSFET */
	int32_t offset;		/* pV, the sensor's own offset */
	int32_t leak;		/* pA, leakage with the target unplugged */
};

struct ranges {
	enum range now, lowest;
	bool locked;		/* go to `lowest` and stay there, whatever the current */
	int32_t down[RANGES];	/* readings below this fit in the next lower range */
	uint8_t skip, quiet;
};

/* What was true during one conversion */
struct conversion {
	uint8_t range, status;
};

extern const struct calibration nominal;

void ranges_start(struct ranges *r, const struct calibration *cal, int32_t supply_uv, enum range lowest, bool locked);

/* A conversion has ended. `tripped`: the comparator turned Q1 on since the last call. */
struct conversion ranges_conversion(struct ranges *r, bool tripped);

/* Its result has arrived. Updates the status, and may change `r->now`: the caller then sets the MOSFETs. */
void ranges_result(struct ranges *r, struct conversion *c, int32_t raw);

#endif
