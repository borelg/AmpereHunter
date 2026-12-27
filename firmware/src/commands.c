#include "commands.h"

#include <string.h>

#include "calibration.h"

const char *const range_names[RANGES] = {"high", "medium", "fine"};
const char *const state_names[OUTPUT_STATES] = {"off", "low", "high"};

bool line_add(struct line *line, char c)
{
	if (c != '\r' && c != '\n') {
		if (line->length < TOO_LONG) {
			line->text[line->length++] = c;
		}
		return false;
	}
	if (!line->length) {
		return false;			/* "\r\n" ends a line only once */
	}
	if (line->length == TOO_LONG) {
		line->text[0] = '?';
		line->length = 1;
	}
	line->text[line->length] = 0;
	line->length = 0;
	return true;
}

static bool is(const char *word, const char *expected)
{
	return word && strcmp(word, expected) == 0;
}

/* Position in the list, or -1 */
static int find(const char *word, const char *const *list, int size)
{
	for (int i = 0; i < size; i++) {
		if (is(word, list[i])) {
			return i;
		}
	}
	return -1;
}

static int digit(char c)
{
	return c >= '0' && c <= '9' ? c - '0' :
	       c >= 'a' && c <= 'f' ? c - 'a' + 10 :
	       c >= 'A' && c <= 'F' ? c - 'A' + 10 : 16;
}

/* `value` with one more digit, or -1 if that is wrong or too large */
static int64_t append(int64_t value, char c, int base, int64_t largest)
{
	if (digit(c) >= base) {
		return -1;
	}
	value = value * base + digit(c);
	return value > largest ? -1 : value;
}

/* A whole number between the limits, or -1. `missing`: used if the word is absent. */
static int64_t number(const char *word, int64_t smallest, int64_t largest, int64_t missing)
{
	int64_t value = 0;
	int base = 10;

	if (!word) {
		return missing;
	}
	if (word[0] == '0' && word[1] == 'x') {
		base = 16;
		word += 2;
	}
	if (!*word) {
		return -1;
	}
	for (; *word && value >= 0; word++) {
		value = append(value, *word, base, largest);
	}
	return value < smallest ? -1 : value;
}

/* "output 0 low 50", "output off" */
static struct command read_output(char **words)
{
	int64_t output = number(words[1], 0, OUTPUTS - 1, -1), ms = number(words[3], 1, MAX_PULSE_MS, 0);
	int state = find(words[2], state_names, OUTPUT_STATES);

	if (is(words[1], "off") && !words[2]) {
		return (struct command){OUTPUTS_OFF};
	}
	if (output < 0 || state < 0 || ms < 0) {
		return (struct command){WRONG_OUTPUT};
	}
	return (struct command){OUTPUT, .output = output, .state = state, .ms = ms};
}

/* The next word, or NULL. Changes the text, and moves `text` behind the word */
static char *next_word(char **text)
{
	char *word, *end = *text;

	while (*end == ' ') {
		end++;
	}
	word = end;
	while (*end && *end != ' ') {
		end++;
	}
	*text = *end ? end + 1 : end;
	*end = 0;
	return *word ? word : NULL;
}

static struct command understand(char **words)
{
	int range = find(words[1], range_names, RANGES);

	if (!words[0]) {
		return (struct command){NOTHING};
	} else if (is(words[0], "output")) {
		return read_output(words);
	} else if (is(words[0], "stop")) {
		return (struct command){STOP};
	} else if (is(words[0], "info")) {
		return (struct command){INFO};
	} else if (is(words[0], "start")) {
		return (struct command){START};
	} else if (is(words[0], "range")) {
		if (range >= 0) {
			return (struct command){RANGE, .range = range, .locked = true};
		}
		if (is(words[1], "auto") && (!words[2] || is(words[2], "fine"))) {
			return (struct command){RANGE, .range = words[2] ? FINE : MEDIUM};
		}
	} else if (is(words[0], "inputs")) {
		int64_t inputs = number(words[1], 0, 255, -1);

		if (inputs >= 0) {
			return (struct command){INPUTS, .inputs = inputs};
		}
	} else if (is(words[0], "zero")) {
		int64_t seconds = number(words[1], 1, MAX_SECONDS, 10);

		if (seconds > 0) {
			return (struct command){ZERO, .seconds = seconds};
		}
	} else if (is(words[0], "cal")) {
		int64_t na = number(words[2], 1, MAX_NA, -1), seconds = number(words[3], 1, MAX_SECONDS, 10);

		if (is(words[1], "reset")) {
			return (struct command){CAL_RESET};
		}
		if (range >= 0 && na > 0 && seconds > 0) {
			return (struct command){CAL, .range = range, .na = na, .seconds = seconds};
		}
	}
	return (struct command){UNKNOWN};
}

struct command command_read(char *text)
{
	char *words[4];				/* any others are ignored */

	for (int i = 0; i < 4; i++) {
		words[i] = next_word(&text);
	}
	return understand(words);
}
