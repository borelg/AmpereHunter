#include "ranges.h"

#define LSB_PV      312500	/* one step of the shunt reading */
#define FULL_SCALE  0x7ffff
#define THRESHOLD   101		/* the comparator trips at 1/101 of the supply */
#define DOWN_COUNT  8		/* consecutive low readings needed to go down */
#define SKIP        2		/* conversions dropped after each change */
#define SKIP_Q1_OFF 8		/* Q1 turns off slowly: 0.5 ms more */

const struct calibration nominal = {.ohms = {60000, 1080000, 101080000}};

void ranges_start(struct ranges *r, const struct calibration *cal, int32_t supply_uv, enum range lowest, bool locked)
{
	*r = (struct ranges){.now = HIGH, .lowest = lowest, .locked = locked, .skip = SKIP};
	for (int i = HIGH; i < FINE; i++) {
		/* Go down only if the lower range would then see less than half the comparator's threshold */
		int64_t limit_pa = supply_uv * 1000000LL / (2 * THRESHOLD) * 1000000 / cal->ohms[i + 1];

		r->down[i] = ((limit_pa + cal->leak) * cal->ohms[i] / 1000000 + cal->offset) / LSB_PV;
	}
}

static void change(struct ranges *r, enum range to, uint8_t skip)
{
	r->now = to;
	r->skip = skip;
	r->quiet = 0;
}

struct conversion ranges_conversion(struct ranges *r, bool tripped)
{
	struct conversion c = {.range = r->now, .status = VALID};

	if (tripped && r->now != HIGH) {	/* in the high range, a trip is only a high current */
		c.range = HIGH;
		c.status = WAKE_UP;
		change(r, HIGH, SKIP - 1);
		if (r->locked) {
			r->lowest = HIGH;	/* the hardware protected the target: stay there */
		}
	} else if (r->skip) {
		r->skip--;
		c.status = SETTLING;
	}
	return c;
}

void ranges_result(struct ranges *r, struct conversion *c, int32_t raw)
{
	int32_t size = raw < 0 ? -raw : raw;

	if (c->status != VALID) {
		return;
	}
	if (size > FULL_SCALE / 100 * 99) {
		c->status = UNUSABLE;
	}
	if (c->range != r->now || r->skip) {	/* the range has changed since then */
		return;
	}
	if (r->now != HIGH && !r->locked && raw > FULL_SCALE / 10 * 9) {	/* comparator missing or broken */
		change(r, HIGH, SKIP);
	} else if (r->now < r->lowest && (r->locked || raw < r->down[r->now])) {
		if (++r->quiet >= DOWN_COUNT) {
			change(r, r->now + 1, r->now == HIGH ? SKIP_Q1_OFF : SKIP);
		}
	} else {
		r->quiet = 0;
	}
}
