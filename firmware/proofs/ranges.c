/* Range switching. One step from any allowed state proves it for a capture of any length. */
#include "common.h"
#include "calibration.h"

static bool allowed(const struct ranges *r)
{
	return (unsigned)r->now < RANGES && (unsigned)r->lowest < RANGES && r->now <= r->lowest && r->skip <= 8 &&
	       r->quiet < 8;
}

void start(void)
{
	ANY(struct calibration, cal);
	ANY(int32_t, supply);
	ANY(enum range, lowest);
	ANY(bool, locked);
	struct ranges r;

	ASSUME(calibration_plausible(&cal));		/* proved in calibration.c */
	ASSUME(supply >= 0 && supply <= 204800000);	/* what the sensor can report */
	ASSUME((unsigned)lowest < RANGES);
	ranges_start(&r, &cal, supply, lowest, locked);
	PROVE("a capture starts in the high range", r.now == HIGH);
	PROVE("a capture starts in an allowed state", allowed(&r));
}

void conversion(void)
{
	ANY(struct ranges, r);
	ANY(bool, tripped);
	ASSUME(allowed(&r));

	struct ranges before = r;
	struct conversion c = ranges_conversion(&r, tripped);

	PROVE("the state stays allowed after a conversion", allowed(&r));
	PROVE("when the comparator trips, the high range follows at once", IMPLIES(tripped, r.now == HIGH));
	PROVE("and a fixed range is given up", IMPLIES(tripped && before.now != HIGH && r.locked, r.lowest == HIGH));
	PROVE("a wake-up is reported", IMPLIES(tripped && before.now != HIGH, c.status == WAKE_UP));
	PROVE("a wake-up is never reported without a trip", IMPLIES(!tripped, c.status != WAKE_UP));
	PROVE("samples just after a change are not reported as valid", IMPLIES(before.skip, c.status != VALID));
	PROVE("without a trip, the sample belongs to the present range", IMPLIES(!tripped, c.range == before.now));
}

void result(void)
{
	ANY(struct ranges, r);
	ANY(struct conversion, c);
	ANY(int32_t, raw);
	ASSUME(allowed(&r));
	ASSUME(c.range < RANGES && c.status <= UNUSABLE);
	ASSUME(raw >= -0x80000 && raw <= 0x7ffff);	/* 20 bits */

	struct ranges before = r;
	struct conversion was = c;

	ranges_result(&r, &c, raw);
	PROVE("the state stays allowed after a result", allowed(&r));
	PROVE("an overload of either sign is never reported as valid",
	      IMPLIES(raw > 519000 || raw < -519000, c.status != VALID));
	PROVE("a sample that was not valid does not become valid", IMPLIES(was.status != VALID, c.status == was.status));
	PROVE("one range down at a time", r.now <= before.now + 1);
	PROVE("down only after eight low readings in a row, or if the range is fixed",
	      IMPLIES(r.now > before.now, before.quiet == 7 && was.status == VALID &&
		      (r.locked || raw < r.down[before.now])));
	PROVE("a reading that is not low starts the count again",
	      IMPLIES(!r.locked && was.status == VALID && was.range == before.now && !before.skip &&
		      before.now < r.lowest && raw >= r.down[before.now], r.quiet == 0));
	PROVE("while readings are skipped, the range does not change",
	      IMPLIES(before.skip, r.now == before.now && r.quiet == before.quiet));
	PROVE("never below the lowest range asked for", r.now <= r.lowest);
	PROVE("the calibration limits do not change", r.lowest == before.lowest && r.locked == before.locked &&
	      r.down[0] == before.down[0] && r.down[1] == before.down[1]);
}
