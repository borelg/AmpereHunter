/* Calibration. Voltages are averages of 20-bit readings, so they are within +-163.84 mV. */
#include "common.h"
#include "calibration.h"

#define FULL_PV (0x80000LL * LSB_PV)

void average(void)
{
	ANY(int64_t, sum);
	ANY(uint32_t, count);

	ASSUME(count > 0 && count <= 1000000);		/* 84 s, for 60 s at most */
	ASSUME(sum >= -0x80000LL * count && sum <= 0x7ffffLL * count);
	(void)calibration_average(sum, count);
}

void zero(void)
{
	ANY(struct calibration, c);
	ANY(int64_t, high);
	ANY(int64_t, fine);
	ASSUME(calibration_plausible(&c));
	ASSUME(high >= -FULL_PV && high <= FULL_PV && fine >= -FULL_PV && fine <= FULL_PV);

	bool good = calibration_zero(&c, high, fine);

	PROVE("zero: only a plausible calibration is accepted", IMPLIES(good, calibration_plausible(&c)));
	PROVE("zero: the offset is the measured one", IMPLIES(good, c.offset == high));
}

void resistance(void)
{
	ANY(struct calibration, c);
	ANY(enum range, range);
	ANY(int64_t, pv);
	ANY(int64_t, na);
	ASSUME(calibration_plausible(&c));
	ASSUME((unsigned)range < RANGES);
	ASSUME(pv >= -FULL_PV && pv <= FULL_PV);
	ASSUME(na >= 1 && na <= MAX_NA);		/* proved in commands.c */

	bool good = calibration_resistance(&c, range, pv, na);

	PROVE("cal: only a plausible calibration is accepted", IMPLIES(good, calibration_plausible(&c)));
}

void defaults(void)
{
	PROVE("the default calibration is plausible", calibration_plausible(&nominal));
}
