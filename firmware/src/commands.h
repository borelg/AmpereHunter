/* Understands the commands. README.md describes them. No hardware access, so that it can be proved: see proofs/ */
#ifndef COMMANDS_H
#define COMMANDS_H

#include <stddef.h>

#include "frames.h"

#define MAX_PULSE_MS 60000
#define MAX_SECONDS  60

#define TOO_LONG 64

struct line {
	char text[TOO_LONG];
	size_t length;			/* so far. TOO_LONG: the rest of the line does not matter */
};

/* Add a character from the PC. True if `text` is now a whole command: the next character starts a new one.
 * A command that is too long becomes "?", because the first part of it could mean something else. */
bool line_add(struct line *line, char c);

enum action {
	NOTHING,		/* an empty line */
	UNKNOWN,
	WRONG_OUTPUT,		/* an output command with a mistake */
	OUTPUT, OUTPUTS_OFF, STOP, RANGE, INPUTS, CAL_RESET, INFO, START, ZERO, CAL,
};

struct command {
	enum action action;
	enum range range;		/* RANGE: the lowest one. CAL */
	bool locked;			/* RANGE: stay in it */
	int output;			/* OUTPUT */
	enum output_state state;	/* OUTPUT */
	int ms;				/* OUTPUT: length of the pulse, or 0 */
	uint8_t inputs;			/* INPUTS */
	int seconds;			/* ZERO, CAL */
	int64_t na;			/* CAL */
};

extern const char *const range_names[RANGES];
extern const char *const state_names[OUTPUT_STATES];

struct command command_read(char *text);	/* changes the text */

#endif
