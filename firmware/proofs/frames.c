/* The data format: the PC can recover everything that was packed, as described in README.md. */
#include "common.h"
#include "frames.h"

void sample(void)
{
	ANY(struct conversion, c);
	ANY(int32_t, raw);
	ANY(uint32_t, us);
	ASSUME(c.range < RANGES && c.status <= UNUSABLE);
	ASSUME(raw >= -0x80000 && raw <= 0x7ffff);
	ASSUME(us < FRAME_US);

	uint32_t position = frame_position(us), word = frame_sample(raw, c, position);
	int32_t shunt = word & 0xfffff;

	PROVE("the fast division equals a division by ten", position == us / LOGIC_US);
	PROVE("a sample ends inside its frame", position < FRAME_LOGIC);
	PROVE("the PC recovers the reading", (shunt >= 0x80000 ? shunt - 0x100000 : shunt) == raw);
	PROVE("the PC recovers the range", (word >> 20 & 3) == c.range);
	PROVE("the PC recovers the status", (word >> 22 & 3) == c.status);
	PROVE("the PC recovers the time", word >> 24 == position);
}

void outputs(void)
{
	ANY(int, i);
	enum output_state states[OUTPUTS];

	__CPROVER_havoc_object(states);
	for (int k = 0; k < OUTPUTS; k++) {
		ASSUME((unsigned)states[k] < OUTPUT_STATES);
	}
	ASSUME(i >= 0 && i < OUTPUTS);
	PROVE("the PC recovers the state of every output", (frame_outputs(states) >> 2 * i & 3) == states[i]);
}

void layout(void)
{
	PROVE("a header has eight bytes", sizeof(struct header) == 8);
}
