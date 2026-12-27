/*
 * Ampere Hunter: commands and data over USB. README.md describes both.
 */
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include <zephyr/drivers/flash.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>
#include <zephyr/storage/flash_map.h>
#include <zephyr/sys/crc.h>

#include "capture.h"

#define VERSION "0.3.0"

static const struct device *const usb = DEVICE_DT_GET(DT_NODELABEL(usb_serial));
static const char *const names[RANGES] = {"high", "medium", "fine"};

RING_BUF_DECLARE(output, 131072);	/* 0.8 s of samples, for a PC that pauses */

struct line {
	char text[64];
};
K_MSGQ_DEFINE(lines, sizeof(struct line), 4, 1);

static struct calibration cal;
static enum range lowest = MEDIUM;	/* the fine range hides short pulses: only on request */
static bool locked, sensor_found, streaming;

/* --- USB --- */

static void on_usb(const struct device *dev, void *unused)
{
	static struct line line;
	static size_t length;

	while (uart_irq_update(dev) && uart_irq_is_pending(dev)) {
		if (uart_irq_rx_ready(dev)) {
			char c;

			while (uart_fifo_read(dev, (uint8_t *)&c, 1) == 1) {
				if (c != '\r' && c != '\n') {
					if (length < sizeof(line.text) - 1) {
						line.text[length++] = c;
					}
				} else if (length) {
					line.text[length] = 0;
					length = 0;
					k_msgq_put(&lines, &line, K_NO_WAIT);
				}
			}
		}
		if (uart_irq_tx_ready(dev)) {
			uint8_t *data;
			uint32_t size = ring_buf_get_claim(&output, &data, 1024);
			int sent = size ? uart_fifo_fill(dev, data, size) : 0;

			ring_buf_get_finish(&output, MAX(sent, 0));
			if (size == 0) {
				uart_irq_tx_disable(dev);
			}
		}
	}
}

static void send_output(void)
{
	uart_irq_tx_enable(usb);
}

static void reply(const char *format, ...)
{
	static char text[400];
	va_list arguments;

	va_start(arguments, format);
	int size = MIN(vsnprintk(text, sizeof(text), format, arguments), sizeof(text) - 1);

	va_end(arguments);
	for (int i = 0; i < 100 && ring_buf_space_get(&output) < size; i++) {
		k_msleep(10);
	}
	ring_buf_put(&output, text, size);
	send_output();
}

static void fail(const char *why)
{
	reply("{\"ok\":false,\"error\":\"%s\"}\n", why);
}

/* --- Calibration --- */

struct saved {
	struct calibration cal;
	uint32_t crc;
	uint8_t padding[256 - sizeof(struct calibration) - 4];	/* one flash page */
};

static uint32_t checksum(const struct calibration *c)
{
	return crc32_ieee((const uint8_t *)c, sizeof(*c));
}

static bool load(void)
{
	static struct saved saved;
	const struct flash_area *area;

	if (flash_area_open(PARTITION_ID(calibration_partition), &area) == 0 &&
	    flash_area_read(area, 0, &saved, sizeof(saved)) == 0 && saved.crc == checksum(&saved.cal)) {
		cal = saved.cal;
		return true;
	}
	cal = nominal;
	return false;
}

static bool save(const struct calibration *c)
{
	static struct saved saved;
	const struct flash_area *area;

	saved.cal = *c;
	saved.crc = checksum(c);
	return flash_area_open(PARTITION_ID(calibration_partition), &area) == 0 &&
	       flash_area_erase(area, 0, area->fa_size) == 0 &&
	       flash_area_write(area, 0, &saved, sizeof(saved)) == 0 && load();
}

/* Average shunt voltage in pV with the range fixed. Replies and returns false if that fails. */
static bool average(enum range range, int seconds, int64_t *pv)
{
	int32_t supply = capture_supply();

	if (supply < 0 || capture_start(&nominal, supply, range, true, NULL, NULL)) {
		fail("the sensor does not answer");
		return false;
	}
	k_msleep(1000);					/* C1 settles */
	capture_totals();
	k_msleep(seconds * 1000);

	struct totals t = capture_totals();
	bool stayed = capture_range() == range;

	capture_stop();
	if (!stayed) {
		fail("the current is too high for this range");
	} else if (t.count == 0) {
		fail("no usable readings: overload, or the sensor's ready signal (GP28) is missing");
	} else {
		*pv = t.sum * 312500 / t.count;
		return true;
	}
	return false;
}

static void zero(int seconds)
{
	struct calibration c = cal;
	int64_t high, fine;

	if (!average(HIGH, seconds, &high) || !average(FINE, seconds, &fine)) {
		return;
	}

	int64_t leak = (fine - high) * 1000000 / c.ohms[FINE];

	if (llabs(high) > 20000000 || llabs(leak) > 2000000) {	/* 20 uV, 2 uA: far beyond any good build */
		fail("current is flowing: unplug the target, but keep the supply connected");
		return;
	}
	c.offset = high;
	c.leak = leak;
	if (!save(&c)) {
		fail("could not save");
		return;
	}
	reply("{\"ok\":true,\"offset_pv\":%d,\"leak_pa\":%d}\n", cal.offset, cal.leak);
}

static void calibrate(enum range range, int64_t na, int seconds)
{
	struct calibration c = cal;
	int64_t pv;

	if (!average(range, seconds, &pv)) {
		return;
	}

	int64_t uohm = (pv - c.offset) * 1000000 / (na * 1000 + c.leak);

	if (llabs(uohm - nominal.ohms[range]) > nominal.ohms[range] / 4) {
		fail("more than 25 % from the expected resistance: check the current, its unit (nA) and the wiring");
		return;
	}
	c.ohms[range] = uohm;
	if (!save(&c)) {
		fail("could not save");
		return;
	}
	reply("{\"ok\":true,\"range\":\"%s\",\"uohm\":%d}\n", names[range], cal.ohms[range]);
}

/* --- Digital outputs --- */

#define LOWEST_FOR_HIGH 3000000		/* uV. Below, 3.3 V would feed the target through its input */

static const char *const states[] = {"off", "low", "high"};
static int32_t supply_at_start;
static enum output_state after_pulse[OUTPUTS];
static struct k_work_delayable pulse[OUTPUTS];

static void end_pulse(struct k_work *work)
{
	int i = k_work_delayable_from_work(work) - pulse;

	capture_output(i, after_pulse[i]);
}

static void set_output(int i, enum output_state state, int ms)
{
	struct k_work_sync sync;

	/* A second pulse during the first one ends in the state before both */
	if (!k_work_cancel_delayable_sync(&pulse[i], &sync)) {
		after_pulse[i] = capture_output_state(i);
	}
	capture_output(i, state);
	if (ms) {
		k_work_schedule(&pulse[i], K_MSEC(ms));
	}
}

static void outputs_off(void)
{
	for (int i = 0; i < OUTPUTS; i++) {
		if (capture_output_state(i) != OFF || k_work_delayable_is_pending(&pulse[i])) {
			set_output(i, OFF, 0);
		}
	}
}

/* --- Commands --- */

static void info(int32_t supply)
{
	bool calibrated = load();

	/* Until a wake-up is noticed, C1 feeds the target: 7.5 uF, typical at 3.3 V, at 1/101 of the supply */
	reply("{\"ok\":true,\"firmware\":\"" VERSION "\",\"supply_uv\":%d,\"range\":\"%s\",\"lowest\":\"%s\","
	      "\"calibrated\":%s,\"uohm\":[%d,%d,%d],\"offset_pv\":%d,\"leak_pa\":%d,\"wake_charge_pc\":%d,"
	      "\"lsb_pv\":312500,\"logic_us\":10,\"outputs\":[\"%s\",\"%s\",\"%s\",\"%s\"]}\n",
	      supply, locked ? names[lowest] : "auto", names[lowest], calibrated ? "true" : "false",
	      cal.ohms[HIGH], cal.ohms[MEDIUM], cal.ohms[FINE], cal.offset, cal.leak,
	      (int32_t)(supply * 75LL / 1010),
	      states[capture_output_state(0)], states[capture_output_state(1)],
	      states[capture_output_state(2)], states[capture_output_state(3)]);
}

static void start(void)
{
	int32_t supply = capture_supply();

	if (supply < 0) {
		fail("the sensor does not answer");
		return;
	}
	info(supply);
	supply_at_start = supply;
	streaming = true;
	if (capture_start(&cal, supply, lowest, locked, &output, send_output)) {
		streaming = false;
		capture_stop();
		fail("the sensor does not answer");
	}
}

static uint32_t stop(void)
{
	uint32_t lost = streaming ? capture_stop() : 0;

	streaming = false;
	return lost;
}

static int find_range(const char *name)
{
	for (int i = 0; name && i < RANGES; i++) {
		if (strcmp(name, names[i]) == 0) {
			return i;
		}
	}
	return -1;
}

/* A whole number between the limits, or -1. `missing`: used if the word is absent. */
static int64_t number(const char *word, int64_t smallest, int64_t largest, int64_t missing)
{
	char *end;

	if (!word) {
		return missing;
	}

	int64_t value = strtoll(word, &end, 0);

	return *end || value < smallest || value > largest ? -1 : value;
}

/* "output 0 low 50", "output off". Returns NULL or what is wrong */
static const char *run_output(char **words)
{
	int64_t i = number(words[1], 0, OUTPUTS - 1, -1), ms = number(words[3], 1, 60000, 0);
	int state = -1;

	if (words[1] && strcmp(words[1], "off") == 0 && !words[2]) {
		outputs_off();
		return NULL;
	}
	for (int k = 0; words[2] && k < ARRAY_SIZE(states); k++) {
		if (strcmp(words[2], states[k]) == 0) {
			state = k;
		}
	}
	if (i < 0 || state < 0 || ms < 0) {
		return "use: output <0 to 3> <off, low or high> [1 to 60000 ms], or: output off";
	}
	if (state == HIGH_LEVEL && (streaming ? supply_at_start : capture_supply()) < LOWEST_FOR_HIGH) {
		return "high needs a target supply of at least 3 V: use low and off";
	}
	set_output(i, state, ms);
	return NULL;
}

static void run(char *text)
{
	char *rest, *words[4] = {0};
	const char *wrong = NULL;
	bool is_output;

	for (int i = 0; i < 4; i++) {
		words[i] = strtok_r(i ? NULL : text, " ", &rest);
	}
	if (!words[0]) {
		return;
	}
	if (!sensor_found && !streaming) {
		sensor_found = capture_init_sensor() == 0;	/* it may have been connected since */
	}
	is_output = strcmp(words[0], "output") == 0;
	if (is_output) {
		wrong = run_output(words);
		if (streaming && !wrong) {
			return;				/* the stream itself confirms it */
		}
	}

	uint32_t lost = stop();				/* any other command ends a stream */

	int range = find_range(words[1]);

	if (is_output) {
		if (wrong) {
			fail(wrong);
		} else {
			reply("{\"ok\":true}\n");
		}
	} else if (strcmp(words[0], "stop") == 0) {
		reply("{\"ok\":true,\"lost_frames\":%u}\n", lost);
	} else if (strcmp(words[0], "range") == 0 && range >= 0) {
		locked = true;
		lowest = range;
		reply("{\"ok\":true}\n");
	} else if (strcmp(words[0], "range") == 0 && words[1] && strcmp(words[1], "auto") == 0 &&
		   (!words[2] || find_range(words[2]) == FINE)) {
		locked = false;
		lowest = words[2] ? FINE : MEDIUM;
		reply("{\"ok\":true}\n");
	} else if (strcmp(words[0], "inputs") == 0 && number(words[1], 0, 255, -1) >= 0) {
		capture_inputs(number(words[1], 0, 255, -1));
		reply("{\"ok\":true}\n");
	} else if (strcmp(words[0], "cal") == 0 && words[1] && strcmp(words[1], "reset") == 0) {
		if (save(&nominal)) {
			reply("{\"ok\":true}\n");
		} else {
			fail("could not save");
		}
	} else if (!sensor_found) {
		fail("no INA228 found: check its supply, SDA (GP26) and SCL (GP27)");
	} else if (strcmp(words[0], "info") == 0) {
		int32_t supply = capture_supply();

		if (supply < 0) {
			fail("the sensor does not answer");
		} else {
			info(supply);
		}
	} else if (strcmp(words[0], "start") == 0) {
		start();
	} else if (strcmp(words[0], "zero") == 0 && number(words[1], 1, 60, 10) > 0) {
		zero(number(words[1], 1, 60, 10));
	} else if (strcmp(words[0], "cal") == 0 && range >= 0 && number(words[2], 1, 3000000000LL, -1) > 0 &&
		   number(words[3], 1, 60, 10) > 0) {
		calibrate(range, number(words[2], 1, 3000000000LL, -1), number(words[3], 1, 60, 10));
	} else {
		fail("unknown command: see firmware/README.md");
	}
}

int main(void)
{
	struct line line;
	uint32_t before = 0, terminal = 0;

	capture_init();
	for (int i = 0; i < OUTPUTS; i++) {
		k_work_init_delayable(&pulse[i], end_pulse);
	}
	load();
	uart_irq_callback_set(usb, on_usb);
	uart_irq_rx_enable(usb);

	while (true) {
		if (k_msgq_get(&lines, &line, K_MSEC(100)) == 0) {
			before = 0;
			run(line.text);
			continue;
		}

		uint32_t now = capture_conversions(), was = terminal;

		uart_line_ctrl_get(usb, UART_LINE_CTRL_DTR, &terminal);
		if (was && !terminal) {				/* the program on the PC has gone */
			stop();
			outputs_off();
		} else if (streaming && now == before) {
			stop();
			fail("the sensor stopped: check its wiring, including the ready signal (GP28)");
		}
		before = now;
	}
}
