#include "calibration.h"

static bool within(int64_t value, int64_t limit)
{
	return value >= -limit && value <= limit;
}

static bool resistance_plausible(int64_t uohm, enum range range)
{
	return within(uohm - nominal.ohms[range], nominal.ohms[range] / 4);
}

bool calibration_plausible(const struct calibration *c)
{
	for (int i = 0; i < RANGES; i++) {
		if (!resistance_plausible(c->ohms[i], i)) {
			return false;
		}
	}
	return within(c->offset, MAX_OFFSET) && within(c->leak, MAX_LEAK);
}

int64_t calibration_average(int64_t sum, uint32_t count)
{
	return sum * LSB_PV / count;
}

bool calibration_zero(struct calibration *c, int64_t high_pv, int64_t fine_pv)
{
	int64_t leak = (fine_pv - high_pv) * 1000000 / c->ohms[FINE];

	if (!within(high_pv, MAX_OFFSET) || !within(leak, MAX_LEAK)) {
		return false;
	}
	c->offset = high_pv;
	c->leak = leak;
	return true;
}

bool calibration_resistance(struct calibration *c, enum range range, int64_t pv, int64_t na)
{
	int64_t pa = na * 1000 + c->leak;

	if (pa <= 0) {			/* only the leakage is flowing */
		return false;
	}

	int64_t uohm = (pv - c->offset) * 1000000 / pa;

	if (!resistance_plausible(uohm, range)) {
		return false;
	}
	c->ohms[range] = uohm;
	return true;
}
