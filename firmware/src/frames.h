/* The data format. README.md describes it. No hardware access, so that it can be proved: see proofs/ */
#ifndef FRAMES_H
#define FRAMES_H

#include "ranges.h"

/*
 * One frame covers 2.56 ms: 256 readings of the eight logic inputs, and the 30 or so current samples that
 * ended in that time.
 */
#define LOGIC_US    10
#define FRAME_LOGIC 256
#define FRAME_US    (FRAME_LOGIC * LOGIC_US)
#define MAX_SAMPLES 40

#define OUTPUTS 4
enum output_state {OFF, LOW_LEVEL, HIGH_LEVEL, OUTPUT_STATES};

struct header {
	uint8_t magic[2], type, count;
	uint32_t number;
};

/* Logic reading at which a sample ended. `us` since the start of the frame, below FRAME_US */
static inline uint32_t frame_position(uint32_t us)
{
	return us * 6554 >> 16;			/* divided by LOGIC_US. The processor cannot divide */
}

/* `raw`: 20 bits, signed */
static inline uint32_t frame_sample(int32_t raw, struct conversion c, uint32_t position)
{
	return position << 24 | (uint32_t)c.status << 22 | (uint32_t)c.range << 20 | (uint32_t)(raw & 0xfffff);
}

/* All states in one byte */
static inline uint8_t frame_outputs(const enum output_state *states)
{
	uint8_t all = 0;

	for (int i = 0; i < OUTPUTS; i++) {
		all |= states[i] << 2 * i;
	}
	return all;
}

#endif
