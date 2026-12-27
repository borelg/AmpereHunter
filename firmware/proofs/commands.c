/*
 * Commands from the PC. The text is any text, not only sensible ones.
 *
 * All at once would be too much for the solver, so each step is proved by itself, and assumed by the next one.
 */
#include "common.h"
#include "../src/commands.c"		/* also its internal functions */

/* One character more, in any state: this proves it for a command of any length */
void line(void)
{
	ANY(struct line, line);
	ANY(char, c);
	ANY(size_t, i);
	ASSUME(line.length <= TOO_LONG);
	ASSUME(i < line.length && i < TOO_LONG);

	struct line before = line;
	bool end = c == '\r' || c == '\n', complete = line_add(&line, c);

	PROVE("a line never outgrows its buffer", line.length <= TOO_LONG);
	PROVE("a command is complete at the end of its line, and the next one starts empty",
	      complete == (end && before.length) && IMPLIES(end, line.length == 0));
	PROVE("no character is lost without marking the line as too long",
	      IMPLIES(!end && before.length < TOO_LONG,
		      line.length == TOO_LONG || line.text[line.length - 1] == c));
	PROVE("earlier characters do not change", IMPLIES(before.length < TOO_LONG, line.text[i] == before.text[i]));
	PROVE("a line that is too long stays so until its end", IMPLIES(before.length == TOO_LONG && !end,
									line.length == TOO_LONG));
	PROVE("a complete command has an end", IMPLIES(complete && before.length < TOO_LONG,
						       line.text[before.length] == 0));
	PROVE("a command that is too long is refused, not cut",
	      IMPLIES(complete && before.length == TOO_LONG, line.text[0] == '?' && line.text[1] == 0));
}

/* The next word from any position: this proves it for any number of words */
void word(void)
{
	ANY(size_t, start);
	char text[TOO_LONG];

	ASSUME(start < TOO_LONG);
	__CPROVER_havoc_object(text);
	text[TOO_LONG - 1] = 0;

	char *rest = text + start, *word = next_word(&rest);

	PROVE("the rest begins inside the text", rest >= text + start && rest < text + TOO_LONG);
	PROVE("a word lies inside the text", IMPLIES(word, word >= text + start && word < text + TOO_LONG));
	PROVE("a word is not empty and does not begin with a space", IMPLIES(word, *word && *word != ' '));
	PROVE("the end of the text stays in place", text[TOO_LONG - 1] == 0);
}

/* One digit more, after any number: this proves it for numbers of any length */
void digits(void)
{
	ANY(int64_t, value);
	ANY(int64_t, largest);
	ANY(char, c);
	ANY(bool, hexadecimal);
	int base = hexadecimal ? 16 : 10;

	ASSUME(largest >= 0 && largest <= MAX_NA && value >= 0 && value <= largest);

	int64_t next = append(value, c, base, largest);

	PROVE("a number never exceeds its limit", next >= -1 && next <= largest);
	PROVE("a number is read as written, or refused",
	      IMPLIES(c >= '0' && c <= '9', next == value * base + (c - '0') ||
		      (next == -1 && value * base + (c - '0') > largest)));
	PROVE("a decimal number contains only digits", IMPLIES(!hexadecimal && next >= 0, c >= '0' && c <= '9'));
}

/* Four words of any content, up to 19 characters each. digits() covers longer numbers */
void meaning(void)
{
	char text[4][20], *words[4];

	__CPROVER_havoc_object(text);
	for (int i = 0; i < 4; i++) {
		ANY(bool, present);
		text[i][19] = 0;
		words[i] = present ? text[i] : NULL;
	}

	struct command c = understand(words);

	PROVE("output: only 0 to 3", IMPLIES(c.action == OUTPUT, c.output >= 0 && c.output < OUTPUTS));
	PROVE("output: only off, low or high", IMPLIES(c.action == OUTPUT, (unsigned)c.state < OUTPUT_STATES));
	PROVE("output: a pulse of 1 to 60,000 ms, or none", IMPLIES(c.action == OUTPUT, c.ms >= 0 && c.ms <= 60000));
	PROVE("range, cal: only an existing range",
	      IMPLIES(c.action == RANGE || c.action == CAL, (unsigned)c.range < RANGES));
	PROVE("zero, cal: 1 to 60 seconds",
	      IMPLIES(c.action == ZERO || c.action == CAL, c.seconds >= 1 && c.seconds <= 60));
	PROVE("cal: 1 nA to 3 A", IMPLIES(c.action == CAL, c.na >= 1 && c.na <= MAX_NA));
}

void refused(void)
{
	char text[] = "?";

	PROVE("the mark for a command that is too long is not a command", command_read(text).action == UNKNOWN);
}
