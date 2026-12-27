/* The arithmetic of the calibration. No hardware access, so that it can be proved: see proofs/ */
#ifndef CALIBRATION_H
#define CALIBRATION_H

#include "ranges.h"

#define LSB_PV     312500	/* one step of the shunt reading */
#define MAX_OFFSET 20000000	/* 20 uV, in pV. Far beyond any good build, as is the next one */
#define MAX_LEAK   2000000	/* 2 uA, in pA */
#define MAX_NA     3000000000LL

/* Within the limits above, and 25 % of the expected resistances */
bool calibration_plausible(const struct calibration *c);

/* Shunt voltage in pV. `count` is not 0 */
int64_t calibration_average(int64_t sum, uint32_t count);

/* Both change `c` and return whether the result is plausible. If not, do not use it. */
bool calibration_zero(struct calibration *c, int64_t high_pv, int64_t fine_pv);
bool calibration_resistance(struct calibration *c, enum range range, int64_t pv, int64_t na);

#endif
